-- ============================================================
-- Phase 19 — Productos de ahorro: CDT, fondos y bolsillos
-- Ejecutar UNA vez en Supabase (SQL Editor). Es idempotente.
-- Requiere la migración 015 (grupos).
-- ============================================================

CREATE TABLE IF NOT EXISTS savings_products (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  household_id    uuid NOT NULL REFERENCES households(id),
  user_id         uuid REFERENCES users(id),        -- NULL = de todo el grupo
  type            text NOT NULL CHECK (type IN ('cdt', 'fund', 'pocket')),
  name            text NOT NULL,                     -- "CDT Bancolombia 6 meses", "Bolsillo viaje"
  institution     text,                              -- banco o entidad (opcional)
  opening_balance int  NOT NULL DEFAULT 0,           -- monto cuando se registró en la app
  annual_rate     numeric(6,3),                      -- rendimiento efectivo anual (EA %)
  start_date      date NOT NULL DEFAULT CURRENT_DATE,
  maturity_date   date,                              -- solo CDT: fecha de vencimiento
  color           text NOT NULL DEFAULT '#10b981',
  status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed')),
  notes           text,
  created_at      timestamptz DEFAULT now()
);

-- Cada cambio de saldo queda registrado:
--   deposit     dinero que entra al producto   (opcional: gasto del mes en "Ahorro e inversión")
--   withdrawal  dinero que sale del producto   (opcional: ingreso del mes en "Retiros de ahorro")
--   adjustment  actualización al valor real del banco: la diferencia es rendimiento (o pérdida)
CREATE TABLE IF NOT EXISTS savings_movements (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  product_id     uuid NOT NULL REFERENCES savings_products(id) ON DELETE CASCADE,
  type           text NOT NULL CHECK (type IN ('deposit', 'withdrawal', 'adjustment')),
  amount         int  NOT NULL,                      -- deposit/withdrawal > 0; adjustment puede ser negativo
  date           date NOT NULL,
  user_id        uuid REFERENCES users(id),          -- quién lo registró / a nombre de quién
  transaction_id uuid REFERENCES transactions(id) ON DELETE SET NULL,
  notes          text,
  created_at     timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_savings_products_household ON savings_products (household_id);
CREATE INDEX IF NOT EXISTS idx_savings_movements_product  ON savings_movements (product_id);
