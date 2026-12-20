-- ============================================================
-- Phase 15 — Usuarios con contraseña, grupos (pareja / familia) y permisos
-- Ejecutar UNA vez en Supabase (SQL Editor). Es idempotente.
-- Requiere las migraciones 013 y 014.
-- ============================================================

-- ── Grupos ───────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS households (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name        text NOT NULL,
  invite_code text NOT NULL UNIQUE,      -- código para que otros se unan al grupo
  created_at  timestamptz DEFAULT now()
);

-- ── Usuarios ─────────────────────────────────────────────────────────────────
ALTER TABLE users ADD COLUMN IF NOT EXISTS username       text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash  text;        -- NULL = entra sin contraseña
ALTER TABLE users ADD COLUMN IF NOT EXISTS household_id   uuid REFERENCES households(id);
ALTER TABLE users ADD COLUMN IF NOT EXISTS role           text NOT NULL DEFAULT 'member';
ALTER TABLE users ADD COLUMN IF NOT EXISTS tutorials_seen jsonb NOT NULL DEFAULT '[]'::jsonb;
DO $$ BEGIN
  ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ('admin', 'member'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE UNIQUE INDEX IF NOT EXISTS users_username_lower_key ON users (lower(username));

-- ── Permisos: "viewer puede ver los datos de owner" ─────────────────────────
CREATE TABLE IF NOT EXISTS data_shares (
  owner_id   uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  viewer_id  uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at timestamptz DEFAULT now(),
  PRIMARY KEY (owner_id, viewer_id),
  CHECK (owner_id <> viewer_id)
);

-- ── Cada dato pertenece a un grupo ───────────────────────────────────────────
ALTER TABLE categories         ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);
ALTER TABLE debts              ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);
ALTER TABLE subscriptions      ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);
ALTER TABLE recurring_expenses ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);
ALTER TABLE merchant_rules     ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);
ALTER TABLE transactions       ADD COLUMN IF NOT EXISTS household_id uuid REFERENCES households(id);

-- Los nombres de categoría ya no son únicos globalmente: cada grupo tiene las suyas
ALTER TABLE categories DROP CONSTRAINT IF EXISTS categories_name_key;
-- Las reglas aprendidas de comercios son de cada grupo
ALTER TABLE merchant_rules DROP CONSTRAINT IF EXISTS merchant_rules_pattern_key;
CREATE UNIQUE INDEX IF NOT EXISTS merchant_rules_household_pattern_key
  ON merchant_rules (household_id, pattern);

CREATE INDEX IF NOT EXISTS idx_transactions_household ON transactions (household_id);
CREATE INDEX IF NOT EXISTS idx_categories_household   ON categories (household_id);
CREATE INDEX IF NOT EXISTS idx_users_household        ON users (household_id);

-- Las transacciones se crean desde muchos lugares (manuales, suscripciones,
-- cuotas, primas, extractos...). En vez de depender de que cada uno recuerde
-- el grupo, la base de datos lo deduce sola al insertar.
CREATE OR REPLACE FUNCTION set_transaction_household() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.household_id IS NULL THEN
    NEW.household_id := COALESCE(
      (SELECT household_id FROM users              WHERE id = NEW.user_id),
      (SELECT household_id FROM subscriptions      WHERE id = NEW.subscription_id),
      (SELECT household_id FROM recurring_expenses WHERE id = NEW.recurring_expense_id),
      (SELECT household_id FROM debts              WHERE id = NEW.debt_id),
      (SELECT household_id FROM categories         WHERE id = NEW.category_id)
    );
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_transactions_household ON transactions;
CREATE TRIGGER trg_transactions_household
  BEFORE INSERT ON transactions
  FOR EACH ROW EXECUTE FUNCTION set_transaction_household();

-- ── Datos existentes → grupo "Belmont & Sofi" ────────────────────────────────
DO $$
DECLARE hh uuid;
BEGIN
  SELECT id INTO hh FROM households ORDER BY created_at LIMIT 1;

  IF hh IS NULL THEN
    INSERT INTO households (name, invite_code)
    VALUES ('Belmont & Sofi', upper(substr(md5(random()::text), 1, 8)))
    RETURNING id INTO hh;

    -- Los usuarios que ya existían administran el grupo
    UPDATE users SET role = 'admin' WHERE household_id IS NULL;

    -- ...y se comparten todo entre sí (como funcionaba hasta hoy). Solo en la
    -- primera ejecución: volver a correr el script no debe restaurar permisos
    -- que alguien haya quitado después.
    INSERT INTO data_shares (owner_id, viewer_id)
    SELECT a.id, b.id FROM users a JOIN users b ON a.id <> b.id
     WHERE a.household_id IS NULL AND b.household_id IS NULL
    ON CONFLICT DO NOTHING;
  END IF;

  UPDATE users SET household_id = hh WHERE household_id IS NULL;
  UPDATE users
     SET username = lower(regexp_replace(name, '[^a-zA-Z0-9]', '', 'g'))
   WHERE username IS NULL;

  UPDATE categories         SET household_id = hh WHERE household_id IS NULL;
  UPDATE debts              SET household_id = hh WHERE household_id IS NULL;
  UPDATE subscriptions      SET household_id = hh WHERE household_id IS NULL;
  UPDATE recurring_expenses SET household_id = hh WHERE household_id IS NULL;
  UPDATE merchant_rules     SET household_id = hh WHERE household_id IS NULL;
  UPDATE transactions       SET household_id = hh WHERE household_id IS NULL;
END $$;
