"""Cleaning helpers: names, dates and amounts as they appear in filings."""

from __future__ import annotations

import re
from datetime import date, datetime

TITLES = {"mr", "mrs", "ms", "dr", "shri", "smt", "prof"}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y")


def parse_date(text: str) -> date | None:
    """Parse the date formats seen in filings; return None for blanks."""
    text = (text or "").strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {text!r}")


def parse_capital(text: str) -> int:
    """Turn '1,00,000', '100000.00' or 'Rs 1.2 lakh' into rupees."""
    t = (text or "").lower().replace("rs", "").replace(",", "").strip()
    multiplier = 1
    if t.endswith("lakh"):
        t, multiplier = t[:-4].strip(), 100_000
    elif t.endswith("crore"):
        t, multiplier = t[:-5].strip(), 10_000_000
    return int(round(float(t) * multiplier))


def name_parts(raw: str) -> tuple[str, list[str], str]:
    """Split a filed name into (first, middles, last), lower case, no titles.

    Handles "Last, First Middle", initials with or without dots, extra
    spaces and upper case.
    """
    text = (raw or "").strip().lower()
    if "," in text:
        last, rest = text.split(",", 1)
        text = f"{rest} {last}"
    tokens = [t for t in re.split(r"[\s.]+", text) if t]
    tokens = [t for t in tokens if t not in TITLES]
    if not tokens:
        return "", [], ""
    if len(tokens) == 1:
        return "", [], tokens[0]
    return tokens[0], tokens[1:-1], tokens[-1]


def normalise_name(raw: str) -> str:
    """A tidy display form: 'Arben K Lorvin'."""
    first, middles, last = name_parts(raw)
    parts = [first] + middles + [last]
    return " ".join(p.capitalize() if len(p) > 1 else p.upper() for p in parts if p)
