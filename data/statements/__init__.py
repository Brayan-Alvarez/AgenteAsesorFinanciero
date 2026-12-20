"""
data/statements — Read bank statement PDFs into structured rows.

Entry point:
    from data.statements import parse_statement
    statement = parse_statement(pdf_bytes, password=None)

Design: deterministic parsing (pdfplumber + regex), NOT an LLM. Amounts are
money — a parser either reads them exactly or fails loudly, while an LLM could
silently change a digit. Each bank gets its own module with two functions:
`matches(text)` (is this my format?) and `parse(text)`. To support a new bank,
add a module and register it in _PARSERS.
"""

from __future__ import annotations

import io

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException

from data.statements import davivienda
from data.statements.models import (
    InvalidStatementError,
    ParsedStatement,
    StatementError,
    StatementPasswordError,
    StatementRow,
    UnsupportedStatementError,
)

__all__ = [
    "parse_statement",
    "parse_statement_text",
    "ParsedStatement",
    "StatementRow",
    "StatementError",
    "StatementPasswordError",
    "UnsupportedStatementError",
    "InvalidStatementError",
]

# Gap between letters (as a fraction of font size) that counts as a space — see extract_pdf_text
_X_TOLERANCE_RATIO = 0.15

# Order matters only if two formats could ever match the same text.
_PARSERS = [davivienda]


def parse_statement(pdf_bytes: bytes, password: str | None = None) -> ParsedStatement:
    """Extract the text of a PDF statement and parse it with the matching bank parser."""
    return parse_statement_text(extract_pdf_text(pdf_bytes, password))


def parse_statement_text(text: str) -> ParsedStatement:
    """Parse already-extracted statement text (split out so tests need no PDF)."""
    for parser in _PARSERS:
        if parser.matches(text):
            statement = parser.parse(text)
            if not statement.rows:
                raise InvalidStatementError(
                    "Reconocimos el extracto pero no encontramos movimientos."
                )
            return statement
    raise UnsupportedStatementError(
        "No reconocemos el formato de este extracto. Por ahora soportamos Davivienda."
    )


def extract_pdf_text(pdf_bytes: bytes, password: str | None = None) -> str:
    """All pages' text joined with newlines. The file is only read in memory.

    Why x_tolerance_ratio: pdfplumber decides where a space goes by the gap between
    letters. With its default (3pt) Davivienda's tightly-spaced font comes out glued
    together — "1de1", "DisneyPlus" — and no movement matches. A ratio of the font
    size (15%) keeps real spaces and scales with any font size.
    """
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes), password=password or "") as pdf:
            return "\n".join(
                page.extract_text(x_tolerance_ratio=_X_TOLERANCE_RATIO) or "" for page in pdf.pages
            )
    except PdfminerException as exc:
        # pdfplumber wraps pdfminer errors; unwrap to tell "password" from "corrupt"
        inner = exc.args[0] if exc.args else None
        if isinstance(inner, PDFPasswordIncorrect):
            raise StatementPasswordError(
                "Contraseña incorrecta." if password else "Este PDF tiene contraseña."
            ) from exc
        raise InvalidStatementError("No pudimos leer el PDF.") from exc
    except PDFPasswordIncorrect as exc:
        raise StatementPasswordError(
            "Contraseña incorrecta." if password else "Este PDF tiene contraseña."
        ) from exc
    except PDFSyntaxError as exc:
        raise InvalidStatementError("El archivo no parece ser un PDF válido.") from exc
