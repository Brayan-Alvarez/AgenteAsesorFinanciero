"""
models.py — Pydantic request/response models for the FastAPI backend.

Every endpoint in api/routes/ uses these models so that:
  - FastAPI can validate incoming data automatically.
  - OpenAPI docs (at /docs) show the exact shape of each payload.
  - The frontend knows exactly what JSON to send and expect.

Monetary amounts are always COP integers — never floats.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Chat  (POST /api/chat)
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    """A single message in the conversation history."""
    role: str     # "user" | "agent"
    content: str


class ChatRequest(BaseModel):
    """Body sent by the client to start a conversation turn."""

    message: str = Field(
        ...,
        min_length=1,
        description="The user's question or request in natural language.",
        examples=["¿Cómo vamos con el presupuesto este mes?"],
    )
    history: list[ChatMessage] = Field(
        default_factory=list,
        description="Previous turns of the conversation (up to 20). "
                    "Older messages are trimmed automatically.",
    )
    view_user_id: Optional[str] = Field(
        None,
        description="Answer only about this person's data. None = everyone the "
                    "user can see (the 'Grupo' view).",
    )


class ChatResponse(BaseModel):
    """Body returned by the agent after processing the user's message."""

    reply: str = Field(
        ...,
        description="The agent's full text response.",
    )


# ---------------------------------------------------------------------------
# Budget  (GET /api/budget)
# ---------------------------------------------------------------------------

class BudgetCategory(BaseModel):
    """Planned vs actual spending for a single budget category."""

    name: str = Field(..., description="Category name (e.g. 'Restaurantes').")
    planned: int = Field(..., description="Annual budgeted amount in COP.")
    actual: int = Field(..., description="Amount spent so far in COP.")
    remaining: int = Field(
        ...,
        description="Unspent budget in COP. Negative means over budget.",
    )
    pct_used: float = Field(
        ...,
        description="Percentage of the budget consumed, rounded to 1 decimal.",
    )


class BudgetResponse(BaseModel):
    """All budget categories for the current year."""

    categories: list[BudgetCategory]


# ---------------------------------------------------------------------------
# Expenses  (GET /api/expenses?month=Marzo&person=Sofi)
# ---------------------------------------------------------------------------

class ExpenseItem(BaseModel):
    """Aggregated spending for a single category in a given month."""

    category: str = Field(..., description="Budget category name.")
    total: int = Field(..., description="Total spent in this category in COP.")


class ExpensesResponse(BaseModel):
    """Aggregated expenses for a month, optionally scoped to one person."""

    month: str = Field(..., description="Spanish month name (e.g. 'Marzo').")
    person: Optional[str] = Field(
        None,
        description="Person name if filtered, null when showing combined expenses.",
    )
    items: list[ExpenseItem] = Field(
        ...,
        description="Categories sorted by total descending.",
    )


# ---------------------------------------------------------------------------
# Monthly trend  (GET /api/trend)
# ---------------------------------------------------------------------------

class MonthTotal(BaseModel):
    """Total spending for a single month."""

    month: str = Field(..., description="Spanish month name (e.g. 'Enero').")
    total: int = Field(..., description="Total spent across all categories in COP.")


class TrendResponse(BaseModel):
    """Month-by-month spending for the current year in calendar order."""

    trend: list[MonthTotal]


# ---------------------------------------------------------------------------
# Individual transactions  (GET /api/transactions)
# ---------------------------------------------------------------------------

class TransactionItem(BaseModel):
    """A single expense or income row from the Google Sheets expense tabs."""

    id: int = Field(..., description="Stable row index (1-based) used as a unique key.")
    fecha: str = Field(..., description="Transaction date in ISO format YYYY-MM-DD.")
    categoria: str = Field(..., description="Category label exactly as written in the sheet.")
    descripcion: str = Field(..., description="Free-text description of the transaction.")
    monto: int = Field(..., description="Amount in COP (always a positive integer).")
    persona: str = Field(..., description="Person name as it appears in the tab header.")
    mes: str = Field(..., description="Spanish month name derived from the tab name.")
    tipo: str = Field(
        ...,
        description="'ingreso' for income rows, 'gasto' for all other expenses.",
    )


class TransactionsResponse(BaseModel):
    """All individual transactions from the expenses sheet."""

    transactions: list[TransactionItem]


# ---------------------------------------------------------------------------
# Personas  (GET /api/personas)
# ---------------------------------------------------------------------------

class PersonaItem(BaseModel):
    """A single user / person tracked in the household."""

    id: str = Field(..., description="URL-safe identifier: lowercase name.")
    nombre: str = Field(..., description="Display name as it appears in the sheet tabs.")


class PersonasResponse(BaseModel):
    """All persons configured via the PERSON_NAMES environment variable."""

    personas: list[PersonaItem]


# ---------------------------------------------------------------------------
# Supabase — Categories
# ---------------------------------------------------------------------------

class SubcategoryOut(BaseModel):
    id: str
    category_id: str
    name: str
    icon: str = "📦"
    sort_order: int
    is_active: bool = True

class CategoryOut(BaseModel):
    id: str
    name: str
    icon: str
    color: str
    type: str
    sort_order: int
    is_active: bool = True
    subcategories: list[SubcategoryOut] = []

class CategoryCreate(BaseModel):
    name: str
    icon: str = "📦"
    color: str = "#94a3b8"
    type: str = "variable"
    sort_order: int = 0

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    type: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None

class SubcategoryCreate(BaseModel):
    name: str
    icon: str = "📦"
    sort_order: int = 0

class SubcategoryUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


# ---------------------------------------------------------------------------
# Supabase — Budget
# ---------------------------------------------------------------------------

class BudgetOut(BaseModel):
    id: str
    category_id: str
    user_id: str
    year: int
    month: int
    amount: int
    categories: Optional[dict] = None   # joined category info

class BudgetUpsert(BaseModel):
    category_id: str
    user_id: str
    year: int
    month: int
    amount: int
    reason: Optional[str] = None

class BudgetHistoryOut(BaseModel):
    id: str
    category_id: Optional[str]
    user_id: Optional[str]
    year: int
    month: int
    old_amount: Optional[int]
    new_amount: int
    reason: Optional[str]
    changed_at: str


# ---------------------------------------------------------------------------
# Supabase — Transactions (Supabase-backed)
# ---------------------------------------------------------------------------

class TransactionCreate(BaseModel):
    user_id: str
    date: str
    category_id: str
    description: str
    amount: int
    type: str                           # 'income' | 'expense'
    subcategory_id: Optional[str] = None
    notes: Optional[str] = None
    debt_id: Optional[str] = None       # set when this transaction is a debt payment

class TransactionUpdate(BaseModel):
    user_id: Optional[str] = None
    date: Optional[str] = None
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None
    description: Optional[str] = None
    amount: Optional[int] = None
    type: Optional[str] = None
    notes: Optional[str] = None
    debt_id: Optional[str] = None
    is_pending: Optional[bool] = None   # used to mark a recurring expense as paid

class CategoryMigrationRequest(BaseModel):
    """Bulk-reassign all transactions from one category to another."""
    from_category_id: str
    to_category_id: str
    to_subcategory_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Supabase — Debts
# ---------------------------------------------------------------------------

class DebtOut(BaseModel):
    id: str
    name: str
    description: Optional[str]
    total_amount: int
    pending_amount: int          # computed: total - historical_capital - sum(capital of payments)
    total_capital_paid: int = 0  # historical + tracked capital payments
    total_interest_paid: int = 0 # historical + tracked interest payments
    total_paid: int = 0          # total money out of pocket (capital + interest)
    total_disbursed: int = 0     # sum of "retanqueos" added after the debt was created
    current_total: int = 0       # total_amount + total_disbursed
    user_id: Optional[str]
    color: str
    status: str
    due_date: Optional[str]
    # Auto-pay configuration
    installment_amount: Optional[int] = None
    installment_amount_2: Optional[int] = None  # amount for the second payment day
    annual_rate: Optional[float] = None   # annual effective rate (EA %)
    payment_day: Optional[int] = None
    payment_day_2: Optional[int] = None   # second payment day (bi-weekly / quincenal)
    auto_pay: bool = False
    # Historical data (payments made before tracking started)
    historical_capital_paid: int = 0
    historical_interest_paid: int = 0
    # Category link: subcategory under "Finanzas y deudas" for transactions
    subcategory_id: Optional[str] = None
    created_at: str
    debt_payments: list[dict] = []
    debt_disbursements: list[dict] = []
    users: Optional[dict] = None

class DebtCreate(BaseModel):
    name: str
    total_amount: int
    user_id: Optional[str] = None
    description: Optional[str] = None
    color: str = "#dc2626"
    due_date: Optional[str] = None
    # Auto-pay
    installment_amount: Optional[int] = None
    installment_amount_2: Optional[int] = None
    annual_rate: Optional[float] = None
    payment_day: Optional[int] = None
    payment_day_2: Optional[int] = None
    auto_pay: bool = False
    # Historical payments before tracking
    historical_capital_paid: int = 0
    historical_interest_paid: int = 0

class DebtUpdate(BaseModel):
    name: Optional[str] = None
    total_amount: Optional[int] = None
    user_id: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None
    due_date: Optional[str] = None
    status: Optional[str] = None
    installment_amount: Optional[int] = None
    installment_amount_2: Optional[int] = None
    annual_rate: Optional[float] = None
    payment_day: Optional[int] = None
    payment_day_2: Optional[int] = None
    auto_pay: Optional[bool] = None
    historical_capital_paid: Optional[int] = None
    historical_interest_paid: Optional[int] = None

class DebtPaymentCreate(BaseModel):
    amount: int
    date: str
    paid_by: Optional[str] = None
    description: Optional[str] = None
    notes: Optional[str] = None
    # Optional capital/interest split for manual extra payments
    capital_amount: Optional[int] = None
    interest_amount: Optional[int] = None


class DebtDisbursementCreate(BaseModel):
    """A "retanqueo": extra money borrowed on top of an existing debt."""
    amount: int = Field(..., gt=0)
    date: str
    received_by: Optional[str] = None
    description: Optional[str] = None
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Supabase — Subscriptions
# ---------------------------------------------------------------------------

class SubscriptionCreate(BaseModel):
    name: str
    amount: int
    billing_day: int = 1
    icon: str = "🔄"
    color: str = "#6366f1"
    # If category_id is None the backend auto-assigns the "Suscripciones" category.
    # Pass a real category_id to charge a specific category (e.g. "Carro propio").
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None
    user_id: Optional[str] = None
    start_date: Optional[str] = None
    notes: Optional[str] = None

class SubscriptionUpdate(BaseModel):
    name: Optional[str] = None
    amount: Optional[int] = None
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None
    user_id: Optional[str] = None
    billing_day: Optional[int] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    notes: Optional[str] = None
    # How the charge appears in bank statements (e.g. "ANTHROPIC CLAUDE SUB").
    # Set by the statement importer; editable to fix a wrong link.
    statement_match: Optional[str] = None


# ---------------------------------------------------------------------------
# Supabase — Recurring expenses ("gastos fijos" with no fixed date, e.g. the
# monthly payment to the household employee — always paid, never the same day)
# ---------------------------------------------------------------------------

class RecurringExpenseCreate(BaseModel):
    name: str
    amount: int
    icon: str = "📌"
    color: str = "#f59e0b"
    # If category_id is None the backend auto-assigns "Gastos varios".
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None
    user_id: Optional[str] = None
    start_date: Optional[str] = None
    notes: Optional[str] = None

class RecurringExpenseUpdate(BaseModel):
    name: Optional[str] = None
    amount: Optional[int] = None
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None
    user_id: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Income + Income History
# ---------------------------------------------------------------------------

class IncomeOut(BaseModel):
    id: str
    user_id: str
    year: int
    month: int
    amount: int
    notes: Optional[str] = None
    users: Optional[dict] = None          # joined user info

class IncomeUpsert(BaseModel):
    user_id: str
    year: int
    month: int
    amount: int
    notes: Optional[str] = None

class IncomeHistoryOut(BaseModel):
    id: str
    income_id: Optional[str]
    user_id: Optional[str]
    year: int
    month: int
    old_amount: Optional[int]
    new_amount: int
    notes: Optional[str]
    changed_at: str


# ---------------------------------------------------------------------------
# Primas (bonuses — June / December / any month, auto-generate income tx)
# ---------------------------------------------------------------------------

class PrimaOut(BaseModel):
    id: str
    user_id: str
    month: int
    payment_day: int = 15              # day of month when the income transaction is generated
    amount: int
    salary_pct: Optional[int] = None   # if set, amount is recomputed from income × pct at process time
    description: str
    is_active: bool
    created_at: str
    users: Optional[dict] = None

class PrimaCreate(BaseModel):
    user_id: str
    month: int = Field(..., ge=1, le=12)
    payment_day: int = Field(15, ge=1, le=31)
    amount: int = Field(..., ge=0)
    salary_pct: Optional[int] = Field(None, ge=1, le=200)
    description: str = "Prima"

class PrimaUpdate(BaseModel):
    month: Optional[int] = Field(None, ge=1, le=12)
    payment_day: Optional[int] = Field(None, ge=1, le=31)
    amount: Optional[int] = Field(None, ge=0)
    salary_pct: Optional[int] = Field(None, ge=1, le=200)
    description: Optional[str] = None


# ---------------------------------------------------------------------------
# Statement imports  (POST /api/imports/parse → review → POST /api/imports)
# ---------------------------------------------------------------------------

class ImportCommitRow(BaseModel):
    """One statement row with the user's decision from the review screen."""
    date: str
    description: str                    # raw text from the statement
    merchant_key: Optional[str] = None  # normalized merchant (used for learned rules)
    amount: int = Field(..., gt=0)
    external_ref: Optional[str] = None  # bank transaction number (prevents re-imports)
    notes: Optional[str] = None
    is_credit: bool = False
    # import → new transaction · skip → ignore · merge → update the subscription's
    # existing auto-transaction with the real amount/date from the statement
    action: Literal["import", "skip", "merge"]
    display_name: Optional[str] = None
    category_id: Optional[str] = None   # None → "Gastos varios"
    subcategory_id: Optional[str] = None
    suggestion_source: Optional[str] = None
    subscription_id: Optional[str] = None
    merge_transaction_id: Optional[str] = None
    link_subscription: bool = False     # save merchant_key as the subscription's statement_match

class ImportCommit(BaseModel):
    user_id: str
    bank: str
    card_last4: Optional[str] = None
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    file_name: Optional[str] = None
    date_from: str
    date_to: str
    rows_in_file: int = Field(..., ge=0)
    rows: list[ImportCommitRow]

class ReviewItem(BaseModel):
    """Confirm an imported transaction; omitted fields keep their current value."""
    id: str
    description: Optional[str] = None
    category_id: Optional[str] = None
    subcategory_id: Optional[str] = None

class ReviewRequest(BaseModel):
    items: list[ReviewItem] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Auth + groups (households)
# ---------------------------------------------------------------------------

# Usernames: lowercase letters, numbers, dot, dash, underscore — easy to type on a phone
USERNAME_PATTERN = r"^[a-z0-9._-]{3,30}$"


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=60)
    password: Optional[str] = Field(None, max_length=200)   # empty for accounts without password


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    username: str = Field(..., min_length=3, max_length=30)
    password: Optional[str] = Field(None, max_length=200)
    # Either join an existing group with its invite code, or create a new one
    invite_code: Optional[str] = Field(None, max_length=20)
    household_name: Optional[str] = Field(None, max_length=60)


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=40)
    color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class PasswordChange(BaseModel):
    current_password: Optional[str] = Field(None, max_length=200)
    new_password: Optional[str] = Field(None, max_length=200)   # None / "" → remove password


class TutorialSeen(BaseModel):
    key: str = Field(..., min_length=1, max_length=40)


class HouseholdUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)


class ShareUpdate(BaseModel):
    viewer_id: str
    allowed: bool


class RoleUpdate(BaseModel):
    role: Literal["admin", "member"]


# ---------------------------------------------------------------------------
# Savings products (CDT, fondos, bolsillos)
# ---------------------------------------------------------------------------

SavingsType = Literal["cdt", "fund", "pocket"]


class SavingsProductCreate(BaseModel):
    type: SavingsType
    name: str = Field(..., min_length=1, max_length=60)
    opening_balance: int = Field(0, ge=0)          # monto actual al registrarlo
    user_id: Optional[str] = None                   # None = de todo el grupo
    institution: Optional[str] = Field(None, max_length=60)
    annual_rate: Optional[float] = Field(None, ge=0, le=100)   # EA %
    start_date: Optional[str] = None
    maturity_date: Optional[str] = None             # solo CDT
    color: str = "#10b981"
    notes: Optional[str] = None


class SavingsProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    institution: Optional[str] = Field(None, max_length=60)
    annual_rate: Optional[float] = Field(None, ge=0, le=100)
    start_date: Optional[str] = None
    maturity_date: Optional[str] = None
    color: Optional[str] = None
    status: Optional[Literal["active", "closed"]] = None
    notes: Optional[str] = None


class SavingsMovementCreate(BaseModel):
    type: Literal["deposit", "withdrawal"]
    amount: int = Field(..., gt=0)
    date: str
    user_id: Optional[str] = None
    notes: Optional[str] = None
    # True: also record it in the month's transactions (money left / came back to your account)
    record_transaction: bool = True


class SavingsBalanceUpdate(BaseModel):
    """'Actualizar saldo': the real value the bank shows today."""
    balance: int = Field(..., ge=0)
    date: str
    notes: Optional[str] = None
