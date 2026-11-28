-- Stage 1 read API: narrow public RPCs. No model-facing arbitrary SQL surface.
BEGIN;

CREATE FUNCTION public.list_inventory()
RETURNS TABLE (
  sku text, name text, category text, unit_name text, active boolean,
  trusted_cumulative_cap integer, on_hand integer, safety_stock integer, on_order integer
)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
  SELECT p.sku,p.name,p.category,p.unit_name,p.active,p.trusted_cumulative_cap,
         v.on_hand,v.safety_stock,v.on_order
  FROM inventory.products p JOIN inventory.v_stock_position v USING (sku)
  ORDER BY p.sku
$fn$;

CREATE FUNCTION public.get_sales_history(p_sku text,p_start date,p_end date)
RETURNS TABLE (sale_date date,units integer,annotation text)
LANGUAGE plpgsql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
BEGIN
  IF p_start IS NULL OR p_end IS NULL OR p_end < p_start OR p_end-p_start > 365 THEN
    RAISE EXCEPTION 'invalid history date range (maximum 366 inclusive days)';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM inventory.products WHERE sku=p_sku) THEN
    RAISE EXCEPTION 'unknown SKU';
  END IF;
  RETURN QUERY SELECT h.sale_date,h.units,h.annotation FROM inventory.sales_history h
    WHERE h.sku=p_sku AND h.sale_date BETWEEN p_start AND p_end ORDER BY h.sale_date;
END
$fn$;

CREATE FUNCTION public.get_supplier_options(p_sku text)
RETURNS TABLE (
  supplier_code text,supplier_name text,unit_price numeric,lead_days integer,
  pack_size integer,moq integer,price_breaks jsonb,ordering_fee numeric,
  shipping_fee numeric,free_shipping_threshold numeric,minimum_merchandise numeric
)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
  SELECT sp.supplier_code,s.name,sp.unit_price,sp.lead_days,sp.pack_size,sp.moq,
         COALESCE((SELECT jsonb_agg(jsonb_build_object('min_quantity',pb.min_quantity,'unit_price',pb.unit_price)
                      ORDER BY pb.min_quantity)
                   FROM inventory.price_breaks pb
                   WHERE pb.supplier_code=sp.supplier_code AND pb.sku=sp.sku),'[]'::jsonb),
         s.ordering_fee,s.shipping_fee,s.free_shipping_threshold,s.minimum_merchandise
  FROM inventory.supplier_products sp JOIN inventory.suppliers s USING (supplier_code)
  WHERE sp.sku=p_sku ORDER BY sp.supplier_code
$fn$;

CREATE FUNCTION public.get_supplier_messages(p_scenario text)
RETURNS TABLE (supplier_code text,supplier_name text,message_text text,received_on date)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
  SELECT m.supplier_code,s.name,m.message_text,m.received_on
  FROM inventory.supplier_messages m JOIN inventory.suppliers s USING (supplier_code)
  WHERE m.scenario_code=p_scenario ORDER BY m.message_id
$fn$;

CREATE FUNCTION public.get_demo_state()
RETURNS jsonb
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
  SELECT jsonb_build_object('run_id',st.run_id,'scenario',st.scenario_code,
    'simulated_date',st.simulated_date,'deadline',st.deadline,'currency',st.currency,
    'shared_budget',st.shared_budget,'active_skus',
    COALESCE((SELECT jsonb_agg(ss.sku ORDER BY ss.sku) FROM inventory.scenario_skus ss
      WHERE ss.scenario_code=st.scenario_code),'[]'::jsonb))
  FROM inventory.demo_state st WHERE st.singleton
$fn$;

CREATE FUNCTION public.get_purchase_orders()
RETURNS TABLE (
  order_id uuid,supplier_code text,idempotency_key text,status text,created_on date,
  due_on date,merchandise_total numeric,ordering_fee numeric,shipping_fee numeric,total numeric,lines jsonb
)
LANGUAGE sql STABLE SECURITY INVOKER
SET search_path = pg_catalog, inventory
AS $fn$
  SELECT po.order_id,po.supplier_code,po.idempotency_key,po.status,po.created_on,po.due_on,
    po.merchandise_total,po.ordering_fee,po.shipping_fee,po.total,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('sku',l.sku,'quantity',l.quantity,
      'unit_price',l.unit_price,'line_total',l.line_total) ORDER BY l.sku)
      FROM inventory.po_lines l WHERE l.order_id=po.order_id),'[]'::jsonb)
  FROM inventory.purchase_orders po JOIN inventory.demo_state st ON po.run_id=st.run_id
  WHERE st.singleton ORDER BY po.created_on,po.order_id
$fn$;

REVOKE ALL ON FUNCTION public.list_inventory() FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.get_sales_history(text,date,date) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.get_supplier_options(text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.get_supplier_messages(text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.get_demo_state() FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.get_purchase_orders() FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.list_inventory() TO service_role;
GRANT EXECUTE ON FUNCTION public.get_sales_history(text,date,date) TO service_role;
GRANT EXECUTE ON FUNCTION public.get_supplier_options(text) TO service_role;
GRANT EXECUTE ON FUNCTION public.get_supplier_messages(text) TO service_role;
GRANT EXECUTE ON FUNCTION public.get_demo_state() TO service_role;
GRANT EXECUTE ON FUNCTION public.get_purchase_orders() TO service_role;

COMMIT;
