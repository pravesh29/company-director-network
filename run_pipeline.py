#!/usr/bin/env python3
"""Clean the filings, resolve directors, build the network and write outputs.

    python3 run_pipeline.py --data data --out output --as-of 2026-11-30

Outputs (CSV):
  people.csv               one row per resolved person, with all director IDs
  company_links.csv        company pairs that share current directors
  investor_candidates.csv  people on 3+ active boards, ranked
  rejected_rows.csv        filings that could not be parsed, with the reason
"""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from datetime import date

from network.clean import normalise_name, parse_capital, parse_date
from network.graph import active_seats, company_links, groups, rank_people
from network.resolve import pairwise_scores, resolve


def read_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path: str, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def clean(raw: list[dict]) -> tuple[list[dict], dict[str, dict], list[dict]]:
    rows, companies, rejected = [], {}, []
    for r in raw:
        try:
            row = {
                "row_id": int(r["row_id"]),
                "company_id": r["company_id"].strip(),
                "director_id": r["director_id"].strip(),
                "director_name": " ".join(r["director_name"].split()),
                "dob": parse_date(r["date_of_birth"]),
                "appointed_on": parse_date(r["appointed_on"]),
                "ceased_on": parse_date(r["ceased_on"]),
            }
            capital = parse_capital(r["paid_up_capital"])
        except (ValueError, KeyError) as exc:
            rejected.append({"row_id": r.get("row_id"), "reason": str(exc)})
            continue
        rows.append(row)
        co = companies.setdefault(row["company_id"], {
            "name": " ".join(w.capitalize() for w in r["company_name"].split()),
            "capital_seen": defaultdict(int),
            "status": r["company_status"].strip(),
        })
        co["capital_seen"][capital] += 1
    for co in companies.values():
        # filings disagree slightly ("Rs 54.8 lakh" vs "54,77,000"): keep the most common
        co["capital"] = max(co["capital_seen"], key=lambda v: (co["capital_seen"][v], v))
    return rows, companies, rejected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="data")
    parser.add_argument("--out", default="output")
    parser.add_argument("--as-of", default="2026-11-30", type=date.fromisoformat)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)

    raw = read_csv(os.path.join(args.data, "filings.csv"))
    rows, companies, rejected = clean(raw)

    person_of = resolve(rows)
    for r in rows:
        r["person_id"] = person_of[r["row_id"]]

    people: dict[int, dict] = defaultdict(lambda: {"names": defaultdict(int), "director_ids": set()})
    for r in rows:
        p = people[r["person_id"]]
        p["names"][normalise_name(r["director_name"])] += 1
        if r["director_id"]:
            p["director_ids"].add(r["director_id"])
        p["dob"] = r["dob"]
    for p in people.values():
        # display the longest of the most common spellings
        p["name"] = max(p["names"], key=lambda n: (p["names"][n], len(n)))

    seats = active_seats(rows, companies, args.as_of)
    links = company_links(seats)
    comps = groups(seats)
    ranked = rank_people(seats, companies, people)

    write_csv(os.path.join(args.out, "people.csv"), [
        {"person_id": pid, "name": p["name"], "date_of_birth": p["dob"],
         "director_ids": ";".join(sorted(p["director_ids"])),
         "filings": sum(p["names"].values())}
        for pid, p in sorted(people.items())])
    write_csv(os.path.join(args.out, "company_links.csv"), [
        {"company_a": a, "company_b": b, "shared_directors": n}
        for (a, b), n in sorted(links.items(), key=lambda x: -x[1])])
    write_csv(os.path.join(args.out, "investor_candidates.csv"), ranked)
    write_csv(os.path.join(args.out, "rejected_rows.csv"), rejected)

    print(f"filings read          {len(raw):>8,}")
    print(f"rejected              {len(rejected):>8,}")
    print(f"companies             {len(companies):>8,}")
    print(f"director IDs filed    {len({r['director_id'] for r in rows if r['director_id']}):>8,}")
    print(f"filings with no ID    {sum(1 for r in rows if not r['director_id']):>8,}")
    print(f"people after merge    {len(people):>8,}")
    print(f"people with 2+ IDs    {sum(1 for p in people.values() if len(p['director_ids']) > 1):>8,}")
    print(f"active seats          {len(seats):>8,}")
    print(f"company links         {len(links):>8,}")
    print(f"largest group         {len(comps[0]) if comps else 0:>8,} companies")
    print(f"investor candidates   {len(ranked):>8,}")

    truth_path = os.path.join(args.data, "truth.csv")
    if os.path.exists(truth_path):
        truth = {int(t["row_id"]): int(t["true_person"]) for t in read_csv(truth_path)}
        # baseline: trust the director ID alone, every row without one is a new person
        din_only = {r["row_id"]: r["director_id"] or f"row-{r['row_id']}" for r in rows}
        print("\nidentity resolution vs truth")
        for label, pred in [("director ID only", din_only), ("ID + name/DOB matching", person_of)]:
            s = pairwise_scores(pred, truth)
            print(f"  {label:<24} precision {s['precision']:.4f}  recall {s['recall']:.4f}  "
                  f"F1 {s['f1']:.4f}  ({s['predicted_people']:,} people, real {s['true_people']:,})")

    if ranked:
        print("\ntop 5 investor candidates")
        for r in ranked[:5]:
            print(f"  {r['name']:<28} seats {r['active_seats']:>2}  "
                  f"capital Rs {r['total_paid_up_capital_inr']:>15,}  score {r['score']}")


if __name__ == "__main__":
    main()
