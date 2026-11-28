-- Run only after the Stage 1 migration. Every write below is rolled back.
BEGIN;
DO $tests$
DECLARE rejected boolean;
BEGIN
  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH',NULL,'test-null-lines');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'null line payload was accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[]','test-empty-lines');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'empty line payload was accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":10.5}]','test-fraction');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'fractional quantity was accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":11}]','test-pack');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'invalid pack quantity was accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":5}]','test-moq');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'below-MOQ quantity was accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":1300}]','test-cap');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'cumulative SKU cap was not enforced'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH',
      '[{"sku":"PAPER-A4","quantity":10},{"sku":"PAPER-A4","quantity":20}]','test-duplicate');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'duplicate SKU lines were accepted'; END IF;

  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','DESK','[{"sku":"PEN-BLU","quantity":10}]','test-minimum');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'supplier minimum was not enforced'; END IF;

  PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":10}]','test-payload-conflict');
  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":20}]','test-payload-conflict');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'changed payload reused an idempotency key'; END IF;

  PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":700}]','test-split-cap-a');
  rejected := false;
  BEGIN
    PERFORM public.create_inventory_draft('disruption','NORTH','[{"sku":"PAPER-A4","quantity":700}]','test-split-cap-b');
  EXCEPTION WHEN OTHERS THEN rejected := true;
  END;
  IF NOT rejected THEN RAISE EXCEPTION 'split orders exceeded the cumulative paper cap'; END IF;
END
$tests$;
ROLLBACK;
