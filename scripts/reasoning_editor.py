#!/usr/bin/env python3
"""
Local reasoning editor for jokes/data/jokes.jsonl.

Usage:
    python3 jokes/scripts/reasoning_editor.py

Needs ANTHROPIC_API_KEY in env for the "Generate guess" feature.
Opens http://localhost:5050 automatically.  Ctrl+C to stop.
"""
import datetime
import http.server
import json
import os
import pathlib
import re
import subprocess
import threading
import urllib.parse
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent.parent  # jokes/
_PROJECT_ROOT = ROOT.parent                             # creative-ai/

# Load .env from project root (no extra deps needed)
_dotenv = _PROJECT_ROOT / ".env"
if _dotenv.exists():
    for _line in _dotenv.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

try:
    import anthropic as _anthropic
    _api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    _client = _anthropic.Anthropic(api_key=_api_key) if _api_key else None
    _HAS_API = bool(_api_key)
except ImportError:
    _client = None
    _HAS_API = False
DATA    = ROOT / "data" / "jokes.jsonl"
JOURNAL = ROOT / "data" / "journal.jsonl"

_expansion_lock = threading.Lock()

_NARRATIVE_RE = re.compile(
    r'\b(walks?\s+into|walking|stumbled?|found?\s+a|went\s+to|sitting\s+at|'
    r'tells?\s+his|asks?\s+his|arrives?\s+at)\b', re.I
)

# Loaded from jokes/data/expansions.json — run jokes/scripts/expand_compressed.py to regenerate
EXPANSIONS_FILE = ROOT / "data" / "expansions.json"

def _load_expansions() -> dict:
    if EXPANSIONS_FILE.exists():
        try:
            return json.loads(EXPANSIONS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}

_expansions: dict = _load_expansions()


_NOT_COMPRESSED = {"j659", "j663", "j132", "j251", "j275", "j675"}  # complete jokes that match heuristic but aren't compressed

def _is_compressed(j: dict) -> bool:
    if j["id"] in _NOT_COMPRESSED:
        return False
    if j.get("is_generated"):
        return False
    if j.get("not_compressed"):  # manually cleared
        return False
    if j.get("compressed"):  # manually flagged
        return True
    words = len(j["text"].split())
    return 15 < words < 65 and bool(_NARRATIVE_RE.search(j["text"]))

# ── Reference examples for the guess prompt ──────────────────────────────────
_GUESS_SYSTEM = """You annotate jokes for a humor dataset. Produce 4 fields as a JSON object.

belief  – One sentence. What does the setup make you think is happening or about to happen?
pivot   – One sentence or short phrase. What word, image, or fact flips the reading?
verdict – One sentence. Honest assessment: why it works, why it doesn't, or what it's trying to do.
craft   – One short clause, or empty string. A specific structural note if one exists. Usually empty.

Write like a person, not an AI. Direct, blunt, honest. No praise words (clever, earned, brilliant).
No LLM connectors (plants, resonates, escalation, menace, plays on, hinges on).
No em-dashes. No hedging. Short sentences. 15 words max per field.
Match the rating: low rating means the verdict explains what fails, not what almost works.
If the joke's story doesn't make sense or the premise is unclear, say so in verdict.

---
Example — found, rating=5:
Joke: "What do suicide bombers fear most? Dying alone."
{"belief": "Setup primes dying alone as emotional — no loved ones at death.",
 "pivot": "For a bomber, dying alone literally means failing to kill anyone else.",
 "verdict": "Same idiom splits completely for this one subject. Hard invert, no signalling needed.",
 "craft": "No scene or characters; the subject does all the work."}

---
Example — found, rating=5:
Joke: "An 85-year-old man is asked for a sperm sample. He returns the jar empty the next day: 'I tried with my right hand, tried with my left, got my wife to try, even my daughter-in-law. We just couldn't get the jar open.'"
{"belief": "Setup strongly implies something illicit happening at home.",
 "pivot": "'None of us could get the jar open' recontextualizes the scene as mundane motor difficulty.",
 "verdict": "One dominant false path, clean invert, no residual ambiguity.",
 "craft": ""}

---
Example — generated, rating=1, broken mechanism:
Joke: "What's an arsonist's worst nightmare? Getting burned."
{"belief": "Expects a fear specific to arsonists — getting caught, losing control.",
 "pivot": "'Getting burned' targets the idiomatic reading, but fire loads first.",
 "verdict": "No misdirection: literal reading arrives before any false belief is installed.",
 "craft": ""}

---
Example — found, rating=2.75, pun with no false path:
Joke: "I'm not a fan of the new pound coin, but then again, I hate all change."
{"belief": "Speaker dislikes the redesigned UK pound coin specifically.",
 "pivot": "'Change' means both coins and life changes.",
 "verdict": "Pun is too clean; 'change' loads both meanings simultaneously, no real misdirection.",
 "craft": "Setup is built purely to deliver the pun, nothing else."}

---
Example — found, rating=3, gross humor:
Joke: "In Papua New Guinea... Rest of the wife's sister is still in the freezer."
{"belief": "Wife is giving husband the cold shoulder for flirting with her sister.",
 "pivot": "Freezer implies the sister is dead and stored there.",
 "verdict": "Mildly funny, a bit gross. The pivot is clear but the story is implausible.",
 "craft": ""}

---
Example — generated, rating=2.75, pivot too soft:
Joke: "My wife told me twice not to let the front door shut behind me. As I stepped onto the porch, it suddenly clicked."
{"belief": "Speaker is remembering a warning and physically holding the door open.",
 "pivot": "'Clicked' means comprehension, not the door latching shut.",
 "verdict": "'Clicked' is too soft a pivot; both readings are available but the literal one barely registers.",
 "craft": ""}

---
Example — generated, rating=2, two readings arrive at the same time:
Joke: "The judge explained my sentence twice. It didn't click until the cell door did."
{"belief": "A judge re-explaining a sentence sounds like a comprehension problem in court.",
 "pivot": "Cell door click reframes sentence as prison term, not verbal explanation.",
 "verdict": "Most people don't have comprehension problems with a jail sentence; the sinking-in doesn't work as a joke.",
 "craft": ""}

Respond with ONLY the JSON object."""


def _guess(joke: dict) -> dict:
    if not _client or not _HAS_API:
        return {"belief": "", "pivot": "", "verdict": "", "craft": "",
                "_error": "ANTHROPIC_API_KEY not set"}
    prompt = (
        f"Joke ({joke['id']}, rating={joke.get('rating', '?')}, "
        f"{'generated' if joke.get('is_generated') else 'found'}):\n"
        f"> {joke['text']}\n\n"
        f"Existing annotation:\n{joke.get('reasoning') or '(none)'}"
    )
    msg = _client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=600,
        system=_GUESS_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    return json.loads(raw)


def _expand(joke: dict) -> str:
    """Ask Claude from memory, then fall back to web search."""
    if not _client or not _HAS_API:
        return ""
    text = joke["text"]
    try:
        # Stage 1: Claude from memory
        prompt = (
            f"This appears to be a compressed or paraphrased version of a longer joke:\n\n"
            f"\"{text}\"\n\n"
            f"If you recognise this joke and know the full original wording, write it out in full. "
            f"Include all the setup, any back-and-forth, and the punchline. "
            f"Return ONLY the joke text — no commentary, no attribution, no surrounding quotes. "
            f"If you don't recognise it or can't expand it confidently, reply with exactly: NOT_FOUND"
        )
        msg = _client.messages.create(
            model="claude-sonnet-4-6", max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        result = msg.content[0].text.strip()
        if result != "NOT_FOUND" and len(result) > len(text):
            return result

        # Stage 2: web search fallback
        import requests as _req
        hdrs = {"User-Agent": "Mozilla/5.0 (compatible; joke-expander/1.0)"}
        r = _req.get(
            "https://html.duckduckgo.com/html/",
            params={"q": text[:60].strip() + " joke full text"},
            headers=hdrs, timeout=10,
        )
        snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', r.text, re.S)
        snippets = [re.sub(r'<[^>]+>', '', s).strip() for s in snippets[:6]]
        if not snippets:
            return ""
        snippet_block = "\n\n".join(f"[{i+1}] {s}" for i, s in enumerate(snippets))
        prompt2 = (
            f"Compressed joke: \"{text}\"\n\nSearch snippets:\n{snippet_block}\n\n"
            f"Extract the FULL joke text. Return ONLY the joke, or exactly: NOT_FOUND"
        )
        msg2 = _client.messages.create(
            model="claude-sonnet-4-6", max_tokens=800,
            messages=[{"role": "user", "content": prompt2}],
        )
        result2 = msg2.content[0].text.strip()
        if result2 == "NOT_FOUND" or len(result2) <= len(text):
            return ""
        return result2
    except Exception:
        return ""


def _journal(op: str, joke_id: str, data: dict) -> None:
    entry = {"ts": datetime.datetime.utcnow().isoformat() + "Z", "id": joke_id, "op": op, "data": data}
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _write_jokes(jokes: list) -> None:
    tmp = DATA.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for j in jokes:
            f.write(json.dumps(j) + "\n")
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(DATA)  # atomic: original file untouched if write fails


def save_text(joke_id: str, text: str) -> None:
    jokes = load_jokes()
    for j in jokes:
        if j["id"] == joke_id:
            j["text"] = text.strip()
    _write_jokes(jokes)
    _journal("save_text", joke_id, {"text": text.strip()})


def load_jokes() -> list[dict]:
    return [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]


def save_joke(joke_id: str, reasoning: str, rating=None, draft: dict | None = None) -> None:
    jokes = load_jokes()
    changes: dict = {"reasoning": reasoning.strip(), "reviewed": True}
    for j in jokes:
        if j["id"] == joke_id:
            j["reasoning"] = reasoning.strip()
            j["reviewed"] = True
            if rating is not None:
                j["rating"] = float(rating)
                changes["rating"] = float(rating)
            if draft is not None:
                cleaned = {k: draft.get(k, "") for k in ("belief", "pivot", "verdict", "craft")}
                j["reasoning_draft"] = cleaned
                changes["reasoning_draft"] = cleaned
    _write_jokes(jokes)
    _journal("save_joke", joke_id, changes)


# ── HTML ──────────────────────────────────────────────────────────────────────
HTML = r"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reasoning Editor</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Spectral:ital,wght@0,400;0,600;1,400&family=Space+Grotesk:wght@400;500;600&display=swap">
<style>
  :root {
    --bg:#faf9f7; --bg2:#f0ede7; --fg:#1c1917; --fg2:#78716c;
    --accent:#2a5885; --border:#d6d0c8; --radius:8px;
    --green:#166534; --green-bg:#dcfce7;
    --amber:#92400e; --amber-bg:#fef3c7;
    --flash:#bbf7d0;
    color-scheme: light;
  }
  @media (prefers-color-scheme:dark){:root:not([data-theme=light]){
    --bg:#18160f;--bg2:#222018;--fg:#e8e4dc;--fg2:#a09880;
    --accent:#6a9fd4;--border:#38352c;
    --green:#4ade80;--green-bg:#14532d;
    --amber:#fbbf24;--amber-bg:#451a03;
    --flash:#14532d; color-scheme:dark;
  }}
  :root[data-theme=dark]{
    --bg:#18160f;--bg2:#222018;--fg:#e8e4dc;--fg2:#a09880;
    --accent:#6a9fd4;--border:#38352c;
    --green:#4ade80;--green-bg:#14532d;
    --amber:#fbbf24;--amber-bg:#451a03;
    --flash:#14532d; color-scheme:dark;
  }
  *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
  body{font-family:'Space Grotesk',system-ui,sans-serif;background:var(--bg);color:var(--fg);min-height:100vh;display:flex;flex-direction:column}

  /* topbar */
  .topbar{position:sticky;top:0;z-index:10;background:var(--bg2);border-bottom:1px solid var(--border);padding:10px 20px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
  .topbar h1{font-size:14px;font-weight:600;flex:none}
  .filter-group{display:flex;gap:4px}
  .filter-btn{font:inherit;font-size:12px;padding:4px 10px 3px;border-radius:5px;border:1px solid var(--border);background:var(--bg);color:var(--fg2);cursor:pointer;display:flex;flex-direction:column;gap:3px;min-width:80px}
  .filter-btn.active{background:var(--accent);color:#fff;border-color:var(--accent)}
  .filter-btn.active .tab-bar{background:rgba(255,255,255,.35)}
  .filter-btn.active .tab-fill{background:#fff}
  .tab-label{display:flex;justify-content:space-between;align-items:center;gap:6px;white-space:nowrap}
  .tab-bar{height:3px;background:var(--border);border-radius:2px;overflow:hidden;width:100%}
  .tab-fill{height:100%;border-radius:2px;background:var(--accent);transition:width .4s}
  .prog-wrap{display:flex;align-items:center;gap:8px;flex:1;min-width:140px}
  .prog-bar{flex:1;height:5px;background:var(--border);border-radius:3px;overflow:hidden}
  .prog-fill{height:100%;background:var(--accent);border-radius:3px;transition:width .3s}
  .prog-label{font-size:11px;color:var(--fg2);white-space:nowrap}
  .save-status{font-size:11px;color:var(--fg2);min-width:60px;text-align:right;transition:color .2s}
  .save-status.ok{color:var(--green)}.save-status.err{color:#ef4444}

  /* main */
  .main{flex:1;padding:20px;max-width:820px;width:100%;margin:0 auto;display:flex;flex-direction:column;gap:14px}

  /* joke card */
  .joke-card{background:var(--bg2);border:1px solid var(--border);border-radius:var(--radius);padding:18px 22px}
  .joke-meta{display:flex;align-items:center;gap:6px;margin-bottom:12px;flex-wrap:wrap}
  .badge{font-size:10px;font-weight:600;padding:2px 6px;border-radius:4px;text-transform:uppercase;letter-spacing:.04em}
  .b-id{background:var(--border);color:var(--fg2)}
  .b-gen{background:var(--amber-bg);color:var(--amber)}
  .b-found{background:var(--green-bg);color:var(--green)}
  .b-test{background:var(--accent);color:#fff;opacity:.85}
  .b-train{background:var(--border);color:var(--fg2)}
  .b-draft{background:var(--amber-bg);color:var(--amber);animation:pulse 2s infinite}
  .b-fresh{background:#fee2e2;color:#dc2626}
  .b-partial{background:#fef9c3;color:#a16207}
  .b-solid{background:var(--green-bg);color:var(--green)}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.6}}
  .rating{margin-left:auto;font-size:12px;color:var(--fg2)}
  .rating b{color:var(--fg)}
  .joke-text{font-family:'Spectral',Georgia,serif;font-size:18px;line-height:1.65}
  .expand-panel{margin-top:12px;display:flex;flex-direction:column;gap:8px}
  .expand-label{font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--fg);opacity:.7}
  .expand-result{font-family:'Spectral',Georgia,serif;font-size:15px;line-height:1.65;background:var(--bg);border:1.5px solid var(--accent);border-radius:var(--radius);padding:12px 16px;color:var(--fg);resize:vertical;width:100%;box-sizing:border-box}
  .expand-actions{display:flex;gap:8px;align-items:center}
  .expand-btn{font-size:12px;padding:5px 12px}
  .expand-spinner{display:inline-block;width:10px;height:10px;border:2px solid var(--border);border-top-color:var(--accent);border-radius:50%;animation:spin .6s linear infinite;margin-right:6px;vertical-align:middle;display:none}
  .expand-spinner.active{display:inline-block}

  /* ref cards */
  .refs{display:flex;flex-direction:column;gap:8px}
  .ref-card{background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);padding:12px 16px}
  .ref-label{font-size:10px;font-weight:600;color:var(--fg2);margin-bottom:4px;text-transform:uppercase;letter-spacing:.04em}
  .ref-text{font-family:'Spectral',serif;font-size:14px;color:var(--fg);line-height:1.5}
  .ref-reason{font-size:12px;color:var(--fg2);margin-top:5px;line-height:1.4}

  /* previous reasoning */
  details{background:var(--bg2);border:1px solid var(--border);border-radius:var(--radius)}
  details summary{padding:10px 16px;font-size:12px;font-weight:600;color:var(--fg2);cursor:pointer;list-style:none;display:flex;align-items:center;gap:6px}
  details summary::before{content:'▶';font-size:9px;transition:transform .15s}
  details[open] summary::before{transform:rotate(90deg)}
  .prev-text{padding:0 16px 12px;font-family:'Spectral',serif;font-size:14px;color:var(--fg2);line-height:1.6;white-space:pre-wrap}

  /* 4 fields */
  .fields{display:flex;flex-direction:column;gap:10px}
  .field{display:flex;flex-direction:column;gap:4px}
  .field-label{font-size:11px;font-weight:600;color:var(--fg2);text-transform:uppercase;letter-spacing:.05em;display:flex;align-items:center;gap:6px}
  .field-label span{font-weight:400;text-transform:none;letter-spacing:0;color:var(--fg2);opacity:.7}
  textarea{font-family:'Spectral',Georgia,serif;font-size:15px;line-height:1.6;background:var(--bg2);color:var(--fg);border:1.5px solid var(--border);border-radius:var(--radius);padding:10px 14px;resize:none;width:100%;outline:none;transition:border-color .15s;overflow:hidden;min-height:48px}
  textarea:focus{border-color:var(--accent)}
  textarea.flash{background:var(--flash);transition:background .5s}
  textarea.optional{opacity:.8}

  /* bottom bar */
  .bottombar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .btn{font:inherit;font-family:'Space Grotesk',system-ui;font-size:13px;font-weight:500;padding:8px 16px;border-radius:var(--radius);cursor:pointer;border:1px solid var(--border);background:var(--bg2);color:var(--fg);transition:background .15s;white-space:nowrap}
  .btn:hover{background:var(--border)}.btn:disabled{opacity:.35;cursor:default}
  .btn.primary{background:var(--accent);color:#fff;border-color:var(--accent)}.btn.primary:hover{opacity:.9}
  .btn.gen{position:relative}
  .btn.gen .spinner{display:none;width:12px;height:12px;border:2px solid rgba(255,255,255,.3);border-top-color:#fff;border-radius:50%;animation:spin .6s linear infinite;margin-right:4px}
  .btn.gen.loading .spinner{display:inline-block}
  .btn.gen.loading .gen-label::after{content:'…'}
  @keyframes spin{to{transform:rotate(360deg)}}

  /* rating row */
  .rating-row{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
  .rating-row label{font-size:11px;font-weight:600;color:var(--fg2);text-transform:uppercase;letter-spacing:.05em;white-space:nowrap}
  .r-btn{font:inherit;font-family:'Space Grotesk',system-ui;font-size:12px;padding:4px 9px;border-radius:5px;border:1px solid var(--border);background:var(--bg);color:var(--fg2);cursor:pointer;transition:all .1s;min-width:38px;text-align:center}
  .r-btn:hover{border-color:var(--accent);color:var(--accent)}
  .r-btn.selected{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:600}
  .r-btn.unrated-warn{border-color:#ef4444;color:#ef4444}
  .r-custom{font:inherit;font-family:'Space Grotesk',system-ui;font-size:12px;width:58px;padding:4px 6px;border-radius:5px;border:1px solid var(--border);background:var(--bg);color:var(--fg);outline:none}
  .r-custom:focus{border-color:var(--accent)}
  .sp{flex:1}
  .hint{font-size:11px;color:var(--fg2);line-height:1.6}
  .hint kbd{font-size:10px;background:var(--border);border-radius:3px;padding:1px 4px}
  .empty{text-align:center;padding:60px 20px;color:var(--fg2);font-size:15px;line-height:1.6}
  .empty strong{color:var(--fg);display:block;font-size:20px;margin-bottom:8px}
  .no-api{background:var(--amber-bg);color:var(--amber);font-size:12px;padding:8px 14px;border-radius:var(--radius);border:1px solid currentColor;opacity:.85}
</style>

<div class="topbar">
  <h1>Reasoning Editor</h1>
  <div class="filter-group">
    <button class="filter-btn active" data-filter="gaps" onclick="setFilter('gaps')">
      <span class="tab-label">Gaps <span id="gap-count"></span></span>
      <div class="tab-bar"><div class="tab-fill" id="gaps-fill" style="width:0%"></div></div>
    </button>
    <button class="filter-btn" data-filter="unreviewed" onclick="setFilter('unreviewed')">
      <span class="tab-label">Unreviewed <span id="unrev-count"></span></span>
      <div class="tab-bar"><div class="tab-fill" id="unrev-fill" style="width:0%"></div></div>
    </button>
    <button class="filter-btn" data-filter="fresh" onclick="setFilter('fresh')">
      <span class="tab-label">Fresh only <span id="fresh-count"></span></span>
      <div class="tab-bar"><div class="tab-fill" id="fresh-fill" style="width:0%"></div></div>
    </button>
    <button class="filter-btn" data-filter="compressed" onclick="setFilter('compressed')">
      <span class="tab-label">Compressed <span id="comp-count"></span></span>
      <div class="tab-bar"><div class="tab-fill" id="comp-fill" style="width:0%"></div></div>
    </button>
    <button class="filter-btn" data-filter="all" onclick="setFilter('all')">
      <span class="tab-label">All <span id="all-count"></span></span>
      <div class="tab-bar"><div class="tab-fill" id="all-fill" style="width:0%"></div></div>
    </button>
  </div>
  <div class="prog-wrap">
    <div class="prog-bar"><div class="prog-fill" id="pfill" style="width:0%"></div></div>
    <div class="prog-label" id="plabel">—</div>
  </div>
  <div class="save-status" id="ss"></div>
</div>

<div class="main" id="main"><p style="padding:40px;color:var(--fg2)">Loading…</p></div>

<script>
const FIELDS = [
  { key:'belief',  label:'Belief',  hint:'What the setup installs as the confident prediction', optional:false },
  { key:'pivot',   label:'Pivot',   hint:'Which word or fact overturns it, and to what reading', optional:false },
  { key:'verdict', label:'Verdict', hint:'Why the flip works, or exactly what breaks it', optional:false },
  { key:'craft',   label:'Craft',   hint:'Delivery or construction note (optional)', optional:true  },
];

let jokes=[], filtered=[], idx=0, filter='gaps', lookup={}, hasApi=false, saveTimer=null;

async function init(){
  const [jRes, apiRes] = await Promise.all([fetch('/api/jokes'), fetch('/api/has-api')]);
  loadExpansions();
  jokes = await jRes.json();
  hasApi = (await apiRes.json()).ok;
  jokes.forEach(j=>lookup[j.id]=j);
  applyFilter();
}

function setFilter(f){
  filter=f;
  document.querySelectorAll('.filter-btn').forEach(b=>b.classList.toggle('active',b.dataset.filter===f));
  idx=0; applyFilter();
}

const STUBS = new Set(['User agreed.','User confirmed.','guilty-narrator payload']);

const NARRATIVE_RE = /\b(walks?\s+into|walking|stumbled?|found?\s+a|went\s+to|sitting\s+at|tells?\s+his|asks?\s+his|arrives?\s+at)\b/i;
const NOT_COMPRESSED = new Set(['j659','j663','j132','j251','j275','j675']);
function isCompressed(j){
  if(NOT_COMPRESSED.has(j.id)) return false;
  if(j.is_generated) return false;
  if(j.not_compressed) return false;
  if(j.compressed) return true;
  const words = j.text.trim().split(/\s+/).length;
  return words < 65 && words > 15 && (NARRATIVE_RE.test(j.text));
}

function applyFilter(){
  const isGap  = j=>j.rating==null||!j.reasoning||!j.reasoning.trim()||STUBS.has(j.reasoning.trim());
  const isUnrev= j=>j.reviewed===false && !isGap(j);
  const isFresh= j=>j.reviewed===false && !isGap(j) && j.hint_quality==='none';
  const isComp = j=>isCompressed(j);
  if(filter==='gaps')            filtered=jokes.filter(isGap);
  else if(filter==='unreviewed') filtered=jokes.filter(isUnrev);
  else if(filter==='fresh')      filtered=jokes.filter(isFresh);
  else if(filter==='compressed') filtered=jokes.filter(isComp);
  else                           filtered=[...jokes];

  const nGap  = jokes.filter(isGap).length;
  const nUnrev= jokes.filter(isUnrev).length;
  const nFresh= jokes.filter(isFresh).length;
  const nComp = jokes.filter(isComp).length;
  const nDone = jokes.filter(j=>!isGap(j)&&!isUnrev(j)).length;
  const n     = jokes.length;

  const gc=document.getElementById('gap-count');   if(gc) gc.textContent='('+nGap+')';
  const uc=document.getElementById('unrev-count'); if(uc) uc.textContent='('+nUnrev+')';
  const fc=document.getElementById('fresh-count'); if(fc) fc.textContent='('+nFresh+')';
  const cc=document.getElementById('comp-count');  if(cc) cc.textContent='('+nComp+')';
  const ac=document.getElementById('all-count');   if(ac) ac.textContent='('+nDone+'/'+n+')';

  const setBar=(id, pct)=>{ const el=document.getElementById(id); if(el) el.style.width=pct+'%'; };
  setBar('gaps-fill',  nGap  ? Math.max(2, Math.round((1-nGap/n)*100))  : 100);
  setBar('unrev-fill', nUnrev? Math.max(2, Math.round((1-nUnrev/n)*100)): 100);
  setBar('fresh-fill', nFresh? Math.max(2, Math.round((1-nFresh/n)*100)): 100);
  setBar('comp-fill',  nComp ? Math.max(2, Math.round((1-nComp/n)*100)) : 100);
  setBar('all-fill',   n     ? Math.round(nDone/n*100)                   : 0);

  updateProg(); render();
}

function updateCounts(){
  const isGap  = j=>j.rating==null||!j.reasoning||!j.reasoning.trim()||STUBS.has(j.reasoning.trim());
  const isUnrev= j=>j.reviewed===false && !isGap(j);
  const isFresh= j=>j.reviewed===false && !isGap(j) && j.hint_quality==='none';
  const isComp = j=>isCompressed(j);
  const nGap  = jokes.filter(isGap).length;
  const nUnrev= jokes.filter(isUnrev).length;
  const nFresh= jokes.filter(isFresh).length;
  const nComp = jokes.filter(isComp).length;
  const nDone = jokes.filter(j=>!isGap(j)&&!isUnrev(j)).length;
  const n     = jokes.length;
  const gc=document.getElementById('gap-count');   if(gc) gc.textContent='('+nGap+')';
  const uc=document.getElementById('unrev-count'); if(uc) uc.textContent='('+nUnrev+')';
  const fc=document.getElementById('fresh-count'); if(fc) fc.textContent='('+nFresh+')';
  const cc=document.getElementById('comp-count');  if(cc) cc.textContent='('+nComp+')';
  const ac=document.getElementById('all-count');   if(ac) ac.textContent='('+nDone+'/'+n+')';
  const setBar=(id,pct)=>{ const el=document.getElementById(id); if(el) el.style.width=pct+'%'; };
  setBar('gaps-fill',  nGap  ? Math.max(2,Math.round((1-nGap/n)*100))  : 100);
  setBar('unrev-fill', nUnrev? Math.max(2,Math.round((1-nUnrev/n)*100)): 100);
  setBar('fresh-fill', nFresh? Math.max(2,Math.round((1-nFresh/n)*100)): 100);
  setBar('comp-fill',  nComp ? Math.max(2,Math.round((1-nComp/n)*100)) : 100);
  setBar('all-fill',   n     ? Math.round(nDone/n*100)                  : 0);
}

function updateProg(){
  const total=filtered.length;
  const filled=filtered.filter(j=>j.reasoning&&j.reasoning.trim()).length;
  const pct=total?Math.round(filled/total*100):100;
  document.getElementById('pfill').style.width=pct+'%';
  document.getElementById('plabel').textContent=total?`${idx+1} / ${total}  (${filled} filled)`:'0 / 0';
}

let pendingRating = null;  // null means use existing j.rating

function setRating(v){
  pendingRating = v;
  document.querySelectorAll('.r-btn').forEach(b=>{
    const match = parseFloat(b.dataset.val)===v;
    b.classList.toggle('selected', match);
    b.classList.remove('unrated-warn');
  });
  if(v!=null){
    const custom=document.getElementById('r-custom');
    // clear custom input if a button was clicked (button click sets v directly)
    if([1,1.5,2,2.5,3,3.5,4,4.5,5].includes(v) && custom) custom.value='';
  }
  scheduleSave();
}

function fieldValues(){
  const vals={};
  FIELDS.forEach(f=>{
    const el=document.getElementById('f-'+f.key);
    vals[f.key]=el?el.value.trim():'';
  });
  return vals;
}

function combineReasoning(vals){
  return FIELDS.map(f=>vals[f.key]).filter(Boolean).join(' ');
}

function findRefs(text){
  if(!text) return [];
  const ids=[...new Set((text.match(/\bj\d{3,4}\b/gi)||[]).map(s=>s.toLowerCase()))];
  return ids.map(id=>lookup[id]).filter(Boolean);
}

function esc(s){
  return (s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\n/g,'<br>');
}

function autoResize(ta){
  ta.style.height='auto';
  ta.style.height=Math.max(48,ta.scrollHeight)+'px';
}

function render(){
  const main=document.getElementById('main');
  if(!filtered.length){
    main.innerHTML=`<div class="empty"><strong>All done.</strong>No jokes match this filter.</div>`;
    return;
  }
  const j=filtered[idx];
  const refs=findRefs(j.reasoning);
  const hasPrev=j.reasoning&&j.reasoning.trim();
  const isDraft = j.reviewed===false;
  const draft = j.reasoning_draft || {};

  main.innerHTML = `
    <div class="joke-card">
      <div class="joke-meta">
        <span class="badge b-id">${j.id}</span>
        <span class="badge ${j.is_generated?'b-gen':'b-found'}">${j.is_generated?'generated':'found'}</span>
        <span class="badge ${j.split==='test'?'b-test':'b-train'}">${j.split||'?'}</span>
        ${j.reviewed===false?'<span class="badge b-draft">draft</span>':''}
        ${j.hint_quality==='none'?'<span class="badge b-fresh" title="Generated fresh — no useful prior reasoning">fresh</span>':j.hint_quality==='partial'?'<span class="badge b-partial" title="Partial clue from prior reasoning">partial</span>':j.hint_quality==='solid'?'<span class="badge b-solid" title="Prior reasoning was used as core">solid</span>':''}
        <span class="rating">Rating: <b>${j.rating??'—'}</b></span>
      </div>
      <div class="joke-text">${esc(j.text)}</div>
      ${isCompressed(j)?`<div id="expand-panel" class="expand-panel">
        <label class="expand-label">Proposed full text <span style="font-weight:400;opacity:.6">(edit or paste your own)</span></label>
        <textarea id="expand-result" class="expand-result" rows="6" placeholder="Paste the full joke text here, or click Find full text…" oninput="onExpandEdit()"></textarea>
        <div class="expand-actions">
          <button class="btn primary" id="accept-btn" onclick="acceptFull()" disabled>Accept</button>
          <button class="btn" onclick="skipFull()">Skip</button>
          <button class="btn expand-btn" id="find-btn" onclick="findFull()" ${!hasApi?'disabled':''}>
            <span class="expand-spinner" id="expand-spinner"></span>Find full text
          </button>
        </div>
      </div>`:''}
    </div>

    <div class="rating-row">
      <label>${j.rating==null?'⚠ Rate this joke':'Rating'}</label>
      ${[1,1.5,2,2.5,3,3.5,4,4.5,5].map(v=>`
        <button class="r-btn ${j.rating===v?'selected':''} ${j.rating==null?'unrated-warn':''}"
          data-val="${v}" onclick="setRating(${v})">${v}</button>`).join('')}
      <input class="r-custom" id="r-custom" type="number" min="1" max="5" step="0.25"
        placeholder="other" oninput="setRating(parseFloat(this.value)||null)">
    </div>

    ${refs.length?`<div class="refs">${refs.map(r=>`
      <div class="ref-card">
        <div class="ref-label">Referenced: ${r.id} · ${r.rating??'?'}</div>
        <div class="ref-text">${esc(r.text)}</div>
        ${r.reasoning?`<div class="ref-reason">${esc(r.reasoning)}</div>`:''}
      </div>`).join('')}</div>`:''}

    ${hasPrev&&!isDraft?`<details><summary>Previous reasoning</summary><div class="prev-text">${esc(j.reasoning)}</div></details>`:''}

    <div class="fields">
      ${FIELDS.map(f=>`
        <div class="field">
          <div class="field-label">${f.label} <span>— ${f.hint}</span></div>
          <textarea id="f-${f.key}" rows="1" placeholder="${f.hint}${f.optional?' (optional)':''}"
            class="${f.optional?'optional':''}"
            oninput="onType(this)"
            onblur="scheduleSave()"
          >${esc(draft[f.key]||'')}</textarea>
        </div>`).join('')}
    </div>

    ${!hasApi?`<div class="no-api">⚠ ANTHROPIC_API_KEY not set — Generate guess unavailable.</div>`:''}

    <div class="bottombar">
      <button class="btn gen" id="gen-btn" onclick="generate()" ${!hasApi?'disabled':''}>
        <span class="spinner"></span><span class="gen-label">Generate guess</span>
      </button>
      <span class="sp"></span>
      <button class="btn" onclick="go(-1)" ${idx===0?'disabled':''}>← Prev</button>
      <button class="btn" onclick="go(1)"  ${idx>=filtered.length-1?'disabled':''}>Next →</button>
      <button id="save-btn" class="btn primary" onclick="save()">Save</button>
      ${!isCompressed(j)?`<button class="btn" title="Flag this joke's text as compressed/shortened" onclick="markCompressed()" style="font-size:11px;opacity:.7">⚑ Compressed</button>`:''}
    </div>
    <div class="hint">
      <kbd>Ctrl</kbd>+<kbd>Enter</kbd> save &nbsp;·&nbsp;
      <kbd>Alt</kbd>+<kbd>←</kbd><kbd>→</kbd> navigate &nbsp;·&nbsp;
      <kbd>Ctrl</kbd>+<kbd>G</kbd> generate
    </div>
  `;

  // auto-resize all textareas
  FIELDS.forEach(f=>{
    const el=document.getElementById('f-'+f.key);
    if(el) autoResize(el);
  });
  document.getElementById('f-belief')?.focus();
  // show pre-fetched expansion if this is a compressed joke
  const jj = filtered[idx];
  if(jj && isCompressed(jj)) showExpansion(jj);
}

function onType(ta){
  autoResize(ta);
  clearTimeout(saveTimer);
  saveTimer=setTimeout(save, 2000);
}

function scheduleSave(){
  clearTimeout(saveTimer);
  saveTimer=setTimeout(save, 300);
}

async function generate(){
  if(!hasApi) return;
  const btn=document.getElementById('gen-btn');
  btn.classList.add('loading'); btn.disabled=true;

  const j=filtered[idx];
  try{
    const res=await fetch('/api/guess',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:j.id}),
    });
    if(!res.ok) throw new Error(await res.text());
    const g=await res.json();
    if(g._error) throw new Error(g._error);

    FIELDS.forEach(f=>{
      const el=document.getElementById('f-'+f.key);
      if(el && g[f.key]!=null){
        el.value=g[f.key];
        autoResize(el);
      }
    });
    setStatus('Generated','ok');
  }catch(e){
    setStatus('Error: '+e.message,'err');
  }finally{
    btn.classList.remove('loading'); btn.disabled=false;
  }
}

async function save(){
  clearTimeout(saveTimer);
  const j=filtered[idx];
  if(!j) return;
  const vals=fieldValues();
  const reasoning=combineReasoning(vals);

  // Don't overwrite non-empty existing data with an empty save (e.g. blur after navigation)
  if(!reasoning && j.reasoning && j.reasoning.trim()) return;

  const saveBtn=document.getElementById('save-btn');
  const ratingToSave = pendingRating !== null ? pendingRating : (j.rating ?? null);
  const hasDraft = Object.values(vals).some(v => v.trim());
  try{
    const res=await fetch('/api/save',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:j.id, reasoning, rating:ratingToSave, ...(hasDraft ? {draft:vals} : {})}),
    });
    if(!res.ok) throw new Error();
    j.reasoning=reasoning;
    j.reasoning_draft=vals;
    if(ratingToSave!==null){ j.rating=ratingToSave; lookup[j.id].rating=ratingToSave; }
    lookup[j.id].reasoning=reasoning;
    lookup[j.id].reasoning_draft=vals;

    j.reviewed=true; lookup[j.id].reviewed=true;
    if(saveBtn){ saveBtn.textContent='Saved ✓'; saveBtn.disabled=true; }
    setTimeout(()=>{ if(saveBtn){ saveBtn.textContent='Save'; saveBtn.disabled=false; } }, 1800);
    updateProg();
    updateCounts();
  }catch{
    if(saveBtn){ saveBtn.textContent='Failed'; }
    setTimeout(()=>{ if(saveBtn){ saveBtn.textContent='Save'; saveBtn.disabled=false; } }, 2000);
  }
}

function go(dir){
  save();
  pendingRating=null;
  idx=Math.max(0,Math.min(filtered.length-1,idx+dir));
  updateProg(); render();
  clearTimeout(saveTimer);  // render() triggers blur on old textareas → new timer; kill it
}

function setStatus(msg,cls){
  const el=document.getElementById('ss');
  el.textContent=msg; el.className='save-status '+cls;
  setTimeout(()=>{el.textContent='';el.className='save-status';},2500);
}

document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();save();}
  if((e.ctrlKey||e.metaKey)&&e.key==='g'){e.preventDefault();generate();}
  if(e.altKey&&e.key==='ArrowRight'){e.preventDefault();go(1);}
  if(e.altKey&&e.key==='ArrowLeft'){e.preventDefault();go(-1);}
});

init();

let _foundFullText = '';
let _expansions = {};

async function loadExpansions(){
  try{
    const r = await fetch('/api/expansions');
    _expansions = await r.json();
  } catch(e){}
  const j = filtered[idx];
  if(j && isCompressed(j)) showExpansion(j);
}

function showExpansion(j){
  const ta = document.getElementById('expand-result');
  if(!ta) return;
  const exp = _expansions[j.id];
  if(exp && exp.status === 'done' && exp.text){
    ta.value = exp.text;
    _enableAccept();
  }
  // textarea is always visible — nothing to show/hide
}

function onExpandEdit(){
  const ta = document.getElementById('expand-result');
  if(ta && ta.value.trim()) _enableAccept();
  else _disableAccept();
}

function _enableAccept(){
  const btn = document.getElementById('accept-btn');
  if(btn) btn.disabled = false;
}
function _disableAccept(){
  const btn = document.getElementById('accept-btn');
  if(btn) btn.disabled = true;
}

async function findFull(){
  const j = filtered[idx];
  if(!j) return;
  const btn  = document.getElementById('find-btn');
  const spin = document.getElementById('expand-spinner');
  const ta   = document.getElementById('expand-result');
  if(btn){ btn.disabled=true; }
  if(spin) spin.classList.add('active');
  try{
    const res = await fetch('/api/expand',{
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({id: j.id})
    });
    const data = await res.json();
    if(data.text && data.text.trim().length > j.text.length){
      if(ta){ ta.value = data.text.trim(); _enableAccept(); }
      _expansions[j.id] = {status:'done', text: data.text.trim()};
    } else {
      if(ta && !ta.value.trim()) ta.placeholder = 'No fuller version found — paste manually.';
    }
  } catch(e){
    if(ta && !ta.value.trim()) ta.placeholder = 'Search failed — paste manually.';
  }
  if(btn){ btn.disabled=false; }
  if(spin) spin.classList.remove('active');
}

async function acceptFull(){
  const j = filtered[idx];
  if(!j) return;
  const ta = document.getElementById('expand-result');
  const newText = ta ? ta.value.trim() : '';
  if(!newText) return;
  await fetch('/api/save-text', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id: j.id, text: newText})
  });
  // Always mark as full text — accepting means "this is correct"
  await fetch('/api/mark-not-compressed', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id: j.id})
  });
  const master = jokes.find(x=>x.id===j.id);
  if(master){ master.text = newText; master.not_compressed = true; j.text = newText; j.not_compressed = true; }
  document.querySelector('.joke-text').textContent = newText;
  _disableAccept();
  document.getElementById('accept-btn').textContent = '✓ Saved';
  // Remove from compressed filter immediately
  applyFilter();
}

function skipFull(){
  const ta = document.getElementById('expand-result');
  if(ta) ta.value = '';
  _disableAccept();
}

async function markCompressed(){
  const j = filtered[idx];
  if(!j) return;
  await fetch('/api/mark-compressed', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id: j.id})
  });
  const master = jokes.find(x=>x.id===j.id);
  if(master) master.compressed = true;
  j.compressed = true;
  applyFilter(); render();
}
</script>
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p in ("/", "/index.html"):
            self._ok("text/html", HTML.encode())
        elif p == "/api/jokes":
            self._ok("application/json", json.dumps(load_jokes()).encode())
        elif p == "/api/has-api":
            self._ok("application/json", json.dumps({"ok": _HAS_API}).encode())
        elif p == "/api/expansions":
            with _expansion_lock:
                self._ok("application/json", json.dumps(_expansions).encode())
        else:
            self._send(404, "text/plain", b"Not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        p = urllib.parse.urlparse(self.path).path

        if p == "/api/save":
            try:
                save_joke(body["id"], body.get("reasoning", ""), body.get("rating"), body.get("draft"))
                self._ok("application/json", b'{"ok":true}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        elif p == "/api/guess":
            try:
                joke_id = body["id"]
                joke = next((j for j in load_jokes() if j["id"] == joke_id), None)
                if not joke:
                    self._send(404, "application/json", b'{"error":"not found"}')
                    return
                result = _guess(joke)
                self._ok("application/json", json.dumps(result).encode())
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        elif p == "/api/expand":
            try:
                joke_id = body["id"]
                joke = next((j for j in load_jokes() if j["id"] == joke_id), None)
                if not joke:
                    self._send(404, "application/json", b'{"error":"not found"}')
                    return
                full_text = _expand(joke)
                self._ok("application/json", json.dumps({"text": full_text}).encode())
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        elif p == "/api/save-text":
            try:
                save_text(body["id"], body["text"])
                self._ok("application/json", b'{"ok":true}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        elif p == "/api/mark-not-compressed":
            try:
                joke_id = body["id"]
                jokes = load_jokes()
                for j in jokes:
                    if j["id"] == joke_id:
                        j["not_compressed"] = True
                        j.pop("compressed", None)
                _write_jokes(jokes)
                _journal("mark_not_compressed", joke_id, {"not_compressed": True})
                self._ok("application/json", b'{"ok":true}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        elif p == "/api/mark-compressed":
            try:
                joke_id = body["id"]
                jokes = load_jokes()
                for j in jokes:
                    if j["id"] == joke_id:
                        j["compressed"] = True
                _write_jokes(jokes)
                # expansion must be regenerated offline via expand_compressed.py
                self._ok("application/json", b'{"ok":true}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"error": str(e)}).encode())

        else:
            self._send(404, "text/plain", b"Not found")

    def _ok(self, ctype, body):
        self._send(200, ctype, body)

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def _git_commit_loop(interval: int = 600) -> None:
    import time
    _data_rel    = str(DATA.relative_to(_PROJECT_ROOT))
    _journal_rel = str(JOURNAL.relative_to(_PROJECT_ROOT))
    while True:
        time.sleep(interval)
        try:
            changed = subprocess.run(
                ["git", "diff", "--quiet", _data_rel],
                cwd=_PROJECT_ROOT, capture_output=True,
            ).returncode != 0
            if not changed:
                continue
            ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
            subprocess.run(["git", "add", _data_rel, _journal_rel],
                           cwd=_PROJECT_ROOT, capture_output=True)
            subprocess.run(["git", "commit", "-m", f"auto: reasoning editor saves {ts}"],
                           cwd=_PROJECT_ROOT, capture_output=True)
            print(f"[git] committed editor changes at {ts}")
        except Exception as e:
            print(f"[git] commit failed: {e}")


if __name__ == "__main__":
    import socket as _socket
    port = 5050
    http.server.HTTPServer.allow_reuse_address = True
    server = http.server.HTTPServer(("localhost", port), Handler)
    url = f"http://localhost:{port}"
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    _commit_thread = threading.Thread(target=_git_commit_loop, daemon=True)
    _commit_thread.start()
    print(f"Reasoning editor → {url}")
    if not _HAS_API:
        print("  ⚠  ANTHROPIC_API_KEY not set — Generate guess will be disabled.")
    print("Ctrl+C to stop.")
    server.serve_forever()
