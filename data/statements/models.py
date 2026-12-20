"""
models.py — Plain data containers produced by the statement parsers.

Parsers only *read* the bank's PDF; they know nothing about Supabase, users or
categories. Keeping these as small dataclasses (instead of dicts) makes the
parser output self-documenting and easy to assert on in tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class StatementRow:
    """One movement exactly as it appears in the bank statement."""

    date: date
    description: str            # raw merchant text, e.g. "PAYU*NINTENDO ESHOP CO"
    amount: int                 # COP, always positive (see is_credit for direction)
    external_ref: str | None    # bank's own transaction number, e.g. "0001172"
    is_credit: bool = False     # True for refunds / credits to the card (negative amounts)
    notes: str | None = None    # extra info: original foreign amount, installments, etc.


@dataclass
class ParsedStatement:
    """Everything a parser could extract from one statement file."""

    bank: str                         # human-readable bank name, e.g. "Davivienda"
    card_last4: str | None
    period_start: date | None
    period_end: date | None
    rows: list[StatementRow] = field(default_factory=list)


class StatementError(Exception):
    """Base class for every "we couldn't read this statement" situation.

    Each subclass carries a stable `code` so the API can tell the frontend
    exactly what went wrong (and the UI can react, e.g. ask for a password).
    """

    code = "invalid_statement"


class StatementPasswordError(StatementError):
    """The PDF is encrypted and the password is missing or wrong."""

    code = "password_required"


class UnsupportedStatementError(StatementError):
    """The PDF was readable, but no parser recognizes its bank/format."""

    code = "unsupported_bank"


class InvalidStatementError(StatementError):
    """The file is not a readable PDF (corrupt, image-only, wrong type...)."""

    code = "invalid_pdf"
