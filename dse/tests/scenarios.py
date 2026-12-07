"""Every path through the flow, not just the happy one.

  bench --site dse.localhost execute dse.tests.scenarios.run

Each check is independent: a failure is recorded and the run carries on, so the summary
at the end lists everything that is wrong rather than only the first problem.
"""

import math
import traceback

import frappe
import frappe.website.utils
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, flt, nowdate

from dse.api import contract as contract_api
from dse.api import purchase_order as po_api
from dse.setup import install

MD, BUYER, VENDOR = "md@dse.localhost", "purchase@dse.localhost", "vendor@dse.localhost"
OTHER_VENDOR = "othervendor@dse.localhost"
COMPANY = "DS Engineering"
results: list[tuple[str, str, str]] = []
section_name = ""


def section(name):
	global section_name
	section_name = name
	print(f"\n== {name}")


def record(ok, name, detail=""):
	results.append(("PASS" if ok else "FAIL", f"{section_name}: {name}", detail))
	print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  [{detail}]" if detail and not ok else ""))


def check(name, fn):
	"""fn must run without raising and return a truthy value (or None)."""
	try:
		out = fn()
		frappe.db.commit()
		record(out is None or bool(out), name, "" if out is None or out else f"returned {out!r}")
	except Exception as e:
		frappe.db.rollback()
		frappe.clear_messages()
		record(False, name, f"{type(e).__name__}: {str(e)[:160]}")


def blocked(name, fn):
	"""fn must raise: the action is supposed to be refused."""
	try:
		fn()
	except Exception as e:
		frappe.db.rollback()
		frappe.clear_messages()
		record(True, f"{name} -> blocked ({type(e).__name__})")
		return
	frappe.db.rollback()
	record(False, name, "went through but should have been blocked")


def as_user(user):
	frappe.set_user(user)


# ---------------------------------------------------------------- builders


def setup_extras():
	as_user("Administrator")
	if not frappe.db.exists("User", OTHER_VENDOR):
		user = frappe.get_doc({"doctype": "User", "email": OTHER_VENDOR, "first_name": "Other Vendor", "send_welcome_email": 0,
			"user_type": "Website User", "roles": [{"role": "Supplier"}]})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", {"supplier_name": "Other Demo Supplier"}):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": "Other Demo Supplier",
			"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
			"portal_users": [{"user": OTHER_VENDOR}]}).insert(ignore_permissions=True)
	if not frappe.db.exists("Item", "WRK-NORECIPE"):
		frappe.get_doc({"doctype": "Item", "item_code": "WRK-NORECIPE", "item_name": "Site Supervision (no recipe)",
			"item_group": "Construction Work Items", "stock_uom": "Nos", "is_stock_item": 0, "is_sales_item": 1,
			"standard_rate": 1000}).insert(ignore_permissions=True)
	if not frappe.db.exists("Item", "WRK-SKIRT"):
		frappe.get_doc({"doctype": "Item", "item_code": "WRK-SKIRT", "item_name": "Skirting (per metre, no recipe)",
			"item_group": "Construction Work Items", "stock_uom": "Meter", "is_stock_item": 0, "is_sales_item": 1,
			"standard_rate": 150}).insert(ignore_permissions=True)
	frappe.db.commit()


def customer():
	return frappe.db.get_value("Customer", {"customer_name": "Demo Customer (Residence)"}, "name")


def supplier():
	return frappe.db.get_value("Supplier", {"supplier_name": "Demo Building Supplies"}, "name")


def new_contract(rows, user=BUYER, insert=True, **extra):
	as_user(user)
	doc = frappe.get_doc({"doctype": "Contract", "party_type": "Customer", "party_name": customer(), "dse_company": COMPANY,
		"start_date": nowdate(), "end_date": add_days(nowdate(), 90), "contract_terms": "Test contract.",
		"dse_specification": rows, **extra})
	if insert:
		doc.insert()
		frappe.db.commit()
	return doc


def qty_of(row):
	return flt(new_contract([row]).dse_specification[0].quantity, 3)


def new_po(user=BUYER, supplier_name=None, qty=100):
	as_user(user)
	warehouse = frappe.db.get_value("Warehouse", {"company": COMPANY, "warehouse_name": "Stores"}, "name")
	po = frappe.get_doc({"doctype": "Purchase Order", "supplier": supplier_name or supplier(), "company": COMPANY,
		"transaction_date": nowdate(), "schedule_date": add_days(nowdate(), 7),
		"items": [{"item_code": "MAT-BRICK", "qty": qty, "rate": 9, "schedule_date": add_days(nowdate(), 7), "warehouse": warehouse}]})
	po.insert()
	frappe.db.commit()
	return po.name


def act(user, po, action):
	as_user(user)
	doc = apply_workflow(frappe.get_doc("Purchase Order", po), action)
	frappe.db.commit()
	return doc


def set_reason(user, po, field, reason="Test reason."):
	as_user(user)
	frappe.db.set_value("Purchase Order", po, field, reason)
	frappe.db.commit()


PATHS = {
	"Draft": [],
	"Pending MD Approval": [(BUYER, "Submit for MD Approval")],
	"Rejected by MD": [(BUYER, "Submit for MD Approval"), ("md-reject", None)],
	"Pending Vendor Approval": [(BUYER, "Submit for MD Approval"), (MD, "Approve")],
	"Rejected by Vendor": [(BUYER, "Submit for MD Approval"), (MD, "Approve"), ("vendor-reject", None)],
	"Approved": [(BUYER, "Submit for MD Approval"), (MD, "Approve"), ("vendor-accept", None)],
}


def po_in_state(state, qty=100):
	po = new_po(qty=qty)
	for who, action in PATHS[state]:
		if who == "md-reject":
			set_reason(MD, po, "dse_md_rejection_reason")
			act(MD, po, "Reject")
		elif who == "vendor-reject":
			as_user(VENDOR)
			po_api.vendor_decide(po, "reject", "Test vendor reason.")
			frappe.db.commit()
		elif who == "vendor-accept":
			as_user(VENDOR)
			po_api.vendor_decide(po, "accept")
			frappe.db.commit()
		else:
			act(who, po, action)
	assert frappe.db.get_value("Purchase Order", po, "workflow_state") == state
	return po


def state_of(po):
	return frappe.db.get_value("Purchase Order", po, "workflow_state")


def receive(po, qty=None, user=MD):
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	as_user(user)
	pr = make_purchase_receipt(po)
	if qty is not None:
		pr.items[0].qty = qty
		pr.items[0].received_qty = qty
	pr.insert()
	pr.submit()
	frappe.db.commit()
	return pr


# ---------------------------------------------------------------- scenarios


def test_quantities():
	section("A. Specification quantities")
	W, B, P, S, N = "WRK-BRICK230", "WRK-PCC148", "WRK-PLAST12", "WRK-SKIRT", "WRK-NORECIPE"
	check("count only: 5 Nos -> 5", lambda: qty_of({"component": "c", "work_item": N, "nos": 5}) == 5)
	check("length only: 2 x 12.5 m -> 25", lambda: qty_of({"component": "c", "work_item": S, "nos": 2, "length": 12.5}) == 25)
	check("area: 4 x 6 x 3 -> 72", lambda: qty_of({"component": "c", "work_item": P, "nos": 4, "length": 6, "height": 3}) == 72)
	check("volume: 4 x 6 x 0.23 x 3 -> 16.56", lambda: qty_of({"component": "c", "work_item": W, "nos": 4, "length": 6, "width": 0.23, "height": 3}) == 16.56)
	check("deduction is negative: 1 x 1 x 0.23 x 2.1 -> -0.483", lambda: qty_of({"component": "c", "work_item": W, "nos": 1, "length": 1, "width": 0.23, "height": 2.1, "is_deduction": 1}) == -0.483)
	check("Nos left blank defaults to 1", lambda: qty_of({"component": "c", "work_item": B, "length": 10, "width": 8, "height": 0.1}) == 8)
	check("Nos 0 counts for nothing", lambda: qty_of({"component": "c", "work_item": W, "nos": 0, "length": 6, "width": 0.23, "height": 3}) == 0)
	blocked("negative length", lambda: new_contract([{"component": "c", "work_item": W, "nos": 1, "length": -6, "width": 0.23, "height": 3}]))
	blocked("negative Nos", lambda: new_contract([{"component": "c", "work_item": W, "nos": -2, "length": 6}]))
	blocked("line without a work item", lambda: new_contract([{"component": "c", "nos": 1, "length": 6}]))
	blocked("line without a component name", lambda: new_contract([{"work_item": W, "nos": 1, "length": 6}]))

	def amounts():
		doc = new_contract([{"component": "a", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3},
			{"component": "b", "work_item": P, "nos": 1, "length": 10, "height": 3, "rate": 400}])
		a, b = doc.dse_specification
		return a.rate == 7500 and a.amount == flt(6.9 * 7500, 2) and b.rate == 400 and b.amount == 12000 and doc.dse_total_contract_value == flt(6.9 * 7500 + 12000, 2)

	check("rate defaults from the price list, typed rate is kept, total adds up", amounts)
	check("unit of measure is filled from the work item", lambda: new_contract([{"component": "a", "work_item": P, "nos": 1, "length": 2, "height": 2}]).dse_specification[0].uom == "Square Meter")
	check("a contract with no specification still saves (plain ERPNext contract)", lambda: new_contract([]).name)

	# The figures a user really entered: together they come to about 1,07,811 crore.
	huge = [
		{"component": "Brickwork", "work_item": W, "nos": 10000, "length": 34, "width": 56, "height": 7},
		{"component": "Plaster", "work_item": P, "nos": 1000, "length": 45, "width": 67, "height": 78},
	]

	def huge_message():
		try:
			new_contract(huge)
		except frappe.ValidationError as e:
			frappe.db.rollback()
			frappe.clear_messages()
			text = str(e)
			return "too large" in text and "Row 1" in text and "Nos" in text
		return False

	check("absurdly large dimensions are refused with a plain message naming the row", huge_message)
	check("the live preview warns about them before saving", lambda: (as_user(BUYER), "too large" in (contract_api.preview({"dse_company": COMPANY, "dse_specification": [dict(huge[0], name="x"), dict(huge[1], name="y")]})["warning"] or ""))[1])
	check("a normal contract gets no such warning", lambda: (as_user(BUYER), contract_api.preview({"dse_company": COMPANY, "dse_specification": [{"name": "x", "work_item": W, "nos": 1, "length": 42, "width": 0.23, "height": 3}]})["warning"])[1] is None)
	check("a large but storable contract (about 900 crore) still saves", lambda: new_contract([{"component": "c", "work_item": W, "nos": 100, "length": 100, "width": 0.23, "height": 5.2}]).dse_total_contract_value > 8e7)


def test_live_form():
	section("A2. Live form: picking a work item, and figures before saving")
	W, P, N = "WRK-BRICK230", "WRK-PLAST12", "WRK-NORECIPE"
	as_user(BUYER)

	def details():
		d = contract_api.get_work_item_details(W)
		return d["item_name"] == "Brickwork 230 mm in CM 1:6" and d["uom"] == "Cubic Meter" and d["rate"] == 7500 and d["has_recipe"]

	check("picking a work item returns its name, unit and selling rate", details)
	check("a work item without a recipe says so", lambda: contract_api.get_work_item_details(N)["has_recipe"] is False)
	blocked("details for an item that does not exist", lambda: contract_api.get_work_item_details("NO-SUCH-ITEM"))
	blocked("vendor login asking for work item details", lambda: (as_user(VENDOR), contract_api.get_work_item_details(W)))
	blocked("vendor login asking for a preview", lambda: (as_user(VENDOR), contract_api.preview({"dse_specification": []})))
	as_user(BUYER)

	rows = [
		{"name": "a", "work_item": W, "nos": 1, "length": 42, "width": 0.23, "height": 3},
		{"name": "b", "work_item": W, "nos": 3, "length": 1, "width": 0.23, "height": 2.1, "is_deduction": 1},
		{"name": "c", "work_item": P, "nos": 2, "length": 42, "height": 3, "rate": 400},
		{"name": "d", "work_item": "", "nos": 1, "length": 5},
		{"name": "e", "work_item": W, "nos": 1, "length": -4, "width": 0.23, "height": 3},
	]

	def same_as_saved():
		as_user(BUYER)
		out = contract_api.preview({"dse_company": COMPANY, "dse_specification": rows})
		saved = new_contract([{k: v for k, v in r.items() if k != "name"} | {"component": r["name"]} for r in rows[:3]])
		s = {r.component: r for r in saved.dse_specification}
		ok_rows = all(
			out["rows"][n]["quantity"] == s[n].quantity and out["rows"][n]["rate"] == s[n].rate and out["rows"][n]["amount"] == s[n].amount
			for n in ("a", "b", "c")
		)
		mats_preview = [(m["item_code"], m["net_qty"], m["waste_qty"], m["qty"], m["amount"]) for m in out["materials"]]
		mats_saved = [(m.item_code, m.net_qty, m.waste_qty, m.qty, m.amount) for m in saved.dse_materials]
		return (ok_rows and mats_preview == mats_saved and out["total_contract_value"] == saved.dse_total_contract_value
			and out["total_material_cost"] == saved.dse_total_material_cost)

	check("the preview shows exactly what saving then stores (rows, totals, materials)", same_as_saved)

	def preview_rules():
		as_user(BUYER)
		out = contract_api.preview({"dse_company": COMPANY, "dse_specification": rows})
		return (set(out["rows"]) == {"a", "b", "c"} and out["rows"]["a"]["rate"] == 7500 and out["rows"]["c"]["rate"] == 400
			and out["rows"]["a"]["uom"] == "Cubic Meter" and out["rows"]["c"]["uom"] == "Square Meter")

	check("unfinished and negative lines are left out; default rate filled, typed rate kept", preview_rules)

	def saves_nothing():
		as_user(BUYER)
		before = frappe.db.count("Contract")
		contract_api.preview({"dse_company": COMPANY, "dse_specification": rows})
		contract_api.preview({"dse_specification": []})
		return frappe.db.count("Contract") == before

	check("a preview saves nothing", saves_nothing)
	check("an empty specification previews as empty", lambda: (as_user(BUYER), contract_api.preview({"dse_specification": []}))[1]["materials"] == [])
	check("a no-recipe work item is reported in the preview", lambda: (as_user(BUYER), contract_api.preview({"dse_specification": [{"name": "x", "work_item": N, "nos": 2}]}))[1]["missing_recipes"] == N)


def test_bom():
	section("B. Bill of materials")
	W, B, R, P, N = "WRK-BRICK230", "WRK-PCC148", "WRK-RCCM20", "WRK-PLAST12", "WRK-NORECIPE"

	def exact():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3}])
		m = {x.item_code: x for x in doc.dse_materials}
		q = 6.9
		return (abs(m["MAT-BRICK"].net_qty - q * 500) < 0.001 and abs(m["MAT-BRICK"].waste_qty - q * 500 * 0.05) < 0.001
			and m["MAT-BRICK"].qty == math.ceil(q * 500 * 1.05) and m["MAT-CEMENT"].qty == math.ceil(q * 1.26 * 1.02)
			and abs(m["MAT-SAND"].qty - flt(q * 0.27 * 1.05, 3)) < 0.001 and m["MAT-BRICK"].amount == m["MAT-BRICK"].qty * 9)

	check("net, waste, round-up and amount are exact for one wall", exact)

	def aggregated():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3},
			{"component": "bed", "work_item": B, "nos": 1, "length": 5, "width": 4, "height": 0.1},
			{"component": "slab", "work_item": R, "nos": 1, "length": 5, "width": 4, "height": 0.15},
			{"component": "plaster", "work_item": P, "nos": 2, "length": 10, "height": 3}])
		m = {x.item_code: x for x in doc.dse_materials}
		cement = 6.9 * 1.26 + 2 * 3.4 + 3 * 8 + 60 * 0.09
		return (len(doc.dse_materials) == 5 and abs(m["MAT-CEMENT"].net_qty - cement) < 0.001
			and abs(m["MAT-STEEL"].qty - flt(3 * 80 * 1.03, 3)) < 0.001 and "WRK-RCCM20" in m["MAT-CEMENT"].used_in
			and abs(doc.dse_total_material_cost - sum(x.amount for x in doc.dse_materials)) < 0.01)

	check("the same material from four work items is added into one line", aggregated)

	def deduction():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3},
			{"component": "opening", "work_item": W, "nos": 2, "length": 1, "width": 0.23, "height": 2.1, "is_deduction": 1}])
		m = {x.item_code: x for x in doc.dse_materials}
		return abs(m["MAT-BRICK"].net_qty - (6.9 - 0.966) * 500) < 0.001

	check("openings reduce the materials", deduction)

	def over_deduction():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 1, "width": 0.23, "height": 1},
			{"component": "opening", "work_item": W, "nos": 1, "length": 5, "width": 0.23, "height": 3, "is_deduction": 1}])
		return len(doc.dse_materials) == 0 and doc.dse_total_material_cost == 0

	check("a deduction bigger than the wall never gives a negative quantity to buy", over_deduction)

	def missing():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3},
			{"component": "supervision", "work_item": N, "nos": 3}])
		return doc.dse_missing_recipes == N and len(doc.dse_materials) == 3 and doc.dse_bom_status == "Draft"

	check("a work item with no recipe is reported and adds no materials", missing)

	def recalculated():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3}])
		before = doc.dse_materials[0].qty
		doc.dse_specification[0].length = 20
		doc.save()
		return doc.dse_materials[0].qty == math.ceil(13.8 * 500 * 1.05) and before != doc.dse_materials[0].qty

	check("editing a draft contract recalculates the BOM", recalculated)

	def frozen():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3}])
		as_user(MD)
		doc = frappe.get_doc("Contract", doc.name)
		doc.submit()
		frappe.db.commit()
		bricks = doc.dse_materials[0].qty
		as_user("Administrator")
		bom = frappe.db.get_value("Item", W, "default_bom")
		row = frappe.db.get_value("BOM Item", {"parent": bom, "item_code": "MAT-BRICK"}, "name")
		old = frappe.db.get_value("BOM Item", row, "dse_waste_percent")
		frappe.db.set_value("BOM Item", row, "dse_waste_percent", 50)
		try:
			again = frappe.get_doc("Contract", doc.name)
			return again.dse_bom_status == "Final" and again.dse_materials[0].qty == bricks
		finally:
			frappe.db.set_value("BOM Item", row, "dse_waste_percent", old)
			frappe.db.commit()

	check("after signing, the BOM is Final and a later recipe change does not alter it", frozen)

	def locked():
		doc = new_contract([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3}])
		as_user(MD)
		doc = frappe.get_doc("Contract", doc.name)
		doc.submit()
		frappe.db.commit()
		doc = frappe.get_doc("Contract", doc.name)
		doc.dse_specification[0].length = 99
		doc.save()

	blocked("changing the specification of a signed contract", locked)


def test_contract_documents():
	section("C. Documents created from the contract")
	W, N = "WRK-BRICK230", "WRK-NORECIPE"
	rows = [{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3}]

	draft = new_contract(rows)
	blocked("Sales Order from an unsigned contract", lambda: contract_api.make_sales_order(draft.name))
	blocked("Material Request from an unsigned contract", lambda: contract_api.make_material_request(draft.name))

	def signed(rows=rows, **extra):
		doc = new_contract(rows, **extra)
		as_user(MD)
		doc = frappe.get_doc("Contract", doc.name)
		doc.submit()
		frappe.db.commit()
		return doc

	doc = signed()

	def sales_order():
		as_user(MD)
		so = frappe.get_doc("Sales Order", contract_api.make_sales_order(doc.name))
		return (so.customer == customer() and so.dse_contract == doc.name and len(so.items) == 1 and so.items[0].qty == 6.9
			and so.grand_total == doc.dse_total_contract_value and frappe.db.get_value("Contract", doc.name, "dse_sales_order") == so.name)

	check("Sales Order carries customer, quantity, value and a link back to the contract", sales_order)
	blocked("second Sales Order for the same contract", lambda: contract_api.make_sales_order(doc.name))

	def material_request():
		as_user(BUYER)
		mr = frappe.get_doc("Material Request", contract_api.make_material_request(doc.name))
		want = {m.item_code: m.qty for m in doc.dse_materials}
		got = {i.item_code: i.qty for i in mr.items}
		return mr.material_request_type == "Purchase" and want == got and mr.dse_contract == doc.name and mr.docstatus == 0

	check("Material Request has exactly the BOM's materials and quantities", material_request)
	blocked("second Material Request for the same contract", lambda: contract_api.make_material_request(doc.name))

	def recreate_after_delete():
		as_user(MD)
		name = frappe.db.get_value("Contract", doc.name, "dse_material_request")
		frappe.delete_doc("Material Request", name, force=True)
		frappe.db.commit()
		new = contract_api.make_material_request(doc.name)
		return frappe.db.exists("Material Request", new) and frappe.db.get_value("Contract", doc.name, "dse_material_request") == new

	check("after the draft Material Request is deleted, a new one can be created", recreate_after_delete)

	def deductions_net():
		d = signed([{"component": "wall", "work_item": W, "nos": 1, "length": 10, "width": 0.23, "height": 3},
			{"component": "door", "work_item": W, "nos": 1, "length": 1, "width": 0.23, "height": 2.1, "is_deduction": 1}])
		as_user(MD)
		so = frappe.get_doc("Sales Order", contract_api.make_sales_order(d.name))
		return len(so.items) == 1 and abs(so.items[0].qty - (6.9 - 0.483)) < 0.001

	check("Sales Order nets deductions into one line per work item", deductions_net)

	only_norecipe = signed([{"component": "supervision", "work_item": N, "nos": 3}])
	blocked("Material Request when no work item has a recipe (empty BOM)", lambda: (as_user(BUYER), contract_api.make_material_request(only_norecipe.name)))

	def supplier_contract():
		as_user(MD)
		d = frappe.get_doc({"doctype": "Contract", "party_type": "Supplier", "party_name": supplier(), "dse_company": COMPANY,
			"contract_terms": "Supply contract.", "dse_specification": rows}).insert()
		d.submit()
		frappe.db.commit()
		contract_api.make_sales_order(d.name)

	blocked("Sales Order for a contract whose party is a Supplier", supplier_contract)
	blocked("vendor login creating a Material Request", lambda: (as_user(VENDOR), contract_api.make_material_request(doc.name)))
	blocked("vendor login reading a contract", lambda: (as_user(VENDOR), frappe.get_doc("Contract", doc.name).check_permission("read")))
	blocked("drawing row without a file", lambda: new_contract(rows, dse_drawings=[{"title": "Plan", "drawing_no": "A-1"}]))

	def drawing():
		as_user(BUYER)
		f = frappe.get_doc({"doctype": "File", "file_name": "plan-test.txt", "content": "x", "is_private": 1}).insert()
		d = new_contract(rows, dse_drawings=[{"title": "Plan", "drawing_no": "A-1", "revision": "B", "drawing_type": "Structural", "file": f.file_url}])
		return d.dse_drawings[0].file == f.file_url and d.dse_drawings[0].revision == "B"

	check("drawing with number, revision, type and file is stored", drawing)


ACTIONS = ["Submit for MD Approval", "Approve", "Reject", "Revise", "Vendor Accepts", "Vendor Rejects", "Cancel"]
# Which actions each login may take in each state. MD also holds Purchase Manager and Purchase User.
ALLOWED = {
	"Draft": {BUYER: {"Submit for MD Approval"}, MD: {"Submit for MD Approval"}},
	"Pending MD Approval": {BUYER: set(), MD: {"Approve", "Reject"}},
	"Rejected by MD": {BUYER: {"Revise"}, MD: {"Revise"}},
	"Pending Vendor Approval": {BUYER: set(), MD: {"Vendor Accepts", "Vendor Rejects"}},
	"Rejected by Vendor": {BUYER: {"Revise"}, MD: {"Revise"}},
	"Approved": {BUYER: set(), MD: {"Cancel"}},
}


def test_workflow_matrix():
	section("D. Purchase Order approval: every action in every state")
	for state, by_user in ALLOWED.items():
		po = po_in_state(state)
		for user, allowed in by_user.items():
			who = "office" if user == BUYER else "MD"
			for action in ACTIONS:
				def attempt(user=user, action=action, po=po):
					as_user(user)
					if action == "Reject":
						frappe.db.set_value("Purchase Order", po, "dse_md_rejection_reason", "r")
					if action == "Vendor Rejects":
						frappe.db.set_value("Purchase Order", po, "dse_vendor_rejection_reason", "r")
					apply_workflow(frappe.get_doc("Purchase Order", po), action)

				if action in allowed:
					try:
						attempt()
						frappe.db.rollback()
						record(True, f"{state}: {who} may '{action}'")
					except Exception as e:
						frappe.db.rollback()
						frappe.clear_messages()
						record(False, f"{state}: {who} may '{action}'", f"{type(e).__name__}: {str(e)[:120]}")
				else:
					blocked(f"{state}: {who} '{action}'", attempt)


def test_workflow_rules():
	section("E. Purchase Order approval: rules around the two approvals")
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	for state in ("Draft", "Pending MD Approval", "Rejected by MD", "Pending Vendor Approval", "Rejected by Vendor"):
		po = po_in_state(state)
		blocked(f"Purchase Receipt while the order is '{state}'", lambda po=po: receive(po))

	po = po_in_state("Pending MD Approval")
	blocked("MD rejecting without a reason", lambda: act(MD, po, "Reject"))
	blocked("office editing the order while it waits for the MD", lambda: (as_user(BUYER), frappe.get_doc("Purchase Order", po).update({"schedule_date": add_days(nowdate(), 20)}).save()))

	def tamper_state(user, target):
		def run():
			as_user(user)
			doc = frappe.get_doc("Purchase Order", po)
			doc.workflow_state = target
			doc.save()
		return run

	blocked("office setting the state straight to Approved", tamper_state(BUYER, "Approved"))
	blocked("office setting the state straight to Pending Vendor Approval", tamper_state(BUYER, "Pending Vendor Approval"))
	blocked("office submitting a brand-new draft order directly", lambda: (as_user(BUYER), frappe.get_doc("Purchase Order", new_po()).submit()))
	blocked("MD submitting a brand-new draft order directly", lambda: (as_user(MD), frappe.get_doc("Purchase Order", new_po()).submit()))
	waiting = po_in_state("Pending Vendor Approval")
	blocked("office editing the order while it waits for the vendor", lambda: (as_user(BUYER), frappe.get_doc("Purchase Order", waiting).update({"schedule_date": add_days(nowdate(), 20)}).save()))
	check("a Purchase Manager can still correct an order that waits for the vendor", lambda: (as_user(MD), frappe.get_doc("Purchase Order", waiting).update({"schedule_date": add_days(nowdate(), 20)}).save())[1].name)
	blocked("office submitting the order directly, skipping both approvals", lambda: (as_user(BUYER), frappe.get_doc("Purchase Order", po).submit()))
	blocked("MD submitting the order directly, skipping the vendor", lambda: (as_user(MD), frappe.get_doc("Purchase Order", po).submit()))

	def md_stamp():
		doc = act(MD, po, "Approve")
		return doc.workflow_state == "Pending Vendor Approval" and doc.dse_md_decision_by == MD and doc.dse_md_decision_on and doc.docstatus == 0

	check("MD approval is stamped with who and when; order is still not submitted", md_stamp)

	# vendor portal
	blocked("vendor rejecting without a reason", lambda: (as_user(VENDOR), po_api.vendor_decide(po, "reject", "  ")))
	blocked("vendor sending an unknown decision", lambda: (as_user(VENDOR), po_api.vendor_decide(po, "maybe")))
	blocked("a different supplier's login deciding on this order", lambda: (as_user(OTHER_VENDOR), po_api.vendor_decide(po, "accept")))
	blocked("office login deciding through the vendor portal", lambda: (as_user(BUYER), po_api.vendor_decide(po, "accept")))
	blocked("guest deciding through the vendor portal", lambda: (as_user("Guest"), po_api.vendor_decide(po, "accept")))
	check("vendor sees this order in their pending list", lambda: (as_user(VENDOR), po in [o["name"] for o in po_api.pending_orders_for_vendor()])[1])
	check("a different supplier's login does not see it", lambda: (as_user(OTHER_VENDOR), po not in [o["name"] for o in po_api.pending_orders_for_vendor()])[1])
	check("guest sees no pending orders", lambda: (as_user("Guest"), po_api.pending_orders_for_vendor() == [])[1])

	def vendor_reject():
		as_user(VENDOR)
		po_api.vendor_decide(po, "reject", "Cannot supply this month.")
		frappe.db.commit()
		doc = frappe.get_doc("Purchase Order", po)
		return (doc.workflow_state == "Rejected by Vendor" and doc.docstatus == 0 and doc.dse_vendor_decision_by == VENDOR
			and doc.dse_vendor_rejection_reason == "Cannot supply this month.")

	check("vendor rejection records the vendor's login and the reason", vendor_reject)
	blocked("vendor deciding again on an order already rejected", lambda: (as_user(VENDOR), po_api.vendor_decide(po, "accept")))

	def resubmit_clears():
		act(BUYER, po, "Revise")
		doc = act(BUYER, po, "Submit for MD Approval")
		return doc.workflow_state == "Pending MD Approval" and not doc.dse_md_decision_by and not doc.dse_vendor_decision_by

	check("revise and resubmit starts both approvals again with stamps cleared", resubmit_clears)

	def vendor_accept():
		act(MD, po, "Approve")
		as_user(VENDOR)
		po_api.vendor_decide(po, "accept")
		frappe.db.commit()
		doc = frappe.get_doc("Purchase Order", po)
		return doc.workflow_state == "Approved" and doc.docstatus == 1 and doc.dse_vendor_decision_by == VENDOR and not doc.dse_vendor_rejection_reason

	check("vendor acceptance submits the order and records the vendor's login", vendor_accept)
	blocked("vendor deciding on an order already approved", lambda: (as_user(VENDOR), po_api.vendor_decide(po, "reject", "late")))

	for state in ("Draft", "Pending MD Approval"):
		p = po_in_state(state)
		blocked(f"vendor accepting an order that is '{state}' (MD has not approved)", lambda p=p: (as_user(VENDOR), po_api.vendor_decide(p, "accept")))

	def desk_vendor_answer():
		p = po_in_state("Pending Vendor Approval")
		doc = act(MD, p, "Vendor Accepts")
		return doc.workflow_state == "Approved" and doc.docstatus == 1 and doc.dse_vendor_decision_by == MD

	check("a Purchase Manager can record the vendor's acceptance from the desk", desk_vendor_answer)
	blocked("recording a vendor rejection from the desk without a reason", lambda: act(MD, po_in_state("Pending Vendor Approval"), "Vendor Rejects"))

	def cancel():
		p = po_in_state("Approved")
		doc = act(MD, p, "Cancel")
		return doc.workflow_state == "Cancelled" and doc.docstatus == 2

	check("an approved order can be cancelled by a Purchase Manager", cancel)

	def other_supplier_order():
		other = frappe.db.get_value("Supplier", {"supplier_name": "Other Demo Supplier"}, "name")
		p = new_po(supplier_name=other)
		act(BUYER, p, "Submit for MD Approval")
		act(MD, p, "Approve")
		as_user(VENDOR)
		mine = [o["name"] for o in po_api.pending_orders_for_vendor()]
		as_user(OTHER_VENDOR)
		theirs = [o["name"] for o in po_api.pending_orders_for_vendor()]
		po_api.vendor_decide(p, "accept")
		frappe.db.commit()
		return p not in mine and p in theirs and state_of(p) == "Approved"

	check("orders go only to their own supplier's login, who can accept them", other_supplier_order)


def test_receipt_and_billing():
	section("F. Receipt and billing")

	def partial_then_full():
		po = po_in_state("Approved", qty=100)
		receive(po, qty=40)
		first = flt(frappe.db.get_value("Purchase Order", po, "per_received"))
		receive(po)
		second = flt(frappe.db.get_value("Purchase Order", po, "per_received"))
		return first == 40 and second == 100

	check("partial receipt (40 of 100) then the rest: order goes 40% -> 100% received", partial_then_full)

	def over_receipt():
		po = po_in_state("Approved", qty=100)
		receive(po, qty=500)

	blocked("receiving far more than was ordered", over_receipt)

	def stock_moves():
		warehouse = frappe.db.get_value("Warehouse", {"company": COMPANY, "warehouse_name": "Stores"}, "name")
		before = flt(frappe.db.get_value("Bin", {"item_code": "MAT-BRICK", "warehouse": warehouse}, "actual_qty"))
		po = po_in_state("Approved", qty=250)
		receive(po)
		after = flt(frappe.db.get_value("Bin", {"item_code": "MAT-BRICK", "warehouse": warehouse}, "actual_qty"))
		return after - before == 250

	check("a receipt adds exactly the received quantity to stock", stock_moves)
	blocked("office (no stock manager role issue aside) receiving against a cancelled order", lambda: receive(act(MD, po_in_state("Approved"), "Cancel").name))

	def bill_and_pay():
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		doc = new_contract([{"component": "wall", "work_item": "WRK-BRICK230", "nos": 1, "length": 10, "width": 0.23, "height": 3}])
		as_user(MD)
		doc = frappe.get_doc("Contract", doc.name)
		doc.submit()
		so = frappe.get_doc("Sales Order", contract_api.make_sales_order(doc.name))
		so.submit()
		si = make_sales_invoice(so.name)
		si.insert()
		si.submit()
		frappe.db.commit()
		billed = flt(frappe.db.get_value("Sales Order", so.name, "per_billed"))
		pe = get_payment_entry("Sales Invoice", si.name)
		pe.reference_no = "TEST-PAY"
		pe.reference_date = nowdate()
		pe.insert()
		pe.submit()
		frappe.db.commit()
		return billed == 100 and si.grand_total == doc.dse_total_contract_value and flt(frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount")) == 0

	check("contract -> Sales Order -> Sales Invoice -> Payment Entry: fully billed and paid", bill_and_pay)


def test_ai_and_setup():
	section("G. AI draft guards and installation")
	from dse.api import ai

	as_user("Administrator")
	settings = frappe.get_doc("DSE Settings")
	was = settings.enable_ai
	settings.enable_ai = 0
	settings.save()
	frappe.db.commit()
	frappe.clear_cache(doctype="DSE Settings")
	blocked("AI draft while it is switched off", lambda: (as_user(BUYER), ai.draft_specification("Build a wall 6 m long.")))
	blocked("AI draft with an empty scope", lambda: (as_user(BUYER), ai.draft_specification("   ")))
	blocked("AI draft by the vendor login", lambda: (as_user(VENDOR), ai.draft_specification("Build a wall.")))
	as_user("Administrator")
	settings = frappe.get_doc("DSE Settings")
	settings.enable_ai = 1
	settings.ai_api_key = ""
	settings.save()
	frappe.db.commit()
	frappe.clear_cache(doctype="DSE Settings")
	blocked("AI draft switched on but with no API key", lambda: (as_user(BUYER), ai.draft_specification("Build a wall 6 m long.")))
	as_user("Administrator")
	settings = frappe.get_doc("DSE Settings")
	settings.enable_ai = was
	settings.save()
	frappe.db.commit()

	def catalogue():
		codes = {c["work_item"] for c in ai.work_item_catalogue()}
		return {"WRK-BRICK230", "WRK-PCC148", "WRK-RCCM20", "WRK-PLAST12"} <= codes and "WRK-NORECIPE" not in codes and not any(c.startswith("MAT-") for c in codes)

	check("the AI may only choose work items that have a recipe (never raw materials)", catalogue)

	def idempotent():
		def counts():
			return (frappe.db.count("Custom Field", {"fieldname": ["like", "dse_%"]}), frappe.db.count("Workflow Transition", {"parent": install.WORKFLOW_NAME}),
				frappe.db.count("Workflow Document State", {"parent": install.WORKFLOW_NAME}), frappe.db.count("Workspace", {"module": "Construction"}))
		before = counts()
		install.apply_all()
		install.apply_all()
		frappe.db.commit()
		return before == counts() and before[1] == len(install.PO_TRANSITIONS) and before[2] == len(install.PO_STATES)

	check("re-applying the setup twice changes nothing (safe on every migrate)", idempotent)
	from frappe.apps import get_default_path

	from dse.api.permission import has_app_permission

	check("the Construction app is offered to staff", lambda: (as_user(MD), has_app_permission())[1] and (as_user(BUYER), has_app_permission())[1])
	check("the Construction app is not offered to a vendor or a guest", lambda: not (as_user(VENDOR), has_app_permission())[1] and not (as_user("Guest"), has_app_permission())[1])
	check("a vendor is never sent to a desk page after login", lambda: (as_user(VENDOR), not str(get_default_path() or "").startswith("/desk"))[1])
	check("a vendor's home page is their approvals page", lambda: (as_user(VENDOR), frappe.website.utils.get_home_page())[1] == "vendor-approvals")
	check("Administrator and staff are not sent to the vendor page", lambda: all((as_user(u), frappe.website.utils.get_home_page())[1] != "vendor-approvals" for u in ("Administrator", MD, BUYER)))
	as_user("Administrator")
	check("the approval workflow is active on Purchase Order", lambda: frappe.db.get_value("Workflow", {"document_type": "Purchase Order", "is_active": 1}, "name") == install.WORKFLOW_NAME)
	check("module 'Construction' owns the custom doctypes", lambda: set(frappe.get_all("DocType", filters={"module": "Construction"}, pluck="name")) == {"DSE Specification Item", "DSE Drawing", "DSE Material Line", "DSE Settings"})

	def menu():
		links = set(frappe.get_all("Sidebar Item", filters={"parent": "Construction", "type": "Link"}, pluck="link_to"))
		need = {"Customer", "Project", "Contract", "BOM", "Sales Order", "Material Request", "Purchase Order", "Purchase Receipt", "Sales Invoice", "Payment Entry", "Supplier", "Item"}
		return need <= links

	check("the Construction menu lists every doctype of the flow", menu)
	check("the old 'DSE Construction' module is gone", lambda: not frappe.db.exists("Module Def", "DSE Construction"))


def test_project_customer():
	"""A contract's project must belong to the same customer."""
	section("Project and customer")
	W = "WRK-BRICK230"
	row = [{"component": "Wall", "work_item": W, "nos": 4, "length": 6, "width": 0.23, "height": 3}]
	as_user("Administrator")
	other = frappe.db.get_value("Customer", {"customer_name": "DSE Test Other Customer"}, "name") or frappe.get_doc(
		{"doctype": "Customer", "customer_name": "DSE Test Other Customer", "customer_type": "Individual"}).insert().name

	def project(label, cust):
		return frappe.get_doc({"doctype": "Project", "project_name": f"{label} {frappe.generate_hash(length=6)}",
			"company": COMPANY, "customer": cust}).insert().name

	theirs, mine, open_one = project("DSE other", other), project("DSE mine", customer()), project("DSE open", None)
	frappe.db.commit()

	def message():
		try:
			new_contract(row, dse_project=theirs)
		except frappe.ValidationError as e:
			frappe.db.rollback()
			frappe.clear_messages()
			return "belongs to customer" in str(e) and "DSE Test Other Customer" in str(e)
		return False

	check("another customer's project is refused on the contract, naming whose it is", message)
	check("the customer's own project is accepted", lambda: new_contract(row, dse_project=mine).dse_project == mine)
	check("a project with no customer is accepted", lambda: new_contract(row, dse_project=open_one).dse_project == open_one)

	# A contract signed before this check existed: wrong project already on it.
	doc = new_contract(row, user=MD)
	doc.submit()
	frappe.db.set_value("Contract", doc.name, "dse_project", theirs)
	frappe.db.commit()
	blocked("Sales Order from a signed contract with another customer's project", lambda: (as_user(BUYER), contract_api.make_sales_order(doc.name)))

	def correct(value):
		as_user(MD)
		d = frappe.get_doc("Contract", doc.name)
		d.dse_project = value
		d.save()
		return d

	blocked("swapping it for a different wrong project on the signed contract", lambda: correct(project("DSE other", other)))
	check("the project can be corrected on the signed contract", lambda: correct(mine).dse_project == mine)

	def order():
		as_user(BUYER)
		so = frappe.get_doc("Sales Order", contract_api.make_sales_order(doc.name))
		return so.project == mine and so.customer == customer()

	check("the Sales Order is then created on the right project", order)
	blocked("changing the project after the Sales Order exists", lambda: correct(open_one))


def run():
	results.clear()
	setup_extras()
	for test in (test_quantities, test_live_form, test_bom, test_contract_documents, test_project_customer, test_workflow_matrix, test_workflow_rules, test_receipt_and_billing, test_ai_and_setup):
		try:
			test()
		except Exception:
			frappe.db.rollback()
			record(False, f"{test.__name__} crashed", traceback.format_exc().strip().splitlines()[-1][:200])
			traceback.print_exc()
	as_user("Administrator")
	failed = [r for r in results if r[0] == "FAIL"]
	print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed, {len(results)} checks")
	for _status, name, detail in failed:
		print(f"  FAIL {name}  [{detail}]")
	return {"passed": len(results) - len(failed), "failed": len(failed)}


def make_ui_fixtures():
	"""Orders parked in the two waiting states, for clicking through the approvals by hand."""
	setup_extras()
	out = {"pending_md": po_in_state("Pending MD Approval"), "pending_md_2": po_in_state("Pending MD Approval"),
		"pending_vendor": po_in_state("Pending Vendor Approval"), "pending_vendor_2": po_in_state("Pending Vendor Approval")}
	as_user("Administrator")
	return out
