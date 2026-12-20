-- ============================================================
-- Phase 13 — Importación de extractos bancarios
-- Ejecutar UNA vez en Supabase (SQL Editor). Es idempotente.
-- ============================================================

-- Una fila por cada extracto importado (para ver qué entró en cada importación)
CREATE TABLE IF NOT EXISTS statement_imports (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users(id),
  bank          text NOT NULL,
  card_last4    text,
  period_start  date,              -- período de facturación del extracto
  period_end    date,
  date_from     date NOT NULL,     -- rango de fechas que el usuario eligió importar
  date_to       date NOT NULL,
  file_name     text,
  rows_in_file  int  NOT NULL DEFAULT 0,
  rows_imported int  NOT NULL DEFAULT 0,
  rows_skipped  int  NOT NULL DEFAULT 0,   -- duplicados ignorados / ya importados / fuera de rango
  rows_merged   int  NOT NULL DEFAULT 0,   -- suscripciones actualizadas con el monto real
  created_at    timestamptz DEFAULT now()
);

-- Transacciones: vínculo con su importación + estado "por categorizar".
-- ON DELETE CASCADE: borrar una importación borra las transacciones que creó.
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS import_id uuid
  REFERENCES statement_imports(id) ON DELETE CASCADE;
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS needs_review boolean NOT NULL DEFAULT false;
-- Número de transacción del banco: evita importar dos veces la misma fila
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS external_ref text;
-- Texto original del extracto (nunca se edita): de aquí se aprenden las reglas
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS statement_description text;
-- De dónde salió la categoría sugerida: user_rule | ai_rule | similar_rule | ai | default
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS suggestion_source text;

CREATE INDEX IF NOT EXISTS idx_transactions_import ON transactions(import_id);

-- Reglas aprendidas: comercio del extracto → nombre + categoría.
-- source = 'user' (decisión del usuario, siempre gana) | 'ai' (sugerencia de Gemini)
CREATE TABLE IF NOT EXISTS merchant_rules (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  pattern        text NOT NULL UNIQUE,   -- comercio normalizado, ej. "JUAN VALDEZ TORRE CENTRAL"
  display_name   text,
  category_id    uuid REFERENCES categories(id) ON DELETE CASCADE,
  subcategory_id uuid REFERENCES subcategories(id) ON DELETE SET NULL,
  source         text NOT NULL CHECK (source IN ('user', 'ai')),
  created_at     timestamptz DEFAULT now(),
  updated_at     timestamptz DEFAULT now()
);

-- Suscripciones: cómo aparece en el extracto (ej. "ANTHROPIC CLAUDE SUB").
-- Se guarda la primera vez que el usuario confirma el match.
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS statement_match text;
