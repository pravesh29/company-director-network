#!/usr/bin/env python3
"""Generate a fictional company registry with realistic data-quality problems.

    python3 generate_registry.py --companies 5000 --out data/

Writes:
  data/filings.csv  one row per director appointment, as "filed" (messy)
  data/truth.csv    the real person behind each filing row, used only to
                    measure how well the pipeline resolves identities

All names are made up from random syllables, IDs use an invented format
(C-0000001 for companies, D-0000001 for directors) and amounts are random.
Nothing refers to a real company or person.

Problems deliberately introduced:
  * names in different cases, with titles (Mr, Dr), initials, extra spaces
    and occasional typos
  * dates in three formats
  * capital written as "1,00,000", "100000.00" or "Rs 1.2 lakh"
  * 12% of filings with no director ID
  * 3% of people registered twice under two different director IDs
"""

from __future__ import annotations

import argparse
import csv
import os
import random
from datetime import date, timedelta

SYLLABLES = ["ar", "ben", "cor", "dal", "en", "fir", "gal", "hor", "is", "jun", "kel",
             "lor", "mar", "nev", "or", "pel", "quin", "ros", "sel", "tor", "ul",
             "vin", "wen", "yar", "zel"]
SUFFIXES = ["Holdings", "Ventures", "Industries", "Technologies", "Traders",
            "Infra", "Capital", "Exports", "Foods", "Systems"]


def fake_word(rng: random.Random, parts: int) -> str:
    return "".join(rng.choice(SYLLABLES) for _ in range(parts)).capitalize()


def messy_name(first: str, middle: str, last: str, rng: random.Random) -> str:
    """Write a person's name the way different filings might."""
    style = rng.random()
    if style < 0.35:
        name = f"{first} {middle} {last}"
    elif style < 0.6:
        name = f"{first} {middle[0]}. {last}"
    elif style < 0.75:
        name = f"{first} {last}"
    elif style < 0.85:
        name = f"{last}, {first} {middle}"
    else:
        name = f"{first[0]}. {middle[0]}. {last}"
    if rng.random() < 0.15:
        name = rng.choice(["Mr ", "Mr. ", "Dr ", "Shri "]) + name
    if rng.random() < 0.3:
        name = name.upper()
    if rng.random() < 0.1:
        name = name.replace(" ", "  ", 1)
    if rng.random() < 0.04 and len(last) > 4:  # one-letter typo in the surname
        i = rng.randrange(1, len(last) - 1)
        name = name.replace(last, last[:i] + rng.choice("aeiou") + last[i + 1:], 1)
    return name


def messy_date(d: date, rng: random.Random) -> str:
    r = rng.random()
    if r < 0.5:
        return d.isoformat()
    if r < 0.8:
        return d.strftime("%d/%m/%Y")
    return d.strftime("%d-%b-%Y")


def messy_capital(amount: int, rng: random.Random) -> str:
    r = rng.random()
    if r < 0.4:
        return indian_grouping(amount)
    if r < 0.8:
        return f"{amount:.2f}"
    return f"Rs {amount / 100000:.1f} lakh"


def indian_grouping(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def generate(n_companies: int, seed: int):
    rng = random.Random(seed)
    n_people = int(n_companies * 1.6)
    people = []
    for pid in range(1, n_people + 1):
        people.append({
            "person": pid,
            "first": fake_word(rng, 2),
            "middle": fake_word(rng, 1),
            "last": fake_word(rng, 2),
            "dob": date(1950, 1, 1) + timedelta(days=rng.randint(0, 365 * 50)),
        })
    # director IDs: most people have one, 3% were registered twice
    next_din = 1
    for p in people:
        p["dins"] = [f"D-{next_din:07d}"]
        next_din += 1
        if rng.random() < 0.03:
            p["dins"].append(f"D-{next_din:07d}")
            next_din += 1

    # a few "connector" people sit on many boards; most sit on one or two
    weights = [min(rng.paretovariate(2.2), 12.0) for _ in people]

    filings, truth = [], []
    row_id = 0
    for cid in range(1, n_companies + 1):
        name = f"{fake_word(rng, 2)} {rng.choice(SUFFIXES)} Pvt Ltd"
        incorporated = date(1995, 1, 1) + timedelta(days=rng.randint(0, 365 * 30))
        capital = int(round(10 ** rng.uniform(5, 9.5), -3))
        status = rng.choices(["Active", "Strike Off", "Dormant"], weights=[0.8, 0.15, 0.05])[0]
        board = set()
        while len(board) < rng.randint(2, 5):
            board.add(rng.choices(range(len(people)), weights=weights)[0])
        for idx in board:
            p = people[idx]
            row_id += 1
            appointed = incorporated + timedelta(days=rng.randint(0, 2000))
            ceased = ""
            if rng.random() < 0.2:
                ceased = messy_date(appointed + timedelta(days=rng.randint(200, 4000)), rng)
            din = rng.choice(p["dins"]) if rng.random() >= 0.12 else ""
            filings.append({
                "row_id": row_id,
                "company_id": f"C-{cid:07d}",
                "company_name": name if rng.random() > 0.2 else name.upper(),
                "paid_up_capital": messy_capital(capital, rng),
                "company_status": status,
                "director_id": din,
                "director_name": messy_name(p["first"], p["middle"], p["last"], rng),
                "date_of_birth": messy_date(p["dob"], rng),
                "appointed_on": messy_date(appointed, rng),
                "ceased_on": ceased,
            })
            truth.append({"row_id": row_id, "true_person": p["person"]})
    return filings, truth


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a fictional, messy company registry.")
    parser.add_argument("--companies", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", default="data")
    args = parser.parse_args()
    filings, truth = generate(args.companies, args.seed)
    os.makedirs(args.out, exist_ok=True)
    for fname, rows in [("filings.csv", filings), ("truth.csv", truth)]:
        with open(os.path.join(args.out, fname), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    print(f"wrote {len(filings)} filings for {args.companies} companies to {args.out}/")


if __name__ == "__main__":
    main()
