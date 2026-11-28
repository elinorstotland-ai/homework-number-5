-- Exercise transactional draft/send/receive behavior; the outer transaction rolls back all changes.
BEGIN;
DO $tests$
DECLARE
  first_result jsonb;
  retry_result jsonb;
  order_uuid uuid;
  state_before integer;
  state_after integer;
  received_count integer;
  separate_total numeric;
BEGIN
  PERFORM public.reset_inventory_demo('consolidation');
  separate_total := 0;
  first_result := public.create_inventory_draft('consolidation','DESK','[{"sku":"PEN-BLU","quantity":100}]','test-separate:pens');
  separate_total := separate_total + (first_result->>'total')::numeric;
  first_result := public.create_inventory_draft('consolidation','DESK','[{"sku":"NOTE-A5","quantity":100}]','test-separate:notebooks');
  separate_total := separate_total + (first_result->>'total')::numeric;
  first_result := public.create_inventory_draft('consolidation','DESK','[{"sku":"MARK-BLU","quantity":100}]','test-separate:markers');
  separate_total := separate_total + (first_result->>'total')::numeric;
  IF separate_total <> 750 THEN RAISE EXCEPTION 'three separate orders should total 750, got %',separate_total; END IF;

  PERFORM public.reset_inventory_demo('consolidation');
  SELECT on_hand INTO state_before FROM inventory.stock WHERE sku='PEN-BLU';
  first_result := public.create_inventory_draft('consolidation','DESK',
    '[{"sku":"PEN-BLU","quantity":100},{"sku":"NOTE-A5","quantity":100},{"sku":"MARK-BLU","quantity":100}]',
    'test-lifecycle:desk');
  IF (first_result->>'total')::numeric <> 620 THEN RAISE EXCEPTION 'combined price should be 620'; END IF;
  IF (first_result->>'reused')::boolean THEN RAISE EXCEPTION 'first draft unexpectedly reused'; END IF;
  retry_result := public.create_inventory_draft('consolidation','DESK',
    '[{"sku":"PEN-BLU","quantity":100},{"sku":"NOTE-A5","quantity":100},{"sku":"MARK-BLU","quantity":100}]',
    'test-lifecycle:desk');
  IF NOT (retry_result->>'reused')::boolean THEN RAISE EXCEPTION 'identical retry was not reused'; END IF;
  order_uuid := (first_result->>'order_id')::uuid;
  IF order_uuid <> (retry_result->>'order_id')::uuid THEN RAISE EXCEPTION 'retry returned a different order'; END IF;
  IF (public.send_inventory_order(order_uuid)->>'status') <> 'sent' THEN RAISE EXCEPTION 'order did not send'; END IF;
  IF (public.send_inventory_order(order_uuid)->>'status') <> 'sent' THEN RAISE EXCEPTION 'repeat send changed state'; END IF;
  IF (SELECT on_order FROM inventory.v_stock_position WHERE sku='PEN-BLU') <> 100 THEN
    RAISE EXCEPTION 'sent order did not increase on_order';
  END IF;
  PERFORM public.advance_inventory_clock(4);
  received_count := public.receive_due_inventory_orders();
  IF received_count <> 1 THEN RAISE EXCEPTION 'expected one due order, received %',received_count; END IF;
  IF public.receive_due_inventory_orders() <> 0 THEN RAISE EXCEPTION 'repeat receipt was not idempotent'; END IF;
  SELECT on_hand INTO state_after FROM inventory.stock WHERE sku='PEN-BLU';
  IF state_after <> state_before+100 THEN RAISE EXCEPTION 'receipt did not add stock exactly once'; END IF;
  IF (SELECT on_order FROM inventory.v_stock_position WHERE sku='PEN-BLU') <> 0 THEN
    RAISE EXCEPTION 'received order remained in on_order';
  END IF;

  PERFORM public.reset_inventory_demo('consolidation');
  first_result := public.create_inventory_draft('consolidation','DESK','[{"sku":"PEN-BLU","quantity":500}]','test-pen-discount');
  IF (first_result->>'total')::numeric <> 525 THEN RAISE EXCEPTION '500 discounted pens should total 525'; END IF;
  PERFORM public.reset_inventory_demo('budget');
  first_result := public.create_inventory_draft('budget','TECH','[{"sku":"TONER-BLK","quantity":100}]','test-toner-discount');
  IF (first_result->>'total')::numeric <> 11430 THEN RAISE EXCEPTION '100 discounted toner should total 11430'; END IF;
  PERFORM public.reset_inventory_demo('budget');
  first_result := public.create_inventory_draft('budget','TECH','[{"sku":"CHAIR-ERG","quantity":50}]','test-chair-discount');
  IF (first_result->>'total')::numeric <> 8580 THEN RAISE EXCEPTION '50 discounted chairs should total 8580'; END IF;
  PERFORM public.reset_inventory_demo('disruption');
  first_result := public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":500}]','test-paper-discount');
  IF (first_result->>'total')::numeric <> 2400 THEN RAISE EXCEPTION '500 discounted paper units should total 2400'; END IF;
END
$tests$;
ROLLBACK;
