-- ============================================================
-- Phase 14 — Los retanqueos cuentan como ingreso del mes
-- Ejecutar UNA vez en Supabase (SQL Editor). Es idempotente.
-- ============================================================
-- El dinero recibido por un retanqueo entra a la cuenta del hogar, y luego sale
-- como gastos (que sí se registran). Sin un ingreso que lo compense, el cuadre
-- "ingresos − gastos" del mes queda negativo de forma artificial.

-- Transacción de ingreso creada por este retanqueo.
-- ON DELETE SET NULL: si alguien borra el ingreso a mano, el retanqueo sigue existiendo.
ALTER TABLE debt_disbursements ADD COLUMN IF NOT EXISTS transaction_id uuid
  REFERENCES transactions(id) ON DELETE SET NULL;

-- false = retanqueo anterior a este cambio: la app le crea su ingreso UNA sola vez
-- (al abrirla). Así un ingreso borrado a propósito no se vuelve a crear.
ALTER TABLE debt_disbursements ADD COLUMN IF NOT EXISTS income_recorded boolean NOT NULL DEFAULT false;
