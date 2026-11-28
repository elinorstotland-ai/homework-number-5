-- Reject SQL NULL/empty line payloads. The original array-type test treated SQL NULL
-- as unknown, which could otherwise create a zero-line draft from a trusted RPC caller.
BEGIN;
CREATE OR REPLACE FUNCTION public.create_inventory_draft(
  p_scenario text, p_supplier text, p_lines jsonb, p_idempotency_key text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
DECLARE
  st inventory.demo_state%ROWTYPE;
  sup inventory.suppliers%ROWTYPE;
  existing inventory.purchase_orders%ROWTYPE;
  item jsonb;
  item_sku text;
  q_numeric numeric;
  q integer;
  sp inventory.supplier_products%ROWTYPE;
  chosen_price numeric(12,2);
  line_sum numeric(12,2) := 0;
  merchandise numeric(12,2);
  total_cost numeric(12,2);
  fingerprint text;
  new_order uuid;
  reserved numeric(12,2);
  used_cap numeric;
BEGIN
  SELECT * INTO st FROM inventory.demo_state WHERE singleton FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'demo state is missing'; END IF;
  IF p_scenario IS DISTINCT FROM st.scenario_code THEN RAISE EXCEPTION 'scenario is not active'; END IF;
  IF p_idempotency_key IS NULL OR length(p_idempotency_key) NOT BETWEEN 1 AND 160 THEN
    RAISE EXCEPTION 'invalid idempotency key';
  END IF;
  IF p_lines IS NULL OR jsonb_typeof(p_lines) IS DISTINCT FROM 'array' THEN
    RAISE EXCEPTION 'lines must be a nonempty JSON array';
  END IF;
  IF jsonb_array_length(p_lines)=0 THEN RAISE EXCEPTION 'lines must be a nonempty JSON array'; END IF;
  IF (SELECT count(*) FROM jsonb_array_elements(p_lines)) <>
     (SELECT count(DISTINCT value->>'sku') FROM jsonb_array_elements(p_lines)) THEN
    RAISE EXCEPTION 'duplicate SKU lines are not allowed';
  END IF;
  fingerprint := md5(p_scenario || ':' || p_supplier || ':' || p_lines::text);
  SELECT * INTO existing FROM inventory.purchase_orders
   WHERE run_id=st.run_id AND idempotency_key=p_idempotency_key;
  IF FOUND THEN
    IF existing.request_hash <> fingerprint THEN RAISE EXCEPTION 'idempotency key payload conflict'; END IF;
    RETURN jsonb_build_object('order_id',existing.order_id,'status',existing.status,'total',existing.total,'reused',true);
  END IF;
  SELECT * INTO sup FROM inventory.suppliers WHERE supplier_code=p_supplier;
  IF NOT FOUND THEN RAISE EXCEPTION 'unknown supplier'; END IF;
  new_order := gen_random_uuid();
  INSERT INTO inventory.purchase_orders(order_id,run_id,scenario_code,supplier_code,idempotency_key,request_hash,status,created_on,due_on)
    VALUES(new_order,st.run_id,p_scenario,p_supplier,p_idempotency_key,fingerprint,'draft',st.simulated_date,st.simulated_date);
  FOR item IN SELECT value FROM jsonb_array_elements(p_lines) AS x(value) LOOP
    IF jsonb_typeof(item) <> 'object' OR (SELECT count(*) FROM jsonb_object_keys(item)) <> 2
       OR NOT (item ? 'sku') OR NOT (item ? 'quantity') THEN
      RAISE EXCEPTION 'each line must contain only sku and quantity';
    END IF;
    item_sku := item->>'sku';
    IF item_sku IS NULL OR NOT EXISTS (
      SELECT 1 FROM inventory.scenario_skus WHERE scenario_code=p_scenario AND sku=item_sku
    ) OR NOT EXISTS (SELECT 1 FROM inventory.products WHERE sku=item_sku AND active) THEN
      RAISE EXCEPTION 'SKU is inactive or not in this scenario';
    END IF;
    IF jsonb_typeof(item->'quantity') <> 'number' THEN RAISE EXCEPTION 'quantity must be numeric'; END IF;
    q_numeric := (item->>'quantity')::numeric;
    IF q_numeric <= 0 OR q_numeric <> trunc(q_numeric) OR q_numeric > 2147483647 THEN
      RAISE EXCEPTION 'quantity must be a positive integer';
    END IF;
    q := q_numeric::integer;
    SELECT * INTO sp FROM inventory.supplier_products WHERE supplier_code=p_supplier AND sku=item_sku;
    IF NOT FOUND THEN RAISE EXCEPTION 'supplier does not offer SKU %',item_sku; END IF;
    IF q < sp.moq OR q % sp.pack_size <> 0 THEN RAISE EXCEPTION 'quantity violates MOQ or pack size for %',item_sku; END IF;
    SELECT COALESCE((SELECT pb.unit_price FROM inventory.price_breaks pb
      WHERE pb.supplier_code=p_supplier AND pb.sku=item_sku AND pb.min_quantity<=q
      ORDER BY pb.min_quantity DESC LIMIT 1),sp.unit_price) INTO chosen_price;
    INSERT INTO inventory.po_lines(order_id,sku,quantity,unit_price,line_total)
      VALUES(new_order,item_sku,q,chosen_price,round(chosen_price*q,2));
    line_sum := line_sum + round(chosen_price*q,2);
    SELECT COALESCE(sum(prior.quantity),0) INTO used_cap
      FROM inventory.po_lines prior JOIN inventory.purchase_orders p ON p.order_id=prior.order_id
      WHERE prior.sku=item_sku AND p.run_id=st.run_id AND p.order_id<>new_order
        AND p.status IN ('draft','sent','received');
    IF used_cap + q > (SELECT trusted_cumulative_cap FROM inventory.products WHERE sku=item_sku) THEN
      RAISE EXCEPTION 'cumulative SKU cap exceeded for %',item_sku;
    END IF;
  END LOOP;
  merchandise := round(line_sum,2);
  IF merchandise < sup.minimum_merchandise THEN RAISE EXCEPTION 'supplier minimum merchandise not met'; END IF;
  total_cost := merchandise + sup.ordering_fee + CASE
    WHEN merchandise < sup.free_shipping_threshold THEN sup.shipping_fee ELSE 0 END;
  UPDATE inventory.purchase_orders SET
    merchandise_total=merchandise, ordering_fee=sup.ordering_fee,
    shipping_fee=CASE WHEN merchandise < sup.free_shipping_threshold THEN sup.shipping_fee ELSE 0 END,
    total=total_cost,
    due_on=st.simulated_date + (SELECT max(sp2.lead_days) FROM inventory.po_lines l2
      JOIN inventory.supplier_products sp2 ON sp2.supplier_code=p_supplier AND sp2.sku=l2.sku
      WHERE l2.order_id=new_order)
    WHERE order_id=new_order;
  SELECT COALESCE(sum(total),0) INTO reserved FROM inventory.purchase_orders
    WHERE run_id=st.run_id AND status IN ('draft','sent','received');
  IF reserved > st.shared_budget THEN RAISE EXCEPTION 'shared run budget exceeded'; END IF;
  RETURN jsonb_build_object('order_id',new_order,'status','draft','merchandise_total',merchandise,
    'ordering_fee',sup.ordering_fee,'shipping_fee',CASE WHEN merchandise < sup.free_shipping_threshold THEN sup.shipping_fee ELSE 0 END,
    'total',total_cost,'reused',false);
END
$fn$;
COMMIT;
