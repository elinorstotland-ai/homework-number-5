-- Live Stage 1 verification. Every successful test write is rolled back.
BEGIN;
CREATE TEMP TABLE stage1_verify_results (
  case_name text PRIMARY KEY,
  expected text NOT NULL,
  actual text NOT NULL,
  passed boolean NOT NULL
) ON COMMIT DROP;

DO $tests$
DECLARE
  rejected boolean;
  state_code text;
  payload jsonb;
  existing_orders integer;
BEGIN
  -- Use an isolated scenario inside this transaction; the final ROLLBACK restores the user's state.
  PERFORM public.reset_inventory_demo('disruption');

  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":10.5}]','verify:fractional');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('fractional quantity','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":11}]','verify:pack');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('invalid pack size','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":5}]','verify:moq');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('MOQ violation','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":1300}]','verify:direct-cap');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('single-order cumulative cap','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":10}]','verify:changed-key');
  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":20}]','verify:changed-key');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('changed payload, reused key','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":700}]','verify:split-a');
  rejected := false; state_code := NULL;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":700}]','verify:split-b');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('split orders over cumulative cap','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);

  PERFORM public.reset_inventory_demo('budget');
  rejected := false; state_code := NULL;
  BEGIN
    -- 200 chairs are within the 250-unit SKU cap but cost $34,230, above the shared $20,000 budget.
    PERFORM public.create_inventory_draft('budget','TECH','[{"sku":"CHAIR-ERG","quantity":200}]','verify:budget');
  EXCEPTION WHEN OTHERS THEN rejected := true; GET STACKED DIAGNOSTICS state_code = RETURNED_SQLSTATE;
  END;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('shared budget violation','rejected','rejected SQLSTATE '||COALESCE(state_code,'?'),rejected);
  SELECT count(*) INTO existing_orders FROM inventory.purchase_orders;
  INSERT INTO pg_temp.stage1_verify_results VALUES ('budget rejection leaves no order','zero orders',''||existing_orders,existing_orders=0);

  PERFORM public.reset_inventory_demo('disruption');
END
$tests$;

SELECT case_name,expected,actual,passed FROM pg_temp.stage1_verify_results ORDER BY case_name;
ROLLBACK;
