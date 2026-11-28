from datetime import date, timedelta
from decimal import Decimal

import pytest

from inventory_agent.service import InventoryService


def option(code, price, *, pack=1, moq=1, lead=2, fee=0, ship=0, threshold=0,
           minimum=0, breaks=None):
    return {"supplier_code": code, "supplier_name": code.title(), "unit_price": str(price),
            "lead_days": lead, "pack_size": pack, "moq": moq,
            "ordering_fee": str(fee), "shipping_fee": str(ship),
            "free_shipping_threshold": str(threshold), "minimum_merchandise": str(minimum),
            "price_breaks": breaks or []}


class FakeClient:
    def __init__(self):
        self.state = {"scenario": "disruption", "simulated_date": "2026-03-01",
                      "deadline": "2026-03-15", "shared_budget": "20000", "active_skus": []}
        self.inventory = []
        self.history = {}
        self.options = {}
        self.orders = []
        self.messages = []
        self.calls = []

    def rpc(self, name, args):
        self.calls.append((name, args))
        if name == "get_demo_state": data = self.state
        elif name == "list_inventory": data = self.inventory
        elif name == "get_sales_history":
            data = [r for r in self.history.get(args["p_sku"], [])
                    if args["p_start"] <= str(r["sale_date"]) <= args["p_end"]]
        elif name == "get_supplier_options": data = self.options.get(args["p_sku"], [])
        elif name == "get_supplier_messages": data = self.messages
        elif name == "get_purchase_orders": data = self.orders
        elif name == "create_inventory_draft": data = {"status": "draft", "total": "5.00"}
        elif name == "send_inventory_order": data = {"status": "sent", "total": "5.00"}
        elif name == "log_inventory_decision": data = "decision-id"
        else: data = 1
        return FakeResponse(data)


class FakeResponse:
    def __init__(self, data): self.data = data
    def execute(self): return self


@pytest.fixture
def fake(): return FakeClient()


def test_eoq_reference_formula_and_rounding(fake):
    svc = InventoryService(fake)
    fake.options["X"] = [option("N", "1", fee="10")]
    fake.inventory = [{"sku": "X", "on_hand": 0, "on_order": 0, "safety_stock": 0}]
    result = svc.calculate_eoq("X", annual_demand=1000, ordering_cost=10, holding_rate=2)
    assert result["eoq"] == 100
    assert result["holding_cost_per_unit_year"] == "2.00"
    result = svc.calculate_eoq("X", annual_demand=1000, ordering_cost=10, holding_rate=2.01)
    assert isinstance(result["eoq"], int)
    half_up = svc.calculate_eoq("X", annual_demand="1010.025", ordering_cost=10, holding_rate=2)
    assert half_up["eoq"] == 101


def test_price_break_is_applied_all_units(fake):
    svc = InventoryService(fake)
    o = option("N", "5", breaks=[{"min_quantity": 500, "unit_price": "4.80"}])
    assert svc._candidate(o, 499).unit_price == Decimal("5")
    assert svc._candidate(o, 500).merchandise == Decimal("2400.00")


def test_zero_demand_returns_zero_eoq_and_no_stockout(fake):
    svc = InventoryService(fake)
    fake.options["X"] = [option("N", "1", fee="10")]
    fake.inventory = [{"sku": "X", "on_hand": 4, "on_order": 0, "safety_stock": 0}]
    d = date(2026, 3, 1)
    fake.history["X"] = [{"sale_date": (d-timedelta(days=i)).isoformat(), "units": 0, "annotation": None} for i in range(90)]
    assert svc.calculate_eoq("X")["eoq"] == 0
    assert svc.predict_stockout("X")["stockout_date"] is None


def test_annotated_exclusions_only_and_missing_days_are_zero(fake):
    svc = InventoryService(fake)
    end = date(2026, 3, 1)
    fake.history["PEN"] = [
        {"sale_date": (end-timedelta(days=1)).isoformat(), "units": 100, "annotation": "one-off"},
        {"sale_date": (end-timedelta(days=2)).isoformat(), "units": 10, "annotation": None},
    ]
    with pytest.raises(ValueError):
        svc.estimate_demand("PEN", ["PEN:2026-02-27"], as_of=end)
    included = svc.estimate_demand("PEN", as_of=end)
    excluded = svc.estimate_demand("PEN", ["PEN:2026-02-28"], as_of=end)
    assert Decimal(included["average_daily_demand"]) == (Decimal(110) / 90).quantize(Decimal("0.0001"))
    assert Decimal(excluded["average_daily_demand"]) == (Decimal(10) / 90).quantize(Decimal("0.0001"))
    assert included["days"] == excluded["days"] == 90


def test_consolidation_cost_750_separate_vs_620_combined(fake):
    svc = InventoryService(fake)
    for sku, price in [("PEN", "1"), ("NOTE", "3"), ("MARK", "2")]:
        fake.options[sku] = [option("DESK", price, fee=20, ship=30, threshold=600)]
    separate = sum(Decimal(svc.order_total_cost([{"sku": sku, "quantity": 100}], "DESK")["total"])
                   for sku in ("PEN", "NOTE", "MARK"))
    combined = Decimal(svc.order_total_cost(
        [{"sku": "PEN", "quantity": 100}, {"sku": "NOTE", "quantity": 100}, {"sku": "MARK", "quantity": 100}], "DESK"
    )["total"])
    assert separate == Decimal("750.00")
    assert combined == Decimal("620.00")


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True, "12"])
def test_invalid_quantities_rejected(fake, quantity):
    svc = InventoryService(fake)
    with pytest.raises(ValueError): svc.create_purchase_order(
        "N", [{"sku": "X", "quantity": quantity}], "disruption:N"
    )


def test_pack_and_moq_constraints_are_checked_for_estimates(fake):
    svc = InventoryService(fake)
    fake.options["X"] = [option("N", "5", pack=10, moq=20)]
    with pytest.raises(ValueError):
        svc.order_total_cost([{"sku": "X", "quantity": 15}], "N")
    with pytest.raises(ValueError):
        svc.order_total_cost([{"sku": "X", "quantity": 10}], "N")


def test_duplicate_lines_rejected(fake):
    svc = InventoryService(fake)
    with pytest.raises(ValueError): svc.create_purchase_order("N", [
        {"sku": "X", "quantity": 1}, {"sku": "X", "quantity": 2}], "disruption:N")


def test_draft_reads_existing_orders_and_requires_stable_idempotency_key(fake):
    svc = InventoryService(fake)
    with pytest.raises(ValueError, match="stable scenario:supplier"):
        svc.create_purchase_order("N", [{"sku": "X", "quantity": 1}], "invented-key")
    assert not any(name == "get_purchase_orders" for name, _ in fake.calls)
    result = svc.create_purchase_order("N", [{"sku": "X", "quantity": 1}], "disruption:N")
    assert result["status"] == "draft"
    names = [name for name, _ in fake.calls]
    assert names.index("get_purchase_orders") < names.index("create_inventory_draft")


def test_write_transport_error_is_reported_as_unknown_not_failed():
    class UncertainClient:
        def rpc(self, name, args):
            raise TimeoutError("provider diagnostic must not be forwarded")

    svc = InventoryService(UncertainClient())
    with pytest.raises(RuntimeError, match="result is unknown") as error:
        svc.send_purchase_order("test-order")
    assert "provider diagnostic" not in str(error.value)


def test_scheduled_receipt_applies_at_start_of_due_date(fake):
    svc = InventoryService(fake)
    fake.inventory = [{"sku": "X", "on_hand": 2, "on_order": 0, "safety_stock": 0}]
    end = date(2026, 3, 1)
    fake.history["X"] = [{"sale_date": (end-timedelta(days=i)).isoformat(), "units": 1,
                          "annotation": None} for i in range(90)]
    fake.orders = [{"status": "sent", "due_on": "2026-03-03", "lines": [{"sku": "X", "quantity": 10}]}]
    assert svc.predict_stockout("X", horizon_days=4)["stockout_date"] is None
    fake.orders = []
    assert svc.predict_stockout("X", horizon_days=4)["stockout_date"] == "2026-03-03"


def test_disruption_switches_to_less_delayed_supplier(fake):
    svc = InventoryService(fake)
    fake.state["scenario"] = "disruption"
    fake.inventory = [{"sku": "PAPER-A4", "on_hand": 0, "on_order": 0, "safety_stock": 40,
                       "trusted_cumulative_cap": 1200}]
    fake.state["active_skus"] = ["PAPER-A4"]
    fake.options["PAPER-A4"] = [option("NORTH", "5", lead=2), option("WEST", "5.60", lead=3)]
    end = date(2026, 3, 1)
    fake.history["PAPER-A4"] = [{"sale_date": (end-timedelta(days=i)).isoformat(), "units": 20, "annotation": None} for i in range(90)]
    fake.messages = [{"message_text": "Paper lead time changed from 2 days to 21 days."}]
    plan = svc.plan_orders()
    assert plan["supplier_orders"][0]["supplier_code"] == "WEST"
    assert plan["evidence"][0]["lead_days_used"] == 21
    assert plan["evidence"][0]["supplier_lead_days_used"] == 3


def test_budget_feasibility_and_model_tool_boundary(fake):
    svc = InventoryService(fake)
    fake.state["active_skus"] = []
    fake.state["shared_budget"] = "20000"
    fake.options["TONER"] = [option("TECH", "114", fee=30, ship=60, threshold=5000)]
    fake.options["CHAIR"] = [option("TECH", "171", fee=30, ship=60, threshold=5000)]
    assert svc.order_total_cost([{"sku": "TONER", "quantity": 100}], "TECH")["total"] == "11430.00"
    assert svc.order_total_cost([{"sku": "CHAIR", "quantity": 50}], "TECH")["total"] == "8580.00"
    assert Decimal("11430") + Decimal("8580") > Decimal("20000")
    tools = svc.model_tools()
    tool_names = {tool.name for tool in tools}
    assert len(tools) == 13
    assert not {"reset_scenario", "receive_due", "advance_clock"} & tool_names
    draft = next(tool for tool in tools if tool.name == "create_purchase_order")
    assert set(draft.args_schema.model_fields) == {"supplier_code", "lines", "idempotency_key"}
    assert not {"client_key", "sql", "budget", "quantity_cap"} & set(draft.args_schema.model_fields)


def test_eoq_model_tool_supports_annotated_sale_sensitivity(fake):
    svc = InventoryService(fake)
    fake.options["PEN-BLU"] = [option("DESK", "1", fee="20")]
    fake.inventory = [{"sku": "PEN-BLU", "on_hand": 0, "on_order": 0,
                       "safety_stock": 0, "holding_rate": "0.25"}]
    end = date(2026, 3, 1)
    fake.history["PEN-BLU"] = [
        {"sale_date": (end-timedelta(days=offset)).isoformat(),
         "units": 900 if offset == 15 else 10,
         "annotation": "one-off extra sale" if offset == 15 else None}
        for offset in range(90)
    ]
    tool = next(t for t in svc.model_tools() if t.name == "calculate_eoq")
    normal = tool.invoke({"sku": "PEN-BLU"})
    excluded = tool.invoke({"sku": "PEN-BLU", "excluded_sale_ids": ["PEN-BLU:2026-02-14"]})
    assert normal["annual_demand"] != excluded["annual_demand"]
    assert normal["eoq"] > excluded["eoq"]


def test_plan_respects_shared_budget_and_trusted_sku_caps(fake):
    svc = InventoryService(fake)
    fake.state.update(scenario="budget", active_skus=["CHAIR-ERG", "TONER-BLK"], shared_budget="20000")
    fake.inventory = [
        {"sku": "CHAIR-ERG", "on_hand": 0, "on_order": 0, "safety_stock": 0, "trusted_cumulative_cap": 250},
        {"sku": "TONER-BLK", "on_hand": 0, "on_order": 0, "safety_stock": 0, "trusted_cumulative_cap": 500},
    ]
    fake.options["TONER-BLK"] = [option("TECH", "120", lead=7, fee=30, ship=60,
                                              threshold=5000, breaks=[{"min_quantity": 100, "unit_price": "114"}])]
    fake.options["CHAIR-ERG"] = [option("TECH", "180", lead=7, fee=30, ship=60,
                                              threshold=5000, breaks=[{"min_quantity": 50, "unit_price": "171"}])]
    end = date(2026, 3, 1)
    for sku in ("CHAIR-ERG", "TONER-BLK"):
        fake.history[sku] = [{"sale_date": (end-timedelta(days=i)).isoformat(), "units": 100,
                              "annotation": None} for i in range(90)]
    plan = svc.plan_orders()
    assert plan["budget_feasible"] is True
    assert Decimal(plan["total"]) <= Decimal("20000")
    quantities = {line["sku"]: line["quantity"] for order in plan["supplier_orders"] for line in order["lines"]}
    assert all(quantity <= cap for quantity, cap in [(quantities.get("CHAIR-ERG", 0), 250),
                                                      (quantities.get("TONER-BLK", 0), 500)])
