"""Entity resolution: decide which filing rows belong to the same person.

Two rules, applied in order:

1. Rows that share a director ID are the same person.
2. Within a block of rows with the same date of birth, clusters whose names
   are compatible are merged. This links rows with a missing director ID,
   and people who were registered twice under two IDs.

Blocking on date of birth keeps the number of name comparisons small, so
this scales to millions of rows without comparing everyone with everyone.
"""

from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher

from .clean import name_parts


class UnionFind:
    def __init__(self) -> None:
        self.parent: dict = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:  # path compression
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a, b) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def similar(a: str, b: str, threshold: float = 0.8) -> bool:
    return a == b or SequenceMatcher(None, a, b).ratio() >= threshold


def token_compatible(a: str, b: str) -> bool:
    """Full tokens must be similar; an initial only needs to match the first letter."""
    if not a or not b:
        return True
    if len(a) == 1 or len(b) == 1:
        return a[0] == b[0]
    return similar(a, b)


def names_compatible(raw_a: str, raw_b: str) -> bool:
    first_a, mid_a, last_a = name_parts(raw_a)
    first_b, mid_b, last_b = name_parts(raw_b)
    if not similar(last_a, last_b):
        return False
    if not token_compatible(first_a, first_b):
        return False
    if mid_a and mid_b and not token_compatible(mid_a[0], mid_b[0]):
        return False
    return True


def resolve(rows: list[dict]) -> dict[int, int]:
    """Return {row_id: person_id}. Each row needs row_id, director_id,
    director_name and dob (a date or None)."""
    uf = UnionFind()
    by_din: dict[str, int] = {}
    for r in rows:
        uf.find(r["row_id"])
        din = r["director_id"]
        if din:
            if din in by_din:
                uf.union(r["row_id"], by_din[din])
            else:
                by_din[din] = r["row_id"]

    blocks: dict = defaultdict(list)
    for r in rows:
        if r["dob"] is not None:
            blocks[r["dob"]].append(r)

    for block in blocks.values():
        # compare distinct (cluster, name) pairs only once
        seen: dict[tuple, dict] = {}
        for r in block:
            seen.setdefault((uf.find(r["row_id"]), r["director_name"].lower()), r)
        reps = list(seen.values())
        for i, a in enumerate(reps):
            for b in reps[i + 1:]:
                if uf.find(a["row_id"]) == uf.find(b["row_id"]):
                    continue
                if a["director_id"] and b["director_id"] and a["director_id"] == b["director_id"]:
                    continue
                if names_compatible(a["director_name"], b["director_name"]):
                    uf.union(a["row_id"], b["row_id"])

    roots: dict = {}
    result = {}
    for r in rows:
        root = uf.find(r["row_id"])
        result[r["row_id"]] = roots.setdefault(root, len(roots) + 1)
    return result


def pairwise_scores(predicted: dict[int, int], truth: dict[int, int]) -> dict[str, float]:
    """Pairwise precision and recall of a clustering against the truth."""
    def pairs(counts) -> int:
        return sum(n * (n - 1) // 2 for n in counts)

    pred_sizes: dict = defaultdict(int)
    true_sizes: dict = defaultdict(int)
    both: dict = defaultdict(int)
    for row, p in predicted.items():
        t = truth[row]
        pred_sizes[p] += 1
        true_sizes[t] += 1
        both[(p, t)] += 1
    tp = pairs(both.values())
    pp = pairs(pred_sizes.values())
    tt = pairs(true_sizes.values())
    precision = tp / pp if pp else 1.0
    recall = tp / tt if tt else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1,
            "predicted_people": len(pred_sizes), "true_people": len(true_sizes)}
