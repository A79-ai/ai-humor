#!/usr/bin/env python3
"""
Local reasoning editor for jokes/data/jokes.jsonl.

Usage:
    python3 jokes/scripts/reasoning_editor.py

Needs ANTHROPIC_API_KEY in env for the "Generate guess" feature.
Opens http://localhost:5050 automatically.  Ctrl+C to stop.
"""
import http.server
import json
import os
import pathlib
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
DATA = ROOT / "data" / "jokes.jsonl"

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


def load_jokes() -> list[dict]:
    return [json.loads(l) for l in open(DATA, encoding="utf-8") if l.strip()]


def save_joke(joke_id: str, reasoning: str, rating=None) -> None:
    jokes = load_jokes()
    for j in jokes:
        if j["id"] == joke_id:
            j["reasoning"] = reasoning.strip()
            j["reviewed"] = True  # mark as human-reviewed on every save
            if rating is not None:
                j["rating"] = float(rating)
    with open(DATA, "w", encoding="utf-8") as f:
        for j in jokes:
            f.write(json.dumps(j) + "\n")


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
  .filter-btn{font:inherit;font-size:12px;padding:3px 10px;border-radius:5px;border:1px solid var(--border);background:var(--bg);color:var(--fg2);cursor:pointer}
  .filter-btn.active{background:var(--accent);color:#fff;border-color:var(--accent)}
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
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.6}}
  .rating{margin-left:auto;font-size:12px;color:var(--fg2)}
  .rating b{color:var(--fg)}
  .joke-text{font-family:'Spectral',Georgia,serif;font-size:18px;line-height:1.65}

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
    <button class="filter-btn active" data-filter="gaps" onclick="setFilter('gaps')">Gaps <span id="gap-count"></span></button>
    <button class="filter-btn" data-filter="unreviewed" onclick="setFilter('unreviewed')">Unreviewed <span id="unrev-count"></span></button>
    <button class="filter-btn" data-filter="all" onclick="setFilter('all')">All</button>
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

function applyFilter(){
  const isGap  = j=>j.rating==null||!j.reasoning||!j.reasoning.trim()||STUBS.has(j.reasoning.trim());
  const isUnrev= j=>j.reviewed===false && !isGap(j);
  if(filter==='gaps')       filtered=jokes.filter(isGap);
  else if(filter==='unreviewed') filtered=jokes.filter(isUnrev);
  else filtered=[...jokes];

  const gc=document.getElementById('gap-count');
  if(gc) gc.textContent='('+jokes.filter(isGap).length+')';
  const uc=document.getElementById('unrev-count');
  if(uc) uc.textContent='('+jokes.filter(isUnrev).length+')';
  updateProg(); render();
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
  const draft = isDraft && j.reasoning_draft ? j.reasoning_draft : {};

  main.innerHTML = `
    <div class="joke-card">
      <div class="joke-meta">
        <span class="badge b-id">${j.id}</span>
        <span class="badge ${j.is_generated?'b-gen':'b-found'}">${j.is_generated?'generated':'found'}</span>
        <span class="badge ${j.split==='test'?'b-test':'b-train'}">${j.split||'?'}</span>
        ${j.reviewed===false?'<span class="badge b-draft">draft</span>':''}
        <span class="rating">Rating: <b>${j.rating??'—'}</b></span>
      </div>
      <div class="joke-text">${esc(j.text)}</div>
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

  const saveBtn=document.getElementById('save-btn');
  const ratingToSave = pendingRating !== null ? pendingRating : (j.rating ?? null);
  try{
    const res=await fetch('/api/save',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:j.id, reasoning, rating:ratingToSave}),
    });
    if(!res.ok) throw new Error();
    j.reasoning=reasoning;
    if(ratingToSave!==null){ j.rating=ratingToSave; lookup[j.id].rating=ratingToSave; }
    lookup[j.id].reasoning=reasoning;

    if(saveBtn){ saveBtn.textContent='Saved ✓'; saveBtn.disabled=true; }
    setTimeout(()=>{ if(saveBtn){ saveBtn.textContent='Save'; saveBtn.disabled=false; } }, 1800);
    updateProg();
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
        else:
            self._send(404, "text/plain", b"Not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        p = urllib.parse.urlparse(self.path).path

        if p == "/api/save":
            try:
                save_joke(body["id"], body.get("reasoning", ""), body.get("rating"))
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


if __name__ == "__main__":
    import socket as _socket
    port = 5050
    http.server.HTTPServer.allow_reuse_address = True
    server = http.server.HTTPServer(("localhost", port), Handler)
    url = f"http://localhost:{port}"
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    print(f"Reasoning editor → {url}")
    if not _HAS_API:
        print("  ⚠  ANTHROPIC_API_KEY not set — Generate guess will be disabled.")
    print("Ctrl+C to stop.")
    server.serve_forever()
