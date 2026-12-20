"""
test_statement_parser.py — Davivienda statement text → StatementRow list.

The fixture is an excerpt of the real text pdfplumber produces for a Davivienda
credit card statement, with the personal data (name, email, address) replaced.
No PDF is needed: parse_statement_text() works on already-extracted text.
"""

from datetime import date

import pytest

from data.statements import (
    UnsupportedStatementError,
    parse_statement_text,
)
from data.statements.davivienda import original_amount_note, parse_cop

SAMPLE = """Banco Davivienda S.A.
Extracto noviembre
Periodo de facturación:
08/Oct/2026 - 08/Nov/2026
TITULAR DE PRUEBA
correo@ejemplo.com
 4471 **** **** 9139
Información de pago Fecha límite de pago
25/Nov/2026
Pago mínimo
$5,825,030
Detalle aplicación de pagos y abonos
Fecha Total pagado Compras Avances Intereses Intereses de mora Cuota de manejo Otros cargos Saldo a favor
18Oct2026 $2,100,000
ZONA DE PAGOS
$2,100,000 $0 $0 $0 $0 $0 $0
18Oct2026 $1,548,082
PAGO
$1,548,081 $0 $0 $0 $0 $0 $0
 Detalle de movimientos del mes
Mis gastos desde
08/Oct/2026 - 08/Nov/2026
$6,941,629
Fecha Descripción Valor
transacción
No.
cuotas
08Nov2026 INTERES CORRIEN $855 0 de 0 $0 $855 $0 0 0000001 0.00
07Nov2026 Disney Plus
36,900.00 PESO COLOMBIANO
$37,638 1 de 1 $0 $37,638 $0 16 0001172 28.32
06Nov2026 RAILWAY
5.00 US DOLLAR
$16,512 1 de 1 $0 $16,512 $0 7 0001207 28.32
06Nov2026 K TRONIX SALITRE PLAZA $749,800 1 de 1 $0 $749,800 $0 325 0009420 28.32
31Oct2026 SANTA COSTILLA $95,580 1 de 1 $0 $95,580 $0 42 0001229 28.32
31Oct2026 SANTA COSTILLA $95,580 1 de 1 $0 $95,580 $0 42 0001230 28.32
29Oct2026 PAYU*NINTENDO ESHOP CO $219,900 1 de 1 $0 $219,900 $0 97 0006092 28.32
27Oct2026 ANTHROPIC* CLAUDE SUB
20.00 US DOLLAR
$64,219 1 de 1 $0 $64,219 $0 28 0001227 28.32
17Oct2026 R57 CREPESYWAFFLES TORRE 140 $50,250 1 de 1 $0 $0 $0 22 0000023 28.47
13Oct2026 IHERB IHERB.COM
198,757.00 PESO COLOMBIANO
$202,732 36 de 36 $856 $0 $0 88 0001330 28.47
 Movimientos meses anteriores
08Oct2026 PLANTA $18,796 1 de 1 $0 $0 $0 8 0000071 28.47
Usted podrá conocer cómo se calcularon los intereses de sus compras pasadas.
"""

# pdfplumber usually keeps the description and the money columns on the SAME
# line, with the currency line right after it. Both layouts must work.
SAMPLE_INLINE_CURRENCY = """Banco Davivienda S.A.
Detalle de movimientos del mes
07Nov2026 Disney Plus $37,638 1 de 1 $0 $37,638 $0 16 0001172 28.32
36,900.00 PESO COLOMBIANO
07Nov2026 Zip Alitas $65,000 1 de 1 $0 $65,000 $0 28 0002227 28.32
"""


@pytest.fixture
def statement():
    return parse_statement_text(SAMPLE)


def test_reads_header_metadata(statement) -> None:
    assert statement.bank == "Davivienda"
    assert statement.card_last4 == "9139"
    assert statement.period_start == date(2026, 10, 8)
    assert statement.period_end == date(2026, 11, 8)


def test_inline_rows_are_parsed(statement) -> None:
    ktronix = next(r for r in statement.rows if r.description == "K TRONIX SALITRE PLAZA")
    assert ktronix.date == date(2026, 11, 6)
    assert ktronix.amount == 749_800
    assert ktronix.external_ref == "0009420"
    assert ktronix.is_credit is False


def test_payments_to_the_card_are_not_expenses(statement) -> None:
    amounts = {r.amount for r in statement.rows}
    assert 2_100_000 not in amounts
    assert 1_548_082 not in amounts


def test_identical_rows_on_same_day_are_both_kept(statement) -> None:
    costilla = [r for r in statement.rows if r.description == "SANTA COSTILLA"]
    assert len(costilla) == 2
    assert {r.external_ref for r in costilla} == {"0001229", "0001230"}


def test_uses_transaction_value_not_value_to_pay(statement) -> None:
    # "Valor a pagar" is $0 for purchases of the previous cut-off — still an expense
    crepes = next(r for r in statement.rows if r.description.startswith("R57"))
    assert crepes.amount == 50_250


def test_installments_are_ignored_full_amount_on_purchase_date(statement) -> None:
    iherb = next(r for r in statement.rows if r.description.startswith("IHERB"))
    assert iherb.amount == 202_732
    assert iherb.date == date(2026, 10, 13)


def test_previous_months_section_is_included(statement) -> None:
    assert any(r.description == "PLANTA" for r in statement.rows)


def test_interest_row_is_included(statement) -> None:
    interest = next(r for r in statement.rows if r.description == "INTERES CORRIEN")
    assert interest.amount == 855


def test_inline_layout_attaches_currency_note() -> None:
    rows = parse_statement_text(SAMPLE_INLINE_CURRENCY).rows
    assert len(rows) == 2
    assert rows[0].notes == "El comercio cobró $36.900 · +$738 (2%) de recargo internacional"
    assert rows[1].notes is None


def test_unknown_bank_raises() -> None:
    with pytest.raises(UnsupportedStatementError):
        parse_statement_text("Extracto Banco Inventado\n01Ene2026 ALGO $1,000 1 de 1")


@pytest.mark.parametrize("text,expected", [
    ("$1,548,082", 1_548_082),
    ("$855", 855),
    ("-$50,000", 50_000),
    ("$1.234.567", 1_234_567),
    ("$36,900.00", 36_900),
])
def test_parse_cop(text: str, expected: int) -> None:
    assert parse_cop(text) == expected


def test_split_layout_rows_are_joined_with_their_currency_note(statement) -> None:
    disney = next(r for r in statement.rows if r.description == "Disney Plus")
    assert disney.amount == 37_638
    assert disney.date == date(2026, 11, 7)
    assert disney.external_ref == "0001172"
    assert disney.notes == "El comercio cobró $36.900 · +$738 (2%) de recargo internacional"


def test_all_movements_of_the_sample_are_found(statement) -> None:
    # 11 movements; the 2 card payments are excluded
    assert len(statement.rows) == 11


def test_glued_installments_column_still_parses() -> None:
    # Some PDFs lose spaces when converted to text: "1de1" instead of "1 de 1"
    text = """Banco Davivienda S.A.
Detalle de movimientos del mes
07Nov2026 Zip Alitas $65,000 1de1 $0 $65,000 $0 28 0002227 28.32
04Nov2026 APPLE.COM/BILL $10,098 1de1 $0 $10,098 $0 4 0001202 28.32
9,900.00PESO COLOMBIANO
"""
    rows = parse_statement_text(text).rows
    assert [r.amount for r in rows] == [65_000, 10_098]
    assert rows[1].notes == "El comercio cobró $9.900 · +$198 (2%) de recargo internacional"


@pytest.mark.parametrize("line,charged,expected", [
    ("9,900.00 PESO COLOMBIANO", 10_098, "El comercio cobró $9.900 · +$198 (2%) de recargo internacional"),
    ("198,757.00 PESO COLOMBIANO", 202_732, "El comercio cobró $198.757 · +$3.975 (2%) de recargo internacional"),
    ("9,900.00 PESO COLOMBIANO", 9_900, "El comercio cobró $9.900"),
    ("5.00 US DOLLAR", 16_512, "Cobro original: US$5.00 · tasa efectiva $3.302 por dólar"),
    ("20.00 US DOLLAR", 64_219, "Cobro original: US$20.00 · tasa efectiva $3.211 por dólar"),
    ("10.00 EURO", 45_000, "Cobro original: €10.00 · tasa efectiva $4.500 por unidad"),
])
def test_original_amount_note(line: str, charged: int, expected: str) -> None:
    assert original_amount_note(line, charged) == expected
