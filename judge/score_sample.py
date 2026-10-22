#!/usr/bin/env python3
"""Score a specific set of joke IDs and report before/after comparison.

Usage:
    python score_sample.py --api-key sk-ant-...
"""
import json, os, sys, threading, argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

JUDGE_DIR = Path(__file__).parent
sys.path.insert(0, str(JUDGE_DIR))
import judge as jmod
import anthropic

SAMPLE_IDS = [
    # conflict set
    'j016','j200','j845','j123','j188','j023','j020','j015','j048',
    'j638','j597','j596','j687','j022','j021','j530','j019','j002',
    'j643','j624','j276','j717','j748','j599','j595',
    # random sample (seed=99)
    'j450','j426','j235','j671','j214','j270','j290','j163','j851','j112',
    'j293','j817','j429','j589','j768','j788','j603','j115','j697','j545',
    'j469','j810','j685','j660','j255','j418','j434','j766','j249','j183',
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-key', default=os.environ.get('ANTHROPIC_API_KEY'))
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--temperature', type=float, default=0,
                    help='Sampling temperature (default: 0). Values >0 disable caching.')
    ap.add_argument('--samples', type=int, default=1,
                    help='API calls per joke; scores averaged (default: 1). Values >1 disable caching.')
    ap.add_argument('--include-in-prompt', action='store_true',
                    help='Include in_judge_prompt jokes (skipped by default)')
    args = ap.parse_args()
    if not args.api_key:
        print("ERROR: --api-key or ANTHROPIC_API_KEY required"); sys.exit(1)

    client = anthropic.Anthropic(api_key=args.api_key)
    jokes = {r['id']: r for r in [json.loads(l)
             for l in (JUDGE_DIR.parent / 'data' / 'jokes.jsonl').read_text().splitlines() if l.strip()]}
    old_scores = {d['id']: float(d['score'])
                  for d in [json.loads(l) for l in (JUDGE_DIR / 'scores.jsonl').read_text().splitlines() if l.strip()]}

    all_candidates = [jokes[id_] for id_ in SAMPLE_IDS if id_ in jokes]
    skipped = [r for r in all_candidates if r.get('in_judge_prompt') and not args.include_in_prompt]
    to_score = [r for r in all_candidates if not r.get('in_judge_prompt') or args.include_in_prompt]

    if skipped:
        print(f"Skipping {len(skipped)} in_judge_prompt records (use --include-in-prompt to override):")
        for r in skipped:
            print(f"  {r['id']}  [{r['in_judge_prompt']}]")
    print(f"Scoring {len(to_score)} jokes...")

    results = {}
    lock = threading.Lock()
    counter = [0]
    total_cost = [0.0]

    def score_one(r):
        res = jmod.call_api(client, r['id'], r['text'],
                            temperature=args.temperature, samples=args.samples)
        with lock:
            counter[0] += 1
            score = res.get('score')
            cost = jmod.estimate_cost(res.get('usage') or {})
            total_cost[0] += cost
            cached = res.get('usage') is None
            tag = 'cached' if cached else f'${cost:.4f}'
            old = old_scores.get(r['id'], '—')
            human = r.get('rating', '—')
            old_str = f"{old:.2f}" if isinstance(old, float) else str(old)
            score_str = f"{score:.2f}" if score is not None else "ERROR"
            print(f"[{counter[0]:3}/{len(to_score)}] {r['id']}  human={human}  old={old_str}  new={score_str}  ({tag})")
        return r['id'], res

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(score_one, r): r for r in to_score}
        for fut in as_completed(futures):
            id_, res = fut.result()
            results[id_] = res

    print(f"\nTotal cost: ${total_cost[0]:.4f}")

    # Merge new scores back into scores.jsonl
    scores_path = JUDGE_DIR / 'scores.jsonl'
    all_scores = {d['id']: float(d['score'])
                  for d in [json.loads(l) for l in scores_path.read_text().splitlines() if l.strip()]}
    for id_, res in results.items():
        if res.get('score') is not None:
            all_scores[id_] = res['score']

    # Preserve original order
    orig_order = [json.loads(l)['id'] for l in scores_path.read_text().splitlines() if l.strip()]
    with open(scores_path, 'w', encoding='utf-8') as f:
        for id_ in orig_order:
            if id_ in all_scores:
                f.write(json.dumps({'id': id_, 'score': all_scores[id_]}) + '\n')

    print(f"scores.jsonl updated.")

    # Report conflicts
    print("\n=== CONFLICT REPORT (|new_score - human| >= 0.75) ===")
    print(f"{'ID':<10} {'Human':>6} {'Old':>6} {'New':>6} {'Δold':>7} {'Δnew':>7}")
    print("-"*55)
    rows = []
    for id_ in SAMPLE_IDS:
        r = jokes.get(id_)
        if not r or r.get('rating') is None: continue
        res = results.get(id_)
        if not res or res.get('score') is None: continue
        human = r['rating']
        old = old_scores.get(id_)
        new = res['score']
        rows.append((abs(new - human), id_, human, old, new))
    for _, id_, human, old, new in sorted(rows, reverse=True):
        old_str = f"{old:.2f}" if old is not None else "  —  "
        delta_old = f"{old-human:+.2f}" if old is not None else "   — "
        delta_new = f"{new-human:+.2f}"
        improvement = (abs(old - human) - abs(new - human)) if old is not None else 0
        flag = " ✓" if improvement >= 0.5 else ""
        print(f"{id_:<10} {human:>6.2f} {old_str:>6} {new:>6.2f} {delta_old:>7} {delta_new:>7}{flag}")

if __name__ == '__main__':
    main()
