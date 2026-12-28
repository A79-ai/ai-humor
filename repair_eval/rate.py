#!/usr/bin/env python3
"""
Build a human-rating HTML flash-card sheet from repair eval results.

Usage:
    python jokes/repair_eval/rate.py --results runs/repair_eval_YYYYMMDD/results.jsonl \
        --out runs/repair_eval_YYYYMMDD/rate.html
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random


CHEETAH_IDS = {"j252", "j251"}
NAT_PAIR_IDS = set()
J254_ID = "j254"


def build_rate_html(results: list[dict], out_path: pathlib.Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    damaged_rows = [r for r in results if not r.get("is_control")]
    control_rows = [r for r in results if r.get("is_control")]

    # For each damaged row, collect unique repairs across H0-H3
    cards = []
    for row in damaged_rows:
        repairs_by_text: dict[str, list[int]] = {}
        for rep in row.get("repairs", []):
            result = rep.get("result", {})
            if "repair" in result:
                text = result["repair"].strip()
                lvl = rep["level"]
                if text not in repairs_by_text:
                    repairs_by_text[text] = []
                repairs_by_text[text].append(lvl)

        # Shuffle repair order
        unique_repairs = list(repairs_by_text.items())
        rng.shuffle(unique_repairs)

        cards.append({
            "joke_id": row["joke_id"],
            "original": row["original"],
            "degraded": row["degraded"],
            "operator": row.get("operator", ""),
            "repair_type": row.get("repair_type", ""),
            "damage_author": row.get("damage_author", ""),
            "is_cheetah": row["joke_id"] in CHEETAH_IDS,
            "is_nat_pair": row["joke_id"] in NAT_PAIR_IDS,
            "is_j254": row["joke_id"] == J254_ID,
            "repairs": unique_repairs,  # list of (text, [levels])
            "recall": row.get("recall", {}),
        })

    # Shuffle card order (but put cheetah/nat-pair at end)
    main_cards = [c for c in cards if not c["is_cheetah"] and not c["is_nat_pair"]]
    special_cards = [c for c in cards if c["is_cheetah"] or c["is_nat_pair"]]
    rng.shuffle(main_cards)
    all_cards = main_cards + special_cards

    total_items = len(all_cards)
    est_minutes = max(1, round(total_items * 20 / 60))

    cards_json = json.dumps(all_cards, ensure_ascii=False)
    controls_json = json.dumps(control_rows, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Joke Repair Rating</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600&family=Spectral:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">
<style>
:root {{
  --bg: #f8f7f4;
  --surface: #ffffff;
  --border: #e2ddd8;
  --text: #1a1816;
  --muted: #6b6560;
  --accent: #2d6a4f;
  --accent-light: #d8f3dc;
  --danger: #c0392b;
  --warn: #e67e22;
  --radius: 12px;
  --shadow: 0 2px 12px rgba(0,0,0,0.08);
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{
  font-family: 'Space Grotesk', sans-serif;
  background: var(--bg);
  color: var(--text);
  min-height: 100vh;
  padding: 24px 16px;
}}
.header {{
  max-width: 760px;
  margin: 0 auto 24px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}}
.header h1 {{ font-size: 1.1rem; font-weight: 600; color: var(--muted); letter-spacing: 0.03em; }}
.progress-info {{ font-size: 0.85rem; color: var(--muted); }}
.card {{
  max-width: 760px;
  margin: 0 auto 32px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  overflow: hidden;
}}
.card-header {{
  padding: 16px 20px;
  background: #f2efeb;
  border-bottom: 1px solid var(--border);
  display: flex;
  justify-content: space-between;
  align-items: center;
}}
.card-header .meta {{ font-size: 0.8rem; color: var(--muted); }}
.card-header .badge {{
  font-size: 0.75rem;
  padding: 3px 8px;
  border-radius: 20px;
  background: var(--accent-light);
  color: var(--accent);
  font-weight: 500;
}}
.card-body {{ padding: 20px; }}
.section-label {{
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
  margin-bottom: 8px;
}}
.joke-text {{
  font-family: 'Spectral', serif;
  font-size: 1.05rem;
  line-height: 1.6;
  padding: 14px 16px;
  border-radius: 8px;
  margin-bottom: 16px;
}}
.damaged-text {{
  background: #fff8f0;
  border-left: 3px solid var(--warn);
}}
.original-text {{
  background: #f0fff4;
  border-left: 3px solid var(--accent);
}}
.question {{
  font-size: 1rem;
  font-weight: 500;
  margin-bottom: 16px;
  padding: 12px 16px;
  background: #f9f7f4;
  border-radius: 8px;
  border: 1px solid var(--border);
}}
.btn-row {{
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}}
.btn {{
  padding: 10px 20px;
  border-radius: 8px;
  border: 2px solid var(--border);
  background: var(--surface);
  font-family: 'Space Grotesk', sans-serif;
  font-size: 0.9rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  color: var(--text);
}}
.btn:hover {{ border-color: var(--accent); color: var(--accent); }}
.btn.selected {{ background: var(--accent); border-color: var(--accent); color: white; }}
.btn.danger-btn {{ border-color: var(--danger); color: var(--danger); }}
.btn.danger-btn.selected {{ background: var(--danger); color: white; }}
.repair-block {{
  border: 1px solid var(--border);
  border-radius: 8px;
  margin-bottom: 16px;
  overflow: hidden;
}}
.repair-block-header {{
  padding: 10px 14px;
  background: #f9f7f4;
  border-bottom: 1px solid var(--border);
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--muted);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}}
.repair-block-body {{ padding: 14px; }}
.rating-row {{
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
  align-items: center;
}}
.rating-label {{ font-size: 0.8rem; color: var(--muted); }}
.rating-btn {{
  width: 36px;
  height: 36px;
  border-radius: 6px;
  border: 1.5px solid var(--border);
  background: var(--surface);
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
}}
.rating-btn:hover {{ border-color: var(--accent); }}
.rating-btn.selected {{ background: var(--accent); border-color: var(--accent); color: white; }}
textarea.note {{
  width: 100%;
  margin-top: 8px;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-family: 'Space Grotesk', sans-serif;
  font-size: 0.85rem;
  resize: vertical;
  min-height: 48px;
}}
.reveal-btn {{
  margin-top: 12px;
  font-size: 0.85rem;
  padding: 8px 16px;
  border-radius: 6px;
  border: 1px dashed var(--border);
  background: transparent;
  cursor: pointer;
  color: var(--muted);
  font-family: 'Space Grotesk', sans-serif;
}}
.reveal-btn:hover {{ border-color: var(--accent); color: var(--accent); }}
.hidden {{ display: none; }}
.card-footer {{
  padding: 16px 20px;
  border-top: 1px solid var(--border);
  background: #f9f7f4;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}}
.next-btn {{
  padding: 12px 28px;
  background: var(--accent);
  color: white;
  border: none;
  border-radius: 8px;
  font-family: 'Space Grotesk', sans-serif;
  font-size: 0.95rem;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.15s;
}}
.next-btn:hover {{ opacity: 0.9; }}
.skip-btn {{
  font-size: 0.85rem;
  padding: 8px 16px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
  font-family: 'Space Grotesk', sans-serif;
  color: var(--muted);
}}
.download-section {{
  max-width: 760px;
  margin: 0 auto;
  text-align: center;
  padding: 32px 20px;
  display: none;
}}
.download-section h2 {{ margin-bottom: 12px; }}
.download-btn {{
  padding: 14px 32px;
  background: var(--accent);
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  font-family: 'Space Grotesk', sans-serif;
}}
.special-badge {{
  display: inline-block;
  font-size: 0.72rem;
  padding: 2px 8px;
  border-radius: 20px;
  background: #fff3cd;
  color: #856404;
  font-weight: 600;
  margin-left: 8px;
}}
#not-worse-label {{
  font-size: 0.85rem;
  color: var(--muted);
  margin-top: 4px;
}}
</style>
</head>
<body>

<div class="header">
  <h1>Joke Repair Rating Sheet</h1>
  <div class="progress-info" id="progress-info">
    Item <span id="current-idx">1</span> of {total_items} &nbsp;|&nbsp;
    ~<span id="est-time">{est_minutes}</span> min remaining
  </div>
</div>

<div id="card-container"></div>
<div class="download-section" id="download-section">
  <h2>All done!</h2>
  <p style="margin-bottom:20px; color: var(--muted);">Click to download your ratings JSON.</p>
  <button class="download-btn" onclick="downloadAnswers()">Download ratings.json</button>
</div>

<script>
const CARDS = {cards_json};
const CONTROLS = {controls_json};

let currentIdx = 0;
const answers = [];

function updateProgress() {{
  const remaining = CARDS.length - currentIdx;
  document.getElementById('current-idx').textContent = currentIdx + 1;
  document.getElementById('est-time').textContent = Math.max(1, Math.round(remaining * 20 / 60));
}}

function renderCard(idx) {{
  if (idx >= CARDS.length) {{
    document.getElementById('card-container').innerHTML = '';
    document.getElementById('download-section').style.display = 'block';
    return;
  }}
  const card = CARDS[idx];
  updateProgress();

  const specialBadge = card.is_cheetah ? '<span class="special-badge">Anchored</span>' :
                        card.is_nat_pair ? '<span class="special-badge">Natural pair</span>' : '';

  let repairBlocks = '';
  card.repairs.forEach((item, i) => {{
    const [text, levels] = item;
    repairBlocks += `
      <div class="repair-block" id="repair-block-${{idx}}-${{i}}">
        <div class="repair-block-header">Repair ${{String.fromCharCode(65+i)}}</div>
        <div class="repair-block-body">
          <div class="joke-text" style="background:#f9f7f4; border-left: 3px solid #ccc; margin-bottom:10px;">${{escHtml(text)}}</div>
          <div class="btn-row" id="verdict-row-${{idx}}-${{i}}">
            <button class="btn" onclick="selectVerdict(${{idx}}, ${{i}}, 'restored')">Restored</button>
            <button class="btn" onclick="selectVerdict(${{idx}}, ${{i}}, 'partly')">Partly restored</button>
            <button class="btn" onclick="selectVerdict(${{idx}}, ${{i}}, 'not_restored')">Not restored</button>
            <button class="btn danger-btn" onclick="selectVerdict(${{idx}}, ${{i}}, 'worse')">Worse</button>
          </div>
          ${{card.is_j254 ? `
          <div class="rating-row">
            <span class="rating-label">Quality 1–5:</span>
            ${{[1,2,3,4,5].map(n => `<button class="rating-btn" onclick="selectRating(${{idx}}, ${{i}}, ${{n}})" id="rating-${{idx}}-${{i}}-${{n}}">${{n}}</button>`).join('')}}
          </div>` : ''}}
          <textarea class="note" id="note-${{idx}}-${{i}}" placeholder="Optional note..."></textarea>
        </div>
      </div>`;
  }});

  const html = `
    <div class="card" id="card-${{idx}}">
      <div class="card-header">
        <span class="meta">#${{idx+1}} &nbsp;·&nbsp; ${{card.joke_id}} &nbsp;·&nbsp; ${{card.repair_type || card.operator}}${{specialBadge}}</span>
        ${{card.damage_author ? `<span class="badge">${{card.damage_author}}-damaged</span>` : ''}}
      </div>
      <div class="card-body">
        <div class="question">Is the damaged version actually worse than the original?</div>
        <div class="section-label">Damaged version</div>
        <div class="joke-text damaged-text">${{escHtml(card.degraded)}}</div>
        <div id="not-worse-row-${{idx}}">
          <div class="btn-row">
            <button class="btn" onclick="markNotWorse(${{idx}})">Mark as not worse (skip repairs)</button>
          </div>
          <div id="not-worse-label"></div>
        </div>
        <div id="repairs-section-${{idx}}">
          <div class="section-label" style="margin-top:16px;">Repairs to evaluate</div>
          ${{repairBlocks}}
          <button class="reveal-btn" onclick="revealOriginal(${{idx}})">Reveal original</button>
          <div class="hidden" id="original-reveal-${{idx}}">
            <div class="section-label" style="margin-top:16px;">Original</div>
            <div class="joke-text original-text">${{escHtml(card.original)}}</div>
          </div>
        </div>
      </div>
      <div class="card-footer">
        <button class="skip-btn" onclick="skipCard(${{idx}})">Skip</button>
        <button class="next-btn" onclick="submitCard(${{idx}})">Next &rarr;</button>
      </div>
    </div>`;

  document.getElementById('card-container').innerHTML = html;
  window.scrollTo(0, 0);
}}

function escHtml(s) {{
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\\n/g,'<br>');
}}

function selectVerdict(cardIdx, repairIdx, verdict) {{
  const row = document.getElementById(`verdict-row-${{cardIdx}}-${{repairIdx}}`);
  row.querySelectorAll('.btn').forEach(b => b.classList.remove('selected'));
  event.target.classList.add('selected');
  if (!window._verdicts) window._verdicts = {{}};
  if (!window._verdicts[cardIdx]) window._verdicts[cardIdx] = {{}};
  window._verdicts[cardIdx][repairIdx] = verdict;
}}

function selectRating(cardIdx, repairIdx, rating) {{
  for (let n = 1; n <= 5; n++) {{
    const btn = document.getElementById(`rating-${{cardIdx}}-${{repairIdx}}-${{n}}`);
    if (btn) btn.classList.toggle('selected', n === rating);
  }}
  if (!window._ratings) window._ratings = {{}};
  if (!window._ratings[cardIdx]) window._ratings[cardIdx] = {{}};
  window._ratings[cardIdx][repairIdx] = rating;
}}

function markNotWorse(cardIdx) {{
  if (!window._not_worse) window._not_worse = new Set();
  window._not_worse.add(cardIdx);
  document.getElementById(`not-worse-row-${{cardIdx}}`).innerHTML = '<p style="color:var(--accent);font-weight:600;margin-bottom:8px;">Marked as not worse — will be excluded from main table.</p>';
  const repairs = document.getElementById(`repairs-section-${{cardIdx}}`);
  if (repairs) repairs.style.opacity = '0.4';
}}

function revealOriginal(cardIdx) {{
  const el = document.getElementById(`original-reveal-${{cardIdx}}`);
  if (el) el.classList.remove('hidden');
}}

function submitCard(cardIdx) {{
  const card = CARDS[cardIdx];
  const not_worse = window._not_worse && window._not_worse.has(cardIdx);
  const repair_verdicts = [];
  card.repairs.forEach((item, i) => {{
    const [text, levels] = item;
    const verdict = (window._verdicts && window._verdicts[cardIdx] && window._verdicts[cardIdx][i]) || null;
    const rating = (window._ratings && window._ratings[cardIdx] && window._ratings[cardIdx][i]) || null;
    const note = (document.getElementById(`note-${{cardIdx}}-${{i}}`) || {{}}).value || '';
    repair_verdicts.push({{ repair_text: text, levels, verdict, rating, note }});
  }});
  answers.push({{
    joke_id: card.joke_id,
    operator: card.operator,
    repair_type: card.repair_type,
    damage_author: card.damage_author,
    not_worse,
    repair_verdicts,
    is_cheetah: card.is_cheetah,
    is_nat_pair: card.is_nat_pair,
    is_j254: card.is_j254,
  }});
  currentIdx++;
  renderCard(currentIdx);
}}

function skipCard(cardIdx) {{
  answers.push({{ joke_id: CARDS[cardIdx].joke_id, skipped: true }});
  currentIdx++;
  renderCard(currentIdx);
}}

function downloadAnswers() {{
  const payload = {{ answers, controls: CONTROLS, exported_at: new Date().toISOString() }};
  const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: 'application/json' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'repair_ratings.json';
  a.click();
}}

renderCard(0);
</script>
</body>
</html>"""

    out_path.write_text(html, encoding="utf-8")
    print(f"Rate sheet written: {out_path} ({len(damaged_rows)} damaged cards)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build rating HTML from repair results.")
    ap.add_argument("--results", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    results = [json.loads(l) for l in args.results.read_text(encoding="utf-8").splitlines() if l.strip()]
    build_rate_html(results, args.out, seed=args.seed)


if __name__ == "__main__":
    main()
