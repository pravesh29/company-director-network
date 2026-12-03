"""Build the company-director network and rank well-connected people."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from itertools import combinations


def active_seats(appointments: list[dict], companies: dict[str, dict], as_of: date) -> list[dict]:
    """Appointments that are current on the report date at active companies."""
    return [a for a in appointments
            if (a["ceased_on"] is None or a["ceased_on"] > as_of)
            and a["appointed_on"] <= as_of
            and companies[a["company_id"]]["status"] == "Active"]


def company_links(seats: list[dict]) -> dict[tuple[str, str], int]:
    """Pairs of companies that share at least one current director, with the count."""
    boards: dict[int, set] = defaultdict(set)
    for s in seats:
        boards[s["person_id"]].add(s["company_id"])
    links: dict[tuple[str, str], int] = defaultdict(int)
    for companies in boards.values():
        for a, b in combinations(sorted(companies), 2):
            links[(a, b)] += 1
    return dict(links)


def groups(seats: list[dict]) -> list[set[str]]:
    """Connected groups of companies (linked through any chain of shared directors)."""
    adj: dict[str, set] = defaultdict(set)
    by_person: dict[int, list] = defaultdict(list)
    for s in seats:
        by_person[s["person_id"]].append(s["company_id"])
        adj[s["company_id"]]  # make sure isolated companies appear
    for companies in by_person.values():
        for a in companies:
            adj[a].update(c for c in companies if c != a)
    seen: set = set()
    out = []
    for start in adj:
        if start in seen:
            continue
        stack, component = [start], set()
        while stack:
            node = stack.pop()
            if node in component:
                continue
            component.add(node)
            stack.extend(adj[node] - component)
        seen |= component
        out.append(component)
    return sorted(out, key=len, reverse=True)


def rank_people(seats: list[dict], companies: dict[str, dict], people: dict[int, dict],
                min_seats: int = 3) -> list[dict]:
    """People on several active boards, ranked by seats and the capital behind them.

    score = active seats x log10(total paid-up capital of those companies)
    """
    by_person: dict[int, set] = defaultdict(set)
    for s in seats:
        by_person[s["person_id"]].add(s["company_id"])
    ranked = []
    for pid, cos in by_person.items():
        if len(cos) < min_seats:
            continue
        capital = sum(companies[c]["capital"] for c in cos)
        ranked.append({
            "person_id": pid,
            "name": people[pid]["name"],
            "director_ids": ";".join(sorted(people[pid]["director_ids"])),
            "active_seats": len(cos),
            "total_paid_up_capital_inr": capital,
            "score": round(len(cos) * math.log10(capital), 2),
        })
    return sorted(ranked, key=lambda r: r["score"], reverse=True)
