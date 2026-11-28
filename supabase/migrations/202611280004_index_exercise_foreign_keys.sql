-- Cover foreign-key columns flagged by the post-migration Supabase advisor.
BEGIN;
CREATE INDEX agent_decisions_scenario_idx ON inventory.agent_decisions(scenario_code);
CREATE INDEX demo_state_scenario_idx ON inventory.demo_state(scenario_code);
CREATE INDEX purchase_orders_scenario_idx ON inventory.purchase_orders(scenario_code);
CREATE INDEX purchase_orders_supplier_idx ON inventory.purchase_orders(supplier_code);
CREATE INDEX scenario_skus_sku_idx ON inventory.scenario_skus(sku);
CREATE INDEX supplier_messages_scenario_idx ON inventory.supplier_messages(scenario_code);
CREATE INDEX supplier_messages_supplier_idx ON inventory.supplier_messages(supplier_code);
CREATE INDEX supplier_products_sku_idx ON inventory.supplier_products(sku);
COMMIT;
