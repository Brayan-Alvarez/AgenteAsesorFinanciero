"""
davivienda.py — Parser for Davivienda credit card statements (PDF → text).

How a movement looks once pdfplumber turns the PDF into text:

    07Nov2026 Disney Plus $37,638 1 de 1 $0 $37,638 $0 16 0001172 28.32
    36,900.00 PESO COLOMBIANO          ← optional 2nd line: original currency

When the description cell wraps, the same movement can come out in 3 lines:

    07Nov2026 Disney Plus              ← "head": date + description
    36,900.00 PESO COLOMBIANO          ← optional currency line(s)
    $37,638 1 de 1 $0 $37,638 ...      ← "tail": the money columns

Columns: date · description · transaction value · installments ("1 de 1") ·
interest · value to pay · pending balance · lifemiles · transaction number · rate.

Decisions worth knowing:
- We use the TRANSACTION VALUE (1st money column), never "valor a pagar":
  purchases from the previous cut-off show $0 to pay, but the expense happened.
- Installments are ignored on purpose: the household always pays the card in
  full, so every purchase is one full expense on its purchase date.
- The "Pagos y abonos" table (payments TO the card) never matches the row
  pattern because it has no installments column — so it's skipped naturally.
  Those are not expenses; importing them would double count spending.
"""

from __future__ import annotations

import re
from datetime import date

from data.statements.models import ParsedStatement, StatementRow

BANK_NAME = "Davivienda"

# Month abbreviations as printed by Davivienda ("08Oct2026", "05Nov2026").
# English variants are included in case the bank prints Jan/Apr/Aug/Dec.
_MONTHS = {
    "ENE": 1, "JAN": 1, "FEB": 2, "MAR": 3, "ABR": 4, "APR": 4, "MAY": 5,
    "JUN": 6, "JUL": 7, "AGO": 8, "AUG": 8, "SEP": 9, "SET": 9, "OCT": 10,
    "NOV": 11, "DIC": 12, "DEC": 12,
}

# One movement row. "\s*" around "de" tolerates PDFs whose text comes out with
# glued words ("1de1") — see extract_pdf_text() for the main fix. The tail after the installments column is captured as a
# whole and split later — only the transaction number (2nd to last token) is used.
_ROW_RE = re.compile(
    r"^(?P<date>\d{2}[A-Za-z]{3}\d{4})\s+"
    r"(?P<desc>\S.*?)\s+"
    r"(?P<amount>-?\$\s?-?[\d.,]+-?)\s+"
    r"(?P<inst>\d+\s*de\s*\d+)"
    r"(?P<rest>(?:\s+\S+)*)\s*$"
)

# Split layout: a head line (date + description, no money) and a tail line
# (money columns) that together form one movement.
_HEAD_RE = re.compile(r"^\d{2}[A-Za-z]{3}\d{4}\s+[^$\s].*$")
_TAIL_RE = re.compile(r"^-?\$\s?-?[\d.,]+-?\s+\d+\s*de\s*\d+(?:\s+\S+)*$")

# Second line with the original amount of a foreign/online purchase,
# e.g. "5.00 US DOLLAR" or "198,757.00 PESO COLOMBIANO".
_CURRENCY_LINE_RE = re.compile(r"^[\d.,]+\s*[A-Z][A-Z ]+$")

_PERIOD_RE = re.compile(
    r"(\d{2})/([A-Za-z]{3})/(\d{4})\s*-\s*(\d{2})/([A-Za-z]{3})/(\d{4})"
)
_CARD_RE = re.compile(r"\d{4}\s*\*{4}\s*\*{4}\s*(\d{4})")


def matches(text: str) -> bool:
    """True when the extracted text looks like a Davivienda card statement."""
    upper = text.upper()
    return "DAVIVIENDA" in upper and "DETALLE DE MOVIMIENTOS" in upper


def parse(text: str) -> ParsedStatement:
    """Turn the statement's plain text into a ParsedStatement."""
    statement = ParsedStatement(
        bank=BANK_NAME,
        card_last4=_find_card_last4(text),
        period_start=None,
        period_end=None,
    )
    period = _PERIOD_RE.search(text)
    if period:
        d1, m1, y1, d2, m2, y2 = period.groups()
        statement.period_start = _make_date(d1, m1, y1)
        statement.period_end = _make_date(d2, m2, y2)

    last_row: StatementRow | None = None   # currency lines after it belong to it
    head: str | None = None                # pending head line of a split movement
    head_notes: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        row = _parse_row(line)
        if row is not None:
            statement.rows.append(row)
            last_row, head = row, None
            continue

        if head is not None:
            if _CURRENCY_LINE_RE.match(line):
                head_notes.append(f"Valor original: {line}")
                continue
            if _TAIL_RE.match(line):
                row = _parse_row(f"{head} {line}")
                if row is not None:
                    row.notes = " · ".join(head_notes) or None
                    statement.rows.append(row)
                    last_row, head = row, None
                    continue
            head = None   # anything else: the head wasn't a movement after all

        # A currency line only makes sense right after a movement row
        if last_row is not None and _CURRENCY_LINE_RE.match(line):
            last_row.notes = _join_notes(last_row.notes, f"Valor original: {line}")
            last_row = None
            continue
        last_row = None   # headers, legal text... end the "continuation" window

        if _HEAD_RE.match(line):
            head, head_notes = line, []

    return statement


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_row(line: str) -> StatementRow | None:
    m = _ROW_RE.match(line)
    if not m:
        return None
    row_date = _parse_compact_date(m.group("date"))
    if row_date is None:
        return None

    amount_text = m.group("amount")
    amount = parse_cop(amount_text)
    is_credit = "-" in amount_text

    rest = m.group("rest").split()
    # rest = [interest, to_pay, pending, lifemiles, txn_number, rate]
    external_ref = rest[-2] if len(rest) >= 2 and rest[-2].isdigit() else None

    return StatementRow(
        date=row_date,
        description=re.sub(r"\s+", " ", m.group("desc")).strip(),
        amount=amount,
        external_ref=external_ref,
        is_credit=is_credit,
    )


def parse_cop(text: str) -> int:
    """'$1,548,082' → 1548082. Handles '.', ',' thousands and 2-digit decimals."""
    cleaned = re.sub(r"[^\d.,]", "", text)
    # Drop a trailing 2-digit decimal part ("1,234.56" / "1.234,56") — COP has no cents
    cleaned = re.sub(r"[.,]\d{2}$", "", cleaned)
    digits = re.sub(r"[.,]", "", cleaned)
    return int(digits) if digits else 0


def _parse_compact_date(text: str) -> date | None:
    """'07Nov2026' → date(2026, 11, 7)."""
    return _make_date(text[:2], text[2:5], text[5:])


def _make_date(day: str, month_abbr: str, year: str) -> date | None:
    month = _MONTHS.get(month_abbr.upper())
    if month is None:
        return None
    try:
        return date(int(year), month, int(day))
    except ValueError:
        return None


def _find_card_last4(text: str) -> str | None:
    m = _CARD_RE.search(text)
    return m.group(1) if m else None


def _join_notes(existing: str | None, extra: str) -> str:
    return f"{existing} · {extra}" if existing else extra
