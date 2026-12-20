# AgenteAsesorFinanciero — Project Context for Claude Code

## Project Overview
A personal AI financial advisor agent for a couple. Reads budget and expense data
from Supabase and answers natural language questions like:
- "How are we doing with groceries this month?"
- "Could I buy a $2.8M COP monitor? How would it impact our finances?"
- "What are our biggest spending categories this year?"

This is a **learning project** — prioritize readable, well-commented code over
premature optimization. Explain non-obvious decisions in comments.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Agent engine | LangGraph (StateGraph) |
| LLM (local dev) | Ollama — `llama3.2` or `mistral` |
| LLM (cloud/prod) | Google Gemini Flash via `langchain-google-genai` |
| LLM abstraction | `agent/llm_factory.py` — switch via `LLM_PROVIDER` env var |
| Database | Supabase (PostgreSQL) |
| Data processing | `pandas` DataFrames |
| Backend API | FastAPI + uvicorn |
| Frontend | React (Vite) + Recharts |
| HTTP client | axios (frontend → FastAPI) |
| Python version | 3.12+ |
| Package manager | pip + `requirements.txt` (Python) · npm (React) |

---

## Repository Structure

```
AgenteAsesorFinanciero/
├── data/
│   ├── sheets_loader.py        # Legacy — used only for one-time migration ✓
│   ├── data_processor.py       # Builds summaries by category, month, person ✓
│   ├── cache.py                # TTL cache ✓
│   └── migrate_to_supabase.py  # One-time migration script (Phase 7)
├── agent/
│   ├── graph.py                # LangGraph StateGraph ✓
│   ├── tools.py                # Agent tools ✓
│   ├── llm_factory.py          # Ollama ↔ Gemini switch ✓
│   └── prompts.py              # System prompts ✓
├── api/
│   ├── main.py                 # FastAPI entry point ✓
│   ├── models.py               # Pydantic models ✓
│   └── routes/
│       ├── chat.py             # POST /api/chat ✓
│       ├── dashboard.py        # GET /api/budget, /api/expenses, /api/trend ✓
│       └── transactions.py     # CRUD /api/transactions (Phase 6)
├── db/
│   ├── client.py               # Supabase Python client (Phase 7)
│   ├── queries.py              # All DB queries centralized (Phase 7)
│   └── schema.sql              # Table definitions (Phase 7)
├── frontend/
│   ├── src/
│   │   ├── pages/              # Dashboard, Chat, Transactions, Budget ✓
│   │   ├── components/         # Avatar, UserToggle, MonthNav, CatChip, Modal, TxnForm, DonutChart, TrendBarChart ✓
│   │   ├── context/            # AppContext global state ✓
│   │   ├── data/
│   │   │   ├── categories.js   # 15 categories + subcategories (update in Phase 6)
│   │   │   └── seed.js         # Budget seed — replaced in Phase 7
│   │   └── api/
│   │       └── client.js       # All axios calls to FastAPI ✓
│   ├── package.json
│   └── .env.example
├── tests/
│   ├── test_loader.py          # ✓
│   └── test_tools.py
├── credentials/                # gitignored — never commit
├── .env.example
├── .gitignore
├── requirements.txt
├── CLAUDE.md
└── README.md
```

---

## Category System

15 top-level categories, each with subcategories.
**Single source of truth: `frontend/src/data/categories.js` — DB schema mirrors it exactly.**

| # | Category | Type | Key subcategories |
|---|---|---|---|
| 1 | Vivienda | fixed | Arriendo, Servicios públicos, Administración, Internet y TV, Mantenimiento y reparaciones, Artículos del hogar |
| 2 | Alimentación | variable | Mercado / supermercado, Tienda y mini-mercado, Frutas y verduras, Carnicería / pescadería, Panadería |
| 3 | Restaurantes y salidas | variable | Restaurantes, Domicilios (Rappi / iFood), Cafés y snacks, Bares y vida nocturna |
| 4 | Transporte | variable | SITP / Transmilenio, Uber / taxi / InDriver, Parqueadero |
| 5 | Carro propio | fixed | Gasolina, Seguro del vehículo, Revisión técnico-mecánica, Mantenimiento y reparaciones, Multas y trámites |
| 6 | Salud | variable | Medicina prepagada / EPS, Medicamentos, Consultas médicas, Dentista, Óptica, Gimnasio y deporte |
| 7 | Educación | fixed | Matrículas y pensiones, Cursos y certificaciones, Libros y materiales, Suscripciones de aprendizaje |
| 8 | Entretenimiento | variable | Streaming (Netflix / Spotify / etc.), Videojuegos, Cine y eventos, Viajes y hospedaje, Hobbies |
| 9 | Ropa y cuidado personal | variable | Ropa y calzado, Peluquería y estética, Productos de higiene, Accesorios |
| 10 | Tecnología | variable | Dispositivos y accesorios, Software y apps, Suscripciones tech |
| 11 | Mascotas | variable | Comida, Veterinario, Accesorios y juguetes, Peluquería |
| 12 | Finanzas y deudas | fixed | Tarjeta de crédito, Créditos y cuotas, Seguros, Impuestos |
| 13 | Ahorro e inversión | fixed | Ahorro de emergencia, Inversiones (CDT / fondos / acciones), Fondo de viaje, Fondo de proyectos |
| 14 | Regalos y donaciones | variable | Regalos familiares, Regalos de pareja, Donaciones |
| 15 | Gastos varios | variable | Cualquier gasto que no clasifica en otra categoría |

**Rules:**
- Every transaction MUST have a category. Subcategory is optional.
- Category and subcategory names are stored in Spanish, exact match.
- `categories.js` is the single source of truth — DB schema and agent tools mirror it.
- Transporte = public transport / rideshares. Carro propio = everything related to owning a car.

---

## Database Schema (Supabase / PostgreSQL)

```sql
-- db/schema.sql

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  color text NOT NULL,
  created_at timestamptz DEFAULT now()
);

CREATE TABLE categories (
  id serial PRIMARY KEY,
  name text NOT NULL UNIQUE,
  type text CHECK (type IN ('fixed', 'variable')) NOT NULL,
  color text NOT NULL
);

CREATE TABLE subcategories (
  id serial PRIMARY KEY,
  category_id int REFERENCES categories(id),
  name text NOT NULL
);

CREATE TABLE transactions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id),
  date date NOT NULL,
  category_id int REFERENCES categories(id),
  subcategory_id int REFERENCES subcategories(id),
  description text,
  amount int NOT NULL,  -- COP integer, always positive
  notes text,
  created_at timestamptz DEFAULT now()
);

CREATE TABLE budget (
  id serial PRIMARY KEY,
  category_id int REFERENCES categories(id),
  month int CHECK (month BETWEEN 1 AND 12),
  year int NOT NULL,
  amount int NOT NULL,  -- planned COP amount for that category/month
  UNIQUE (category_id, month, year)
);
```

---

## Environment Variables

All secrets live in `.env` (local) or each platform's secrets dashboard (production).
**Never hardcode any of these values.**

```bash
# .env.example

# LLM provider: "ollama" for local dev, "gemini" for cloud
LLM_PROVIDER=ollama

# Ollama (local only)
OLLAMA_MODEL=llama3.2
OLLAMA_BASE_URL=http://localhost:11434

# Gemini (cloud/prod)
GEMINI_API_KEY=your_gemini_api_key_here

# Google Sheets — legacy, used only for one-time migration
BUDGET_SHEET_ID=your_google_sheet_id_here
EXPENSES_SHEET_ID=your_google_sheet_id_here
GOOGLE_CREDENTIALS_PATH=credentials/service_account.json

# Supabase
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_anon_key_here

# App
PERSON_NAMES=Name1,Name2
CURRENCY=COP

# FastAPI
API_HOST=0.0.0.0
API_PORT=8000
FRONTEND_URL=http://localhost:5173   # update in production
```

---

## LLM Factory Pattern

The entire codebase must use `get_llm()` from `agent/llm_factory.py`.
**Never instantiate an LLM directly in any other file.**

```python
# agent/llm_factory.py — reference implementation
import os
from langchain_ollama import ChatOllama
from langchain_google_genai import ChatGoogleGenerativeAI

def get_llm():
    provider = os.getenv("LLM_PROVIDER", "ollama")

    if provider == "ollama":
        return ChatOllama(
            model=os.getenv("OLLAMA_MODEL", "llama3.2"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        )
    elif provider == "gemini":
        return ChatGoogleGenerativeAI(
            model="gemini-1.5-flash",
            google_api_key=os.getenv("GEMINI_API_KEY"),
        )
    else:
        raise ValueError(f"Unknown LLM_PROVIDER: '{provider}'. Use 'ollama' or 'gemini'.")
```

---

## Agent Tools (LangGraph)

Implemented in `agent/tools.py`. Do not modify without updating tests.

| Tool | Input | Output | Description |
|---|---|---|---|
| `get_budget_summary` | none | dict by category | Planned vs actual spend for current year |
| `get_expenses` | `month`, `person?` | DataFrame summary | Filtered and aggregated expenses |
| `get_monthly_trend` | none | list of monthly totals | Month-by-month spending evolution |
| `simulate_purchase` | `amount`, `category` | impact analysis | Can we afford X? Effect on remaining budget |

All tools must handle missing data gracefully — return empty results, never raise exceptions.

---

## LangGraph State

```python
from typing import TypedDict, Annotated
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    financial_context: dict   # Loaded once per session
    current_month: str        # e.g. "Enero"
    current_year: int
```

---

## Financial Advisor Persona

- Always answer in the same language the user writes in (Spanish or English)
- Express amounts in COP with thousands separator: `$2.800.000`
- When simulating a purchase, show remaining budget per category after the expense
- Be encouraging but honest — don't sugarcoat overspending
- Never invent data — if information is missing, say so clearly

---

## API Endpoints

### Implemented ✓
```
POST /api/chat                              → LangGraph agent
GET  /api/budget                            → budget summary (Sheets, legacy — Dashboard)
GET  /api/expenses?month=&person=           → filtered expenses (Sheets, legacy)
GET  /api/trend                             → monthly totals (Sheets, legacy)
GET  /api/personas                          → list of users (Sheets, legacy)

GET  /api/users                             → Supabase users
GET/POST/PUT/DELETE /api/categories         → categories CRUD
POST/DELETE         /api/categories/{id}/subcategories
PUT/DELETE          /api/subcategories/{id}
GET  /api/budget/supabase                   → per-user monthly budget rows
POST /api/budget/supabase                   → upsert budget (create or update)
DELETE /api/budget/supabase/{id}
GET  /api/budget/history                    → budget change audit log
GET/POST/PUT/DELETE /api/transactions/db    → Supabase transactions CRUD
POST   /api/transactions/db/migrate-category → bulk reassign transactions to another category
GET/POST/PUT/DELETE /api/debts              → debts CRUD
POST   /api/debts/{id}/payments             → register payment
POST   /api/debts/{id}/disbursements        → retanqueo (borrow more on an existing debt)
DELETE /api/debt-disbursements/{id}         → remove retanqueo
DELETE /api/debt-payments/{id}              → remove payment
GET/POST/PUT/DELETE /api/subscriptions      → recurring subscriptions CRUD (DELETE = soft cancel)
POST   /api/subscriptions/process           → idempotent: create pending subscription transactions
GET    /api/income?year=&month=             → effective income per user (carry-forward)
POST   /api/income                          → upsert income + record history
GET    /api/income/history?user_id=         → audit log of income changes
POST   /api/imports/parse                   → upload statement PDF (multipart) → preview, saves nothing
GET/POST /api/imports                       → list imports (stats) / commit reviewed preview
GET/DELETE /api/imports/{id}                → import + its transactions / delete import (cascades)
POST   /api/imports/review                  → confirm name/category of imported txns (learns rules)
GET/POST/PUT/DELETE /api/savings            → savings products (CDT, fondos, bolsillos)
POST   /api/savings/{id}/movements          → deposit / withdrawal (optionally as a transaction)
POST   /api/savings/{id}/balance            → "actualizar saldo" (difference = yield)
DELETE /api/savings-movements/{id}          → remove movement (+ its transaction)
```

---

## Coding Conventions

- **Language:** English for all code (variables, functions, classes, file names)
- **Comments:** English — add them generously (learning project)
- **Type hints:** Required on all Python function signatures
- **Error handling:** Specific exceptions only, never bare `except:`
- **Secrets:** Always from `os.getenv()`, never hardcoded
- **Category names:** Spanish, exact match to DB — never translate them
- **Money:** Always COP integers — never use floats for monetary values
- **PEP 8:** Max line length 100 chars (Python)
- **ESLint defaults** for React

---

## Development Phases

### Phase 1 — Data layer ✅ COMPLETE
- [x] sheets_loader.py — reads budget and expenses from Google Sheets
- [x] data_processor.py — summaries by category, month, person
- [x] cache.py — TTL cache
- [x] tests/test_loader.py — unit tests with mocks

### Phase 2 — LangGraph Agent ✅ COMPLETE
- [x] llm_factory.py — Ollama ↔ Gemini switch
- [x] tools.py — 4 agent tools
- [x] prompts.py — financial advisor system prompt
- [x] graph.py — StateGraph with ReAct loop
- [x] Conversational responses verified with real Sheets data

### Phase 3 — FastAPI Backend ✅ COMPLETE
- [x] api/main.py — FastAPI app with CORS
- [x] api/models.py — Pydantic models
- [x] api/routes/chat.py — POST /api/chat
- [x] api/routes/dashboard.py — dashboard endpoints

### Phase 4 — React Frontend ✅ COMPLETE
- [x] Vite + React bootstrap
- [x] Design system — dark mode, DM Sans + DM Mono, indigo/violet palette
- [x] App shell — sidebar 240px (desktop) + bottom nav with FAB (mobile), React Router v7
- [x] AppContext — global state, persists across route changes
- [x] categories.js — 15 categories with icon/color/subcategories
- [x] seed.js — budget seed + filterTxns helper
- [x] Shared components: Avatar, UserToggle, MonthNav, CatChip, Modal, TxnForm, DonutChart, TrendBarChart
- [x] Dashboard — KPIs, budget bar, donut, AI insights, 6-month trend, categories vs budget
- [x] Transactions — grouped by day, search + filter, CRUD in-memory
- [x] Budget — editable grid category × month + 12-card monthly view
- [x] Recommendations — deterministic AI rules (overspend, projection, savings rate, etc.)
- [x] Chat — connected to /api/chat

### Phase 5 — Deploy ✅ COMPLETE
- [x] Deploy FastAPI to Railway — https://agenteasesorfinanciero-production.up.railway.app
- [x] Set all backend env vars in Railway dashboard (GOOGLE_CREDENTIALS_JSON, BUDGET_SHEET_ID, EXPENSES_SHEET_ID, PERSON_NAMES, GEMINI_API_KEY, PYTHONPATH, GEMINI_MODEL)
- [x] Smoke tested: /health, /api/personas, /api/transactions, /api/trend, /api/chat all return real data
- [x] railway.toml — startCommand = "uvicorn api.main:app --host 0.0.0.0 --port $PORT"
- [x] sheets_loader.py — supports GOOGLE_CREDENTIALS_JSON env var (production) + file path fallback (local dev)
- [x] Deploy React frontend to Vercel — https://agente-asesor-financiero.vercel.app
- [x] Set VITE_API_URL=https://agenteasesorfinanciero-production.up.railway.app in Vercel dashboard
- [x] Update FRONTEND_URL in Railway with the Vercel URL (for CORS)
- [x] GEMINI_MODEL env var — configurable without code changes (default: gemini-1.5-flash)
- [x] fix: normalize Gemini 2.5+ content blocks to string — ChatResponse now stable with all model versions
- [x] Smoke test full app: charts load from Sheets, chat responds with real financial data

### Phase 6 — Supabase + Sistema de Presupuesto ✅ COMPLETE
*Se elimina la dependencia de Google Sheets para escritura. Supabase es la fuente de verdad
para categorías, presupuesto, deudas y transacciones. Los Sheets siguen usándose solo para
Dashboard charts (legacy) hasta Phase 7.*

#### 6A — Base de datos Supabase ✅

**Modelo de datos completo:**

```sql
-- Usuarios del hogar
CREATE TABLE users (
  id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  color text NOT NULL,   -- color HEX del avatar
  avatar text NOT NULL,  -- inicial del nombre
  created_at timestamptz DEFAULT now()
);

-- Categorías (definidas por el usuario, no hardcodeadas)
CREATE TABLE categories (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name       text NOT NULL,
  icon       text NOT NULL DEFAULT '📦',
  color      text NOT NULL DEFAULT '#94a3b8',
  type       text CHECK (type IN ('fixed', 'variable')) NOT NULL DEFAULT 'variable',
  sort_order int  DEFAULT 0,
  created_at timestamptz DEFAULT now()
);

-- Subcategorías por categoría
CREATE TABLE subcategories (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  category_id uuid REFERENCES categories(id) ON DELETE CASCADE,
  name        text NOT NULL,
  sort_order  int  DEFAULT 0,
  created_at  timestamptz DEFAULT now()
);

-- Presupuesto mensual por categoría y por usuario
-- Cada usuario define su propio monto para cada categoría.
-- Una categoría puede tener presupuesto solo para Belmont, solo para Sofi, o para ambos.
-- Ejemplo: Belmont → Restaurantes $800k | Sofi → Restaurantes $200k
-- Vista Pareja: muestra $1M total (80% Belmont, 20% Sofi) — derivado automáticamente.
CREATE TABLE budget (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  category_id uuid REFERENCES categories(id) ON DELETE CASCADE,
  user_id     uuid REFERENCES users(id),   -- a quién pertenece este presupuesto
  year        int  NOT NULL,
  month       int  NOT NULL CHECK (month BETWEEN 1 AND 12),
  amount      int  NOT NULL,               -- monto en COP para este usuario
  created_at  timestamptz DEFAULT now(),
  UNIQUE (category_id, user_id, year, month)
);

-- Historial de cambios del presupuesto (trazabilidad)
CREATE TABLE budget_history (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  budget_id   uuid REFERENCES budget(id),
  category_id uuid REFERENCES categories(id),
  year        int  NOT NULL,
  month       int  NOT NULL,
  old_amount  int,
  new_amount  int,
  changed_by  uuid REFERENCES users(id),
  reason      text,  -- nota opcional del usuario al cambiar el presupuesto
  changed_at  timestamptz DEFAULT now()
);

-- Transacciones
CREATE TABLE transactions (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id        uuid REFERENCES users(id),
  date           date NOT NULL,
  category_id    uuid REFERENCES categories(id),
  subcategory_id uuid REFERENCES subcategories(id),
  description    text NOT NULL,
  amount         int  NOT NULL,  -- COP positivo siempre
  type           text CHECK (type IN ('income', 'expense')) NOT NULL,
  notes          text,
  created_at     timestamptz DEFAULT now()
);

-- Deudas (créditos, tarjetas, préstamos personales, etc.)
CREATE TABLE debts (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name         text NOT NULL,         -- "Tarjeta Visa", "Préstamo carro"
  description  text,
  total_amount int  NOT NULL,         -- monto original de la deuda en COP
  user_id      uuid REFERENCES users(id),  -- NULL = deuda del hogar compartida
  color        text DEFAULT '#dc2626',
  status       text CHECK (status IN ('active', 'paid')) DEFAULT 'active',
  due_date     date,                  -- fecha de vencimiento total (opcional)
  interest_rate numeric(5,2),        -- tasa de interés (opcional, para info)
  created_at   timestamptz DEFAULT now()
);

-- Abonos a deudas
CREATE TABLE debt_payments (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  debt_id     uuid REFERENCES debts(id) ON DELETE CASCADE,
  amount      int  NOT NULL,          -- monto abonado en COP
  date        date NOT NULL,
  description text,                   -- "Abono cuota 3", "Pago mínimo", etc.
  paid_by     uuid REFERENCES users(id),
  notes       text,
  created_at  timestamptz DEFAULT now()
);
```

**Reglas de negocio clave:**
- Al crear una categoría → queda disponible inmediatamente para transacciones de cualquier usuario
- Una categoría puede tener presupuesto solo de Belmont, solo de Sofi, o de ambos — no hay restricción
- Vista individual (Belmont o Sofi): muestra únicamente las categorías donde ese usuario tiene presupuesto
- Vista Pareja: agrupa por categoría y suma los montos de todos los usuarios que la tengan;
  los porcentajes de contribución se calculan automáticamente (no se configuran)
- El presupuesto de cada usuario es independiente — cada quien edita el suyo sin afectar al otro
- El saldo pendiente de una deuda = `total_amount − SUM(debt_payments.amount)`
- Las deudas se muestran en la vista de Presupuesto con pestaña separada
- Una deuda pagada (saldo = 0) cambia automáticamente a `status = 'paid'`

#### 6B — Backend (FastAPI + Supabase) ✅
- [x] Crear proyecto en supabase.com y ejecutar el schema SQL
- [x] Seed inicial: usuarios (Belmont #6366f1, Sofi #ec4899) + 16 categorías base en Supabase
- [x] Añadir `supabase==2.30.0` a requirements.txt
- [x] `db/client.py` — cliente Supabase singleton (SUPABASE_URL + SUPABASE_SERVICE_KEY)
- [x] `db/queries.py` — todas las queries centralizadas: users, categories+subcategories,
      budget+history, transactions, debts+payments (con pending_amount computado)
- [x] `api/routes/users.py` — GET /api/users
- [x] `api/routes/categories.py` — CRUD completo categories + subcategories
- [x] `api/routes/budget.py` — GET/POST /api/budget/supabase + GET /api/budget/history
- [x] `api/routes/transactions_db.py` — CRUD /api/transactions/db
- [x] `api/routes/debts.py` — CRUD debts + payments
- [x] SUPABASE_URL + SUPABASE_SERVICE_KEY configurados en Railway

#### 6C — Frontend ✅
- [x] `api/client.js` — funciones Supabase: getUsers, getCategories, getBudgetSupabase,
      upsertBudget, getDebts, createDebt, addDebtPayment, getTransactionsDb, CRUD completo
- [x] `AppContext.jsx` — carga users + categories + transactions desde Supabase;
      CRUD real y async contra API; `budget: {}` para compatibilidad con Recommendations
- [x] `TxnForm.jsx` — selector de categoría desde Supabase (UUID-based) + subcategorías + notas
- [x] `Transactions.jsx` — filtro de categoría usa UUID de Supabase; display usa categoryId
- [x] `Budget.jsx` — rediseño completo:
      · Pestaña Presupuesto: lista categorías con edición inline por usuario, barra de progreso,
        vista Pareja muestra contribución de cada usuario
      · Pestaña Deudas: cards con progreso, historial de abonos expandible,
        modales para crear deuda y registrar abonos
- [x] `App.jsx` — saveTxn / deleteTxn son async

#### 6D — Migración de datos ✅ COMPLETE
- [x] Script `data/migrate_to_supabase.py`:
  - Lee transacciones de Google Sheets vía `/api/transactions`
  - Mapea 18 categorías Sheets → 16 categorías Supabase (CATEGORY_MAP dict)
  - Skip automático de filas ya existentes (dedup por user+date+desc+amount)
  - Manejo especial: amount=0 se omite (placeholders TC), amount<0 se convierte a income
  - Resultado: 568 / 575 filas migradas (7 placeholders omitidos, 0 errores)

### Phase 7 — Migración de datos + Agente IA con contexto Supabase ✅ COMPLETE
*Supabase es la fuente de verdad única. Sheets sigue disponible solo como archivo histórico.*
- [x] Script `data/migrate_to_supabase.py` — 568 transacciones históricas importadas
- [x] `agent/tools.py` — reescrito para usar `db/queries.py` (Supabase, no Sheets)
- [x] Añadir herramienta `get_debt_summary` — saldos pendientes por deuda
- [x] `api/routes/summary.py` — nuevos endpoints `/api/summary/budget`, `/api/summary/trend`,
      `/api/summary/expenses` para agregados del Dashboard desde Supabase
- [x] `api/routes/users.py` — GET /api/users
- [x] Dashboard.jsx — usa `/api/summary/budget` para presupuesto; transactions de AppContext
      para KPIs, donut y tendencia; elimina dependencia de Sheets
- [ ] Prompt del agente actualizado para contexto de deudas y splits
- [ ] Test end-to-end: "¿Cuánto le debo a la tarjeta Visa?" → respuesta correcta

### Phase 8 — Gestión de categorías + UX de selección ✅ COMPLETE
*Categorías y subcategorías son completamente editables por el usuario desde la UI.*

**Arquitectura: soft delete**
- `categories` y `subcategories` tienen columna `is_active boolean NOT NULL DEFAULT true`
- Eliminar = `UPDATE SET is_active = false` — las transacciones históricas conservan su `category_id`
- AppContext carga TODAS las categorías (incluidas inactivas) para que los chips de transacciones sigan mostrándose
- Solo las activas aparecen en TxnForm — el usuario puede cambiar categorías viejas a activas

**SQL migration requerida en Supabase (ejecutar una vez):**
```sql
ALTER TABLE categories    ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT true;
ALTER TABLE subcategories ADD COLUMN IF NOT EXISTS is_active boolean NOT NULL DEFAULT true;
ALTER TABLE subcategories ADD COLUMN IF NOT EXISTS icon text NOT NULL DEFAULT '📦';
```

**Cambios implementados:**
- [x] `api/models.py` — campos `is_active`, `icon` en CategoryOut/SubcategoryOut/CategoryUpdate/SubcategoryCreate/SubcategoryUpdate
- [x] `db/queries.py` — `get_categories(include_inactive)`, `delete_category` (soft), `delete_subcategory` (soft), `icon` en `create_subcategory`
- [x] `api/routes/categories.py` — query param `include_inactive` en `GET /api/categories`
- [x] `frontend/src/api/client.js` — `getCategories({ includeInactive })`, `createSubcategory`, `deleteSubcategory`
- [x] `frontend/src/context/AppContext.jsx` — carga todas las categorías; añade `reloadCategories()`
- [x] NEW `frontend/src/components/EmojiPicker.jsx` — grid 8 grupos × 10 emoji (80 total), cierra en click externo
- [x] NEW `frontend/src/components/CategorySelector.jsx` — dropdown plano con jerarquía visual: categorías en negrita + subcategorías indentadas 38px + búsqueda, todo en UN solo desplegable
- [x] `frontend/src/components/TxnForm.jsx` — reemplaza dos selects separados por `CategorySelector` único
- [x] `frontend/src/pages/Budget.jsx` — CRUD completo de categorías/subcategorías: crear con EmojiPicker + color + tipo, eliminar con confirmación (explica soft delete), añadir/eliminar subcategorías inline

### Phase 9 — Suscripciones recurrentes ✅ COMPLETE
*Suscripciones mensuales (Netflix, Spotify, etc.) se registran una vez y generan transacciones automáticas cada mes.*

**SQL migration requerida en Supabase (ejecutar una vez):**
```sql
-- Tabla de suscripciones recurrentes
CREATE TABLE subscriptions (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name           text NOT NULL,
  amount         int  NOT NULL,
  category_id    uuid REFERENCES categories(id),
  subcategory_id uuid REFERENCES subcategories(id),
  user_id        uuid REFERENCES users(id),
  billing_day    int  NOT NULL CHECK (billing_day BETWEEN 1 AND 31),
  icon           text NOT NULL DEFAULT '🔄',
  color          text NOT NULL DEFAULT '#6366f1',
  is_active      boolean NOT NULL DEFAULT true,
  start_date     date NOT NULL DEFAULT CURRENT_DATE,
  end_date       date,   -- set on cancellation (soft delete)
  notes          text,
  created_at     timestamptz DEFAULT now()
);

-- Columna para vincular transacciones auto-creadas a su suscripción
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS subscription_id uuid REFERENCES subscriptions(id);
```

**Arquitectura:**
- `subscriptions` tabla con soft delete (`end_date` + `is_active = false` al cancelar)
- `transactions.subscription_id` → FK a la suscripción que generó la transacción
- `process_pending_subscriptions(year, month)` — idempotente, crea transacciones faltantes
- Auto-procesamiento en AppContext.useEffect: al cargar la app se procesa el mes actual
- Si `billing_day > último día del mes`, se clampea al último día real del mes
- Suscripciones canceladas a mitad de mes siguen siendo cobradas ese mes

**Cambios implementados:**
- [x] SQL migration: tabla `subscriptions` + columna `transactions.subscription_id`
- [x] `api/models.py` — `SubscriptionCreate`, `SubscriptionUpdate`
- [x] `db/queries.py` — `get_subscriptions`, `create_subscription`, `update_subscription`, `cancel_subscription`, `process_pending_subscriptions`
- [x] NEW `api/routes/subscriptions.py` — CRUD + POST /process
- [x] `api/main.py` — registra `subscriptions_router`
- [x] `frontend/src/api/client.js` — `getSubscriptions`, `createSubscription`, `updateSubscription`, `cancelSubscription`, `processSubscriptions`
- [x] `frontend/src/context/AppContext.jsx` — carga suscripciones; auto-procesa mes actual; `subscriptionId` en `mapTxn`; patchers: `addSubscriptionLocal`, `removeSubscriptionLocal`, `reloadSubscriptions`
- [x] `frontend/src/pages/Budget.jsx` — pestaña "Suscripciones": cards, form, KPIs, anotación en filas de presupuesto
- [x] `frontend/src/pages/Transactions.jsx` — badge "🔄 sub" en transacciones automáticas

### Phase 10 — Gastos fijos vs variables + fix de presupuesto en Dashboard ✅ COMPLETE
*El Dashboard separa claramente dos tipos de gasto: **Fijos** (lo que sí o sí hay que pagar este
mes — suscripciones, cuotas de deudas automáticas, y "gastos fijos" manuales sin fecha — se
cuenta desde el día 1 aunque no haya ocurrido en la fecha exacta) y **Variables** (presupuesto
por categoría, tal cual existía, que se va llenando con las transacciones del mes).*

**Bug corregido — presupuesto del Dashboard ~4M COP por debajo del real:**
Dashboard.jsx calculaba su propio total de presupuesto por separado del de Budget.jsx. Budget.jsx
sumaba presupuesto manual + suscripciones + suscripciones en categoría custom + cuotas de deudas
con auto-pago. Dashboard.jsx solo sumaba presupuesto manual + suscripciones en la categoría
"Suscripciones" — le faltaban por completo las cuotas de deudas automáticas (normalmente el
monto más grande) y las suscripciones en categorías distintas a "Suscripciones". Se centralizó
esa lógica en `frontend/src/utils/autoBudget.js`, usada ahora por ambas páginas, para que no
puedan volver a desincronizarse.

**Gastos fijos contados desde el día 1 (antes esperaban a la fecha exacta):**
`process_pending_subscriptions` y `process_pending_debt_installments` esperaban a que llegara
el día de cobro/cuota del mes actual antes de crear la transacción. Ahora se crean de inmediato
al iniciar el mes (conservando la fecha nominal para el registro) — así "cuánto me queda del
presupuesto" es preciso todo el mes, no solo después de que pasa la fecha.

**NEW — "Gastos fijos" manuales (sin fecha fija, ej. pago a la empleada):**
A diferencia de una suscripción (que tiene `billing_day`), un gasto fijo manual se paga todos los
meses pero sin día fijo. El 1 de cada mes se crea una transacción **pendiente** (`is_pending=true`)
por el monto configurado — ya cuenta como gasto del mes — y en Transacciones aparece con ⏳ y un
botón "Marcar pagado" que le pone la fecha de hoy y la saca de "pendiente".

**SQL migration requerida en Supabase (ejecutar una vez):**
```sql
-- Tabla de gastos fijos manuales (sin fecha de cobro fija)
CREATE TABLE recurring_expenses (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name           text NOT NULL,
  amount         int  NOT NULL,
  category_id    uuid REFERENCES categories(id),
  subcategory_id uuid REFERENCES subcategories(id),
  user_id        uuid REFERENCES users(id),
  icon           text NOT NULL DEFAULT '📌',
  color          text NOT NULL DEFAULT '#f59e0b',
  is_active      boolean NOT NULL DEFAULT true,
  start_date     date NOT NULL DEFAULT CURRENT_DATE,
  end_date       date,
  notes          text,
  created_at     timestamptz DEFAULT now()
);

-- Columnas en transactions para soportar gastos fijos pendientes
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS recurring_expense_id uuid REFERENCES recurring_expenses(id);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS is_pending boolean NOT NULL DEFAULT false;
```

**Cambios implementados:**
- [x] `db/queries.py` — quita el guard de "esperar la fecha" en `process_pending_subscriptions`
      y `process_pending_debt_installments`; nueva sección `recurring_expenses` (`get/create/
      update/cancel_recurring_expense`, `process_pending_recurring_expenses`)
- [x] `api/models.py` — `RecurringExpenseCreate/Update`; `is_pending` en `TransactionUpdate`
- [x] NEW `api/routes/recurring_expenses.py` — CRUD + POST /process
- [x] `api/main.py` — registra `recurring_expenses_router`
- [x] NEW `frontend/src/utils/autoBudget.js` — única fuente de verdad para el presupuesto
      automático (subs + gastos fijos + cuotas de deudas), usada por Dashboard y Budget
- [x] `frontend/src/api/client.js` — `getRecurringExpenses`, `createRecurringExpense`,
      `updateRecurringExpense`, `cancelRecurringExpense`, `processRecurringExpenses`
- [x] `frontend/src/context/AppContext.jsx` — carga y auto-procesa gastos fijos del mes actual;
      `completeTransaction()` para marcar una pendiente como pagada; patchers de gastos fijos
- [x] `frontend/src/pages/Dashboard.jsx` — presupuesto corregido; tarjeta "Gastos vs presupuesto"
      dividida en Fijos/Variables; proyección del mes ya no se distorsiona por el booking día 1
- [x] `frontend/src/pages/Budget.jsx` — pestaña "Gastos fijos": cards, form, KPIs; badges de
      "gastos fijos" en las filas de categoría (igual que suscripciones/deudas)
- [x] `frontend/src/pages/Transactions.jsx` — badge "⏳ pendiente" / "📌 fijo" + botón "Marcar
      pagado"
- [x] fix (hallazgo lateral, sin relación con lo anterior): `Budget.jsx` no importaba `updateDebt`
      — editar una deuda lanzaba un error en tiempo de ejecución

### Phase 11 — Retanqueos de deudas ✅ COMPLETE
*Un "retanqueo" es pedir más dinero sobre una deuda existente (ej. pedirle más prestado a la
mamá). En vez de crear otra deuda, se suma al saldo de la misma: así abonos, proyección e
historial quedan juntos.*

**SQL migration requerida en Supabase (ejecutar una vez):**
```sql
CREATE TABLE debt_disbursements (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  debt_id     uuid NOT NULL REFERENCES debts(id) ON DELETE CASCADE,
  amount      int  NOT NULL CHECK (amount > 0),
  date        date NOT NULL,
  description text,
  received_by uuid REFERENCES users(id),
  notes       text,
  created_at  timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_debt_disbursements_debt ON debt_disbursements(debt_id);
```

**Reglas:**
- `debts.total_amount` queda como el monto original (registro histórico, no se modifica)
- `current_total = total_amount + SUM(debt_disbursements.amount)` (computado)
- `pending_amount = current_total − capital pagado`
- Un retanqueo sobre una deuda pagada la reactiva (`status = 'active'`); borrar un retanqueo
  puede volver a dejarla en `paid`
- ~~No crea transacción~~ → desde Phase 14 SÍ crea un **ingreso** del mes (ver Phase 14)

**Cambios implementados:**
- [x] `db/queries.py` — `_compute_debt_stats` suma retanqueos; `create/delete_debt_disbursement`
- [x] `api/models.py` — `DebtDisbursementCreate`; `total_disbursed`, `current_total` en `DebtOut`
- [x] `api/routes/debts.py` — `POST /api/debts/{id}/disbursements`, `DELETE /api/debt-disbursements/{id}`
- [x] `agent/tools.py` — `get_debt_summary` expone `total_disbursed` / `current_total`
- [x] `frontend/src/api/client.js` — `addDebtDisbursement`, `deleteDebtDisbursement`
- [x] `frontend/src/pages/Budget.jsx` — botón "Retanquear" en DebtCard, `DisbursementForm` con
      vista previa del nuevo saldo, retanqueos en el historial expandible

### Phase 12 — Cuotas de crédito: fecha real en el crédito, día 1 en el presupuesto ✅ COMPLETE
*Phase 10 creaba el abono automático de la cuota el día 1, así que el crédito mostraba pagos
que aún no habían ocurrido y bajaba el saldo antes de tiempo. Ahora se separan los dos lados:*
- **Presupuesto (desde el día 1):** la transacción de la cuota se crea con `is_pending=true`
  → cuenta como gasto fijo del mes en Dashboard/Budget, igual que antes
- **Crédito (en la fecha real):** el `debt_payment` solo se registra cuando llega `payment_day`;
  en ese momento la transacción se confirma (`is_pending=false`) con el split capital/interés real
- La transacción pendiente se identifica como la que tiene `debt_id` + fecha de cuota y no está
  referenciada por ningún `debt_payment` (los abonos manuales siempre lo están)
- `_undo_future_auto_payments` — auto-reparación: abonos automáticos con fecha futura (creados por
  la versión anterior) se borran y su transacción vuelve a pendiente
- `_confirm_overdue_pending_installments` — si una cuota quedó pendiente en un mes anterior
  (app no abierta), se confirma en el siguiente procesamiento
- Transactions.jsx: cuotas pendientes muestran "⏳ programada" sin botón "Marcar pagado"
  (cambiar su fecha a mano generaría un duplicado)

### Phase 13 — Importación de extractos bancarios ✅ COMPLETE
*Se sube el PDF del extracto de la tarjeta y las transacciones del mes se crean solas (fecha
y monto exactos); el usuario solo confirma nombre y categoría.*

**Flujo (página "Extractos", `/extractos`):**
1. **Subir** — usuario + PDF (+ contraseña si el PDF la tiene). `POST /api/imports/parse`
   devuelve una vista previa; no guarda nada y el archivo nunca se almacena.
2. **Revisar** — rango de fechas (por defecto el periodo del extracto) y decisiones por fila:
   - *Posible duplicado*: mismo monto y mismo día o ±1 día que una transacción ya registrada
     (manual, gasto fijo, cuota). Emparejamiento 1 a 1; las filas del extracto NUNCA se comparan
     entre sí (dos compras iguales el mismo día son dos compras). Por defecto: ignorar.
   - *Suscripción*: se reconoce por nombre, no por monto (los cobros en USD varían). Por defecto
     "Usar monto real": la transacción automática de la suscripción toma el monto/fecha del banco.
   - *Ya importada*: mismo nº de transacción del banco + fecha + monto → no se vuelve a crear.
   - *Devoluciones*: no se importan por defecto (si se marcan, entran como ingreso).
3. **Categorizar** (`/extractos/:id`) — cada transacción importada queda `needs_review=true`
   ("por categorizar") hasta que el usuario confirma nombre y categoría.

**Decisiones de diseño:**
- Parser determinístico (`pdfplumber` + regex por banco en `data/statements/`), NO un LLM:
  son montos de dinero; un parser lee exacto o falla visible. Hoy: Davivienda (TC).
- Se usa "Valor transacción" (no "valor a pagar"). Cuotas ignoradas: toda compra es un gasto
  completo en su fecha (la TC se paga al 100% cada mes). "Pagos y abonos" a la tarjeta no se leen.
- Sugerencias de nombre + categoría, en orden de prioridad:
  regla exacta del usuario > regla exacta de IA > regla "similar" del usuario (misma marca, otra
  sede) > Gemini (`agent/statement_ai.py`, vía `get_llm()`, salida estructurada) > regla similar de
  IA > "Gastos varios". Al importar, lo que sugirió la IA se guarda como regla `ai`; al confirmar,
  la decisión del usuario se guarda como regla `user` y siempre gana. Textos genéricos
  ("COMPRA NACIONAL") nunca generan regla.
- Suscripciones: el primer match (por nombre o sugerido por Gemini) que el usuario acepta se guarda
  en `subscriptions.statement_match`; desde ahí el match es determinístico, sin IA.
- La IA es opcional: si falla o no hay API key, la importación funciona igual sin sugerencias,
  pero NUNCA en silencio — la vista previa trae `ai_warning` (mensaje legible: API key inválida,
  cuota agotada, timeout, sin conexión) y el paso Revisar lo muestra en un `Toast` temporal.

**SQL migration requerida en Supabase:** `db/migrations/013_statement_imports.sql`
(tablas `statement_imports`, `merchant_rules`; columnas `import_id`, `needs_review`,
`external_ref`, `statement_description`, `suggestion_source` en `transactions`;
`statement_match` en `subscriptions`).

**Archivos:**
- `data/statements/` — `davivienda.py` (parser), `merchants.py` (normalización + reglas),
  `matching.py` (duplicados + suscripciones), `importer.py` (preview / commit / review)
- `agent/statement_ai.py` — sugerencias de categoría y vínculos de suscripción con Gemini
- `api/routes/imports.py`; `PUT /api/transactions/db/{id}` también aprende si la txn es importada
- Frontend: `pages/Imports.jsx`, `pages/ImportWizard.jsx`, `pages/ImportDetail.jsx`,
  `components/imports/*`, `utils/importFormat.js`; badge "🏷 por categorizar" + filtro en
  Transactions.jsx
- Tests: `tests/test_statement_parser.py`, `test_statement_matching.py`, `test_statement_importer.py`

### Phase 14 — Los retanqueos cuentan como ingreso ✅ COMPLETE
*El dinero de un retanqueo entra al hogar y luego se gasta (esos gastos sí se registran); sin
un ingreso que lo compense, "ingresos − gastos" del mes quedaba negativo de forma artificial.*

- Al registrar un retanqueo se crea una transacción `type='income'` en la fecha del retanqueo,
  para quien lo recibió (`received_by` → dueño de la deuda → primer usuario), descripción
  "Retanqueo · {deuda}", categoría **"Préstamos recibidos"** (se crea sola).
- NO usa la categoría "Ingresos": `generate_income_transactions` omite el salario del mes si ya
  hay un ingreso en "Ingresos". NO pone `debt_id`: ese campo significa "abono a la deuda" y la
  lógica de cuotas busca transacciones por él.
- `debt_disbursements.transaction_id` enlaza el ingreso; borrar el retanqueo borra su ingreso.
- Retanqueos anteriores: `record_missing_disbursement_income()` (llamado en
  `POST /api/debts/process`, o sea al abrir la app) les crea el ingreso una sola vez
  (`income_recorded=false` → `true`); un ingreso borrado a mano no se vuelve a crear.
- Si la migración no se ha corrido, el retanqueo se guarda igual (sin ingreso) y se loguea.

**SQL migration requerida en Supabase:** `db/migrations/014_disbursement_income.sql`

### Phase 15 — Usuarios, grupos y permisos ✅ COMPLETE
*Cada persona tiene su usuario (contraseña opcional). Las personas se organizan en grupos
(pareja / familia) y cada quien decide quién puede ver sus datos.*

**Conceptos:**
- `households` = grupo. Todo usuario pertenece a uno; quien se registra solo crea el suyo
  (con categorías iniciales de `db/default_categories.py`) y queda como administrador.
- `users.role`: `admin` (invita, cambia roles, restablece contraseñas, elimina miembros) | `member`.
- `data_shares(owner_id, viewer_id)` = "viewer puede ver los datos de owner". Lo decide el dueño;
  puede ser en una sola dirección.
- Categorías y reglas de comercios son del grupo. Deudas, suscripciones y gastos fijos tienen
  dueño, o `user_id NULL` = "Todo el grupo" (visibles para todos los miembros).

**Seguridad (lo más importante):**
- `api/auth.py`: contraseñas PBKDF2-SHA256, sesiones JWT HS256 (30 días). Secreto: `AUTH_SECRET`
  o, si no existe, derivado de `SUPABASE_SERVICE_KEY`.
- Todos los routers excepto `/api/auth/login|register` se montan con `Depends(require_scope)` en
  `api/main.py` — un endpoint nuevo queda protegido automáticamente.
- `db/scope.py`: `Scope` por petición (ContextVar). **Toda** consulta de `db/queries.py` filtra con
  `_by_household`, `_by_owner` o `_by_household_owner`, y toda escritura por id pasa por `_ensure()`.
  Sin scope, `current_scope()` lanza error (falla cerrado). Solo la sección AUTH no usa scope.
- `transactions.household_id` lo llena un trigger de la base de datos al insertar.
- `USER_PUBLIC_FIELDS`: `password_hash` nunca sale del backend.
- Los endpoints legacy de Google Sheets (`api/routes/dashboard.py`) ya no se montan.
- `api/errors.py`: errores de permisos → 401/403/404 con mensaje claro; cualquier 500 → mensaje
  genérico en español (el detalle técnico solo en logs).
- Tests: `tests/test_auth.py` (cada ruta exige sesión), `tests/test_scope_queries.py` (aislamiento).

**SQL migration requerida en Supabase:** `db/migrations/015_users_and_groups.sql` (después de 013 y
014). Mueve los datos actuales al grupo "Belmont & Sofi"; ambos quedan administradores, se
comparten todo y entran con usuario `belmont` / `sofi` sin contraseña (crearla en Mi cuenta).

**Frontend:** `AuthProvider` + `AuthScreen` (entrar / crear cuenta / unirse con `?invite=CODIGO`),
`pages/Account.jsx` (/cuenta), `pages/Group.jsx` (/grupo), `AccountMenu`, aviso de cuenta sin
contraseña. `UserToggle` muestra "Grupo" + cada persona visible y se oculta si solo te ves a ti.

### Phase 16 — Nueva vista principal ✅ COMPLETE
`pages/Dashboard.jsx` en tres secciones: **Presente** (cuánto queda del presupuesto y por día,
KPIs, alertas, donut, categorías vs presupuesto), **Pasado** (6 meses de ingresos vs gastos,
promedios, categorías que más cambiaron) y **Futuro** (proyección de cierre de mes, ahorro en
6/12 meses sin contar dinero prestado, fecha de pago de cada deuda). Cálculos en
`utils/insights.js`. `GettingStarted` = checklist de primeros pasos que se completa sola.
AppContext carga el año actual y el anterior.

### Phase 17 — Asesor IA por persona ✅ COMPLETE
`POST /api/chat` recibe `view_user_id` (null = Grupo). La ruta reduce el Scope a esa persona
antes de correr el agente, así las herramientas no pueden leer datos de nadie más; el prompt
recibe `{audience}` (quién pregunta y de quién son los datos).

### Phase 18 — Tutoriales y ayuda ✅ COMPLETE
`data/tutorials.js` (un tutorial por sección y por pestaña de Presupuesto),
`components/tutorial/TutorialHost.jsx` (se abre la primera vez; botón "?" siempre visible),
`useTutorialTopic()` para pestañas. Lo visto se guarda en `users.tutorials_seen`.
**Regla:** todo mensaje visible va dirigido al usuario final — nunca mencionar tablas,
migraciones, Supabase ni códigos HTTP en pantalla. Usar `errorMessage(err)` de `api/client.js`.

### Phase 19 — Productos de ahorro: CDT, fondos y bolsillos ✅ COMPLETE
- `savings_products` (tipo, entidad, dueño o "Todo el grupo", monto inicial, tasa EA, fechas de
  CDT) + `savings_movements` (`deposit` / `withdrawal` / `adjustment`). El saldo NO se guarda:
  se calcula como monto inicial + movimientos (igual que las deudas).
- Depósito → gasto en "Ahorro e inversión" (el Dashboard lo cuenta como ahorro, no consumo).
  Retiro → ingreso en "Retiros de ahorro" (no cuenta como ingreso propio en tasa de ahorro ni
  proyecciones, igual que "Préstamos recibidos"). Ambos opcionales ("contarlo en mis movimientos").
  "Actualizar saldo" → ajuste = rendimiento, sin transacción.
- Calculados: `balance`, `monthly_yield`, `value_in_12m`, `value_at_maturity` (CDT), `total_yield`.
- UI: pestaña "Ahorros" en Presupuesto (`components/savings/`), tarjeta "Tus ahorros" en el Futuro
  del Inicio (incluye ahorros − deudas), tutorial `presupuesto-savings`, herramienta del agente
  `get_savings_summary`.
- `utils/insights.js`: `saved = ownIncome − (expense − savingsTransfers)`.

**SQL migration requerida en Supabase:** `db/migrations/016_savings_products.sql` (después de 015).

---

## How to Run Locally

```bash
# 1. Clone and enter the project
git clone https://github.com/YOUR_USERNAME/AgenteAsesorFinanciero.git
cd AgenteAsesorFinanciero

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy and fill in environment variables
cp .env.example .env
# Edit .env with your actual values

# 5. Make sure Ollama is running
ollama run llama3.2

# 6. Start the backend
uvicorn api.main:app --reload --port 8000
# Docs available at http://localhost:8000/docs

# 7. Start the frontend (new terminal)
cd frontend && npm run dev
# App available at http://localhost:5173
```

---

## Important Constraints

- `credentials/` must be in `.gitignore` — never commit service account keys
- Sheet IDs and API keys must never appear in code or commit history
- Supabase anon key is safe in frontend (Supabase RLS handles security)
- Supabase service role key must NEVER go to frontend — backend only
- All monetary amounts: COP integers — never use floats for money
- CORS must be strict — only allow `FRONTEND_URL` in production, never `*`
- The agent loads financial context once per session via the cache layer