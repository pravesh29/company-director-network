# Company-Director Network (sample)

A Python pipeline that takes a messy company registry, works out which director filings belong to the same real person, and builds the network of companies linked through shared directors. From that network it ranks people who sit on several active boards backed by significant capital, a common starting point for finding investors and decision-makers.

> **This is a learning and portfolio sample.** The registry is generated: names are random syllables, IDs use an invented format (C-0000001, D-0000001) and amounts are random. Nothing refers to a real company or person, and no code or data comes from any employer.

## The problem

Registry data looks clean until you join on it:

| Problem in the filings | Example |
|---|---|
| Same person, many spellings | "Arben Kel Lorvin", "A. K. LORVIN", "Lorvin, Arben", "Mr Arben K Lorvin" |
| Missing director ID | 12% of filings have no ID at all |
| One person, two IDs | 3% of people were registered twice |
| Typos | "Lorvin" vs "Lorvan" |
| Mixed formats | dates as 2001-12-14, 14/12/2001 or 14-Dec-2001; capital as 54,77,000, 5477000.00 or Rs 54.8 lakh |

Joining on director ID alone splits people apart and hides the connections that matter.

## How it works

1. **Clean.** Parse every date and amount format, strip titles and punctuation from names, and handle "Last, First" order.
2. **Resolve identities.**
   - Rows with the same director ID are the same person.
   - Rows are then grouped by date of birth (blocking), and within each group, names are compared token by token. Surnames and full first names must be at least 80% similar; an initial only has to match the first letter. Compatible clusters are merged with union-find.
   - Blocking means each row is compared only with the few rows that share its birth date, so the method scales to millions of filings.
3. **Build the network.** Keep appointments that are current on the report date at active companies, link companies that share a director, and find connected groups of companies.
4. **Rank people.** For everyone on 3 or more active boards: score = active seats x log10(total paid-up capital of those companies).

## Results on the generated registry (5,000 companies, 16,121 filings)

Identity resolution, measured against the known truth (pairwise precision and recall):

| Method | Precision | Recall | People found (real: 6,475) |
|---|---:|---:|---:|
| Director ID only | 1.0000 | 0.7774 | 8,082 |
| ID + name/DOB matching | 1.0000 | 0.9999 | 6,476 |

Matching recovers almost every link that ID-only joining misses, without merging any two different people. Real registries are harder than random syllable names (common surnames, shared birthdays), so on real data the similarity threshold and blocking keys need tuning against a hand-checked sample.

Network: 10,366 active board seats, 9,942 company-to-company links, 1,208 people on 3+ active boards.

## Run it

Needs Python 3.10+. Standard library only, nothing to install.

~~~bash
python3 generate_registry.py --companies 5000   # writes data/filings.csv and data/truth.csv
python3 run_pipeline.py                          # writes output/*.csv and prints a summary
python3 -m unittest discover -s tests            # 10 tests
~~~

Outputs:

| File | Contents |
|---|---|
| output/people.csv | one row per resolved person, with every director ID they filed under |
| output/company_links.csv | company pairs sharing current directors, with how many |
| output/investor_candidates.csv | people on 3+ active boards, ranked by score |
| output/rejected_rows.csv | filings that could not be parsed, with the reason |

## Layout

~~~
generate_registry.py     fictional registry with deliberate data-quality problems
network/clean.py         date, amount and name parsing
network/resolve.py       union-find, blocking, name matching, precision/recall
network/graph.py         active seats, company links, connected groups, ranking
run_pipeline.py          end-to-end run and summary
tests/                   unit and end-to-end tests (run in GitHub Actions)
~~~

## License

MIT
