-- Run as the owner of a new finora_ai database after creating finora_loader.
BEGIN;
DO $$
BEGIN
  IF current_database() <> 'finora_ai' THEN
    RAISE EXCEPTION 'Connect to finora_ai first';
  END IF;
END; $$;
CREATE SCHEMA IF NOT EXISTS finora;
CREATE TABLE IF NOT EXISTS finora.customers(
  customer_id text PRIMARY KEY, home_city text NOT NULL, typical_spend_inr numeric(15,2) NOT NULL CHECK(typical_spend_inr>0));
CREATE TABLE IF NOT EXISTS finora.transactions(
  transaction_id text PRIMARY KEY, customer_id text NOT NULL REFERENCES finora.customers(customer_id),
  transaction_timestamp timestamptz NOT NULL, amount_paise bigint NOT NULL CHECK(amount_paise>0),
  category text NOT NULL, merchant text NOT NULL, payment_method text NOT NULL, city text NOT NULL,
  status text NOT NULL CHECK(status IN ('Success','Failed')), new_device boolean NOT NULL, is_fraud boolean NOT NULL);
GRANT CONNECT,TEMPORARY ON DATABASE finora_ai TO finora_loader;
GRANT USAGE ON SCHEMA finora TO finora_loader;
GRANT SELECT,INSERT ON finora.customers,finora.transactions TO finora_loader;
COMMIT;
