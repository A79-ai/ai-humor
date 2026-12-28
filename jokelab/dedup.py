"""Variant-aware near-duplicate detection.

Reddit especially is dominated by reposts and retellings. Exact hashing is
useless because the same joke circulates with different wording, and the
wording is exactly what matters -- a single word changed the rating twice in
this project (mashed-potato/pea-soup phrasing; "orchestra conductor" vs.
"musician in an orchestra").

Design, arrived at by measuring against the real corpus rather than guessing:

* **Unigram-primary, not shingles.** Word n-grams score 0.00 on a genuinely
  reworded variant ("What do suicide bombers fear most?" vs "What is the
  biggest fear of a suicide bomber?") because no 3-gram survives reordering.
  A bag of content words does survive it.

* **Light stemming.** Without it, bombers/bomber costs a whole token on a
  six-token joke.

* **Overlap coefficient alongside Jaccard.** When one telling is several
  times longer than another, Jaccard is dragged down by the union even
  though the short version sits entirely inside the long one.

* **Two tiers, not one.** Near-identical reposts are skipped. Moderate
  variants are still judged and reviewed, because a different telling of the
  same joke can genuinely rate differently -- j027/j028 in this corpus share
  a punchline and scored 2.5 vs 3.5.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable

STOPWORDS = frozenset(
    """
    a an the and or but if then so as at by for from in into of on to with
    is are was were be been being am do does did done have has had having
    i me my we our you your he him his she her it its they them their this
    that these those there here what which who whom when where why how
    not no nor too very can will just dont im said says say get got go
    goes went one said asked replied told about out up down over back
    """.split()
)

_WORD = re.compile(r"[a-z0-9']+")

# Thresholds measured against the project corpus (see tests).
DUPLICATE = 0.75   # near-identical repost: skip it
VARIANT = 0.55     # different telling: keep and judge, but link the cluster


def _stem(word: str) -> str:
    """Deliberately conservative suffix stripping.

    A full Porter stemmer would over-merge; the only goal here is to stop
    trivial plural/tense differences from costing a whole token.
    """
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("ss"):
        return word
    for suffix, minlen in (("ing", 6), ("ed", 4), ("es", 4), ("s", 3)):
        if word.endswith(suffix) and len(word) >= minlen:
            return word[: -len(suffix)]
    return word


def normalize(text: str) -> list[str]:
    """Lowercase, strip punctuation, drop stopwords, light-stem."""
    toks = _WORD.findall(text.lower())
    return [_stem(t) for t in toks if t not in STOPWORDS and len(t) > 1]


def shingles(tokens: list[str], size: int = 3) -> set[str]:
    """Overlapping n-grams -- secondary signal only."""
    if len(tokens) < size:
        return set(tokens)
    return {" ".join(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / len(a | b) if inter else 0.0


def overlap(a: set[str], b: set[str]) -> float:
    """Containment: how much of the smaller set sits inside the larger."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def similarity(a_tokens: list[str], b_tokens: list[str]) -> float:
    """Blended score, robust to both rewording and length mismatch."""
    sa, sb = set(a_tokens), set(b_tokens)
    j = jaccard(sa, sb)
    o = overlap(sa, sb)
    # Overlap is discounted: high containment alone is weaker evidence than
    # genuine mutual similarity, since a short text can sit inside an
    # unrelated long one by coincidence.
    return max(j, o * 0.85)


class Clusterer:
    """Incremental clusterer over an inverted index of discriminative tokens."""

    def __init__(self, threshold: float = VARIANT, shingle_size: int = 3,
                 duplicate_threshold: float = DUPLICATE):
        self.threshold = threshold
        self.duplicate_threshold = duplicate_threshold
        self.shingle_size = shingle_size
        self._tokens: dict[str, list[str]] = {}
        self._cluster: dict[str, str] = {}
        self._index: dict[str, set[str]] = defaultdict(set)
        self._df: dict[str, int] = defaultdict(int)
        self._n = 0
        self.last_score: float = 0.0
        self.last_match: str | None = None

    def _index_tokens(self, tokens: list[str], k: int = 15) -> list[str]:
        """The k rarest tokens in this document, used for blocking."""
        uniq = set(tokens)
        return sorted(uniq, key=lambda t: (self._df.get(t, 0), t))[:k]

    def best_match(self, tokens: list[str]) -> tuple[str | None, float]:
        candidates: set[str] = set()
        for tok in self._index_tokens(tokens):
            candidates |= self._index[tok]
        best_id, best = None, 0.0
        for cand in candidates:
            score = similarity(tokens, self._tokens[cand])
            if score > best:
                best_id, best = cand, score
        return best_id, best

    def add(self, rec_id: str, text: str, cluster_id: str | None = None) -> str:
        tokens = normalize(text)
        match_id, score = self.best_match(tokens)
        self.last_score = score
        self.last_match = match_id

        if match_id is not None and score >= self.threshold:
            cid = self._cluster[match_id]
        else:
            cid = cluster_id or f"c{self._n:05d}"

        self._tokens[rec_id] = tokens
        self._cluster[rec_id] = cid
        for tok in self._index_tokens(tokens):
            self._index[tok].add(rec_id)
        for tok in set(tokens):
            self._df[tok] += 1
        self._n += 1
        return cid

    def classify(self, text: str) -> tuple[str, float]:
        """Score a candidate WITHOUT adding it: 'duplicate' | 'variant' | 'new'."""
        tokens = normalize(text)
        _, score = self.best_match(tokens)
        if score >= self.duplicate_threshold:
            return "duplicate", score
        if score >= self.threshold:
            return "variant", score
        return "new", score

    def is_new_cluster(self, cid: str) -> bool:
        return sum(1 for c in self._cluster.values() if c == cid) == 1

    def cluster_size(self, cid: str) -> int:
        return sum(1 for c in self._cluster.values() if c == cid)


def build_from(records: Iterable[dict], threshold: float = VARIANT,
               shingle_size: int = 3) -> Clusterer:
    """Seed a clusterer from an existing corpus, preserving cluster ids."""
    c = Clusterer(threshold, shingle_size)
    for r in records:
        if r.get("text"):
            c.add(r["id"], r["text"], r.get("cluster_id"))
    return c
