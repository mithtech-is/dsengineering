"""Demo data that shows the whole flow, with documents parked at every stage.

  bench --site <site> execute dse.setup.demo.seed_demo_flow

Run it after `seed_masters` and `make_demo_parties_to_file` (it calls both if needed). It is
safe to run twice: the second run sees the first demo project and does nothing.

What it creates:
  * 3 customers, 3 suppliers, 3 projects
  * Contract 1  finished job: signed, Sales Order, Material Request, Purchase Order approved
                by MD and vendor, goods received, invoice raised and paid
  * Contract 2  job in progress: signed, with purchase orders waiting for the MD, waiting for
                the vendor, approved, rejected by the MD and rejected by the vendor
  * Contract 3  a draft with specification and draft bill of materials, ready to be signed
  * a few earlier approved purchase orders, so the monthly graphs have history
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, add_months, flt, get_first_day, nowdate

from dse.api import contract as contract_api
from dse.api import purchase_order as po_api
from dse.api.dashboard import clear_all as refresh_charts

MD, OFFICE, VENDOR = "md@dse.localhost", "purchase@dse.localhost", "vendor@dse.localhost"

PROJECT_1 = "Residence at Plot 12"
PROJECT_2 = "Sunrise Apartments Block A"
PROJECT_3 = "Kumar Villa Compound Wall"

CUSTOMERS = [
	("Demo Customer (Residence)", "Individual"),
	("Sunrise Developers Pvt Ltd", "Company"),
	("Mr. Arun Kumar", "Individual"),
]
# The first supplier is the one the demo vendor login belongs to.
SUPPLIER_VENDOR = "Demo Building Supplies"
SUPPLIER_CEMENT = "Shree Cement Traders"
SUPPLIER_STEEL = "National Steel & Aggregates"

PLAN_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 420" font-family="Arial" font-size="13">
<rect width="640" height="420" fill="#fff"/><rect x="60" y="60" width="520" height="280" fill="none" stroke="#222" stroke-width="8"/>
<line x1="320" y1="60" x2="320" y2="340" stroke="#222" stroke-width="5"/><rect x="200" y="333" width="70" height="14" fill="#fff"/>
<text x="150" y="205">Living 6.0 x 4.5</text><text x="400" y="205">Bedroom 6.0 x 4.5</text>
<text x="60" y="40" font-size="16" font-weight="bold">{title}</text><text x="60" y="385">Demo drawing. All dimensions in metres. Wall thickness 230 mm.</text>
<text x="212" y="365">Door 1.0 x 2.1</text></svg>"""


# ---------------------------------------------------------------- helpers


def _as(user):
	frappe.set_user(user)


def _company():
	return frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value("Company", {}, "name")


def _warehouse():
	return frappe.db.get_single_value("DSE Settings", "default_warehouse") or frappe.db.get_value(
		"Warehouse", {"company": _company(), "is_group": 0}, "name"
	)


def _customer(name, kind):
	existing = frappe.db.get_value("Customer", {"customer_name": name}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": name,
				"customer_type": kind,
				"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name"),
				"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name"),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _supplier(name):
	existing = frappe.db.get_value("Supplier", {"supplier_name": name}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": name,
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}, "name"),
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _project(name, customer):
	return frappe.get_doc({"doctype": "Project", "project_name": name, "company": _company(), "customer": customer}).insert().name


def _drawing(title, number):
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{number}-{frappe.scrub(title)}.svg",
			"content": PLAN_SVG.format(title=f"{number}  {title}"),
			"is_private": 1,
		}
	).insert(ignore_permissions=True)
	return {"drawing_no": number, "title": title, "drawing_type": "Plan", "revision": "A", "file": file.file_url}


def _contract(customer, project, address, scope, rows, drawings, days=120):
	return frappe.get_doc(
		{
			"doctype": "Contract",
			"party_type": "Customer",
			"party_name": customer,
			"dse_company": _company(),
			"dse_project": project,
			"dse_site_address": address,
			"dse_scope": scope,
			"start_date": nowdate(),
			"end_date": add_days(nowdate(), days),
			"contract_terms": "Construction as per the attached specification and drawings. Payment as per stage completion.",
			"dse_specification": rows,
			"dse_drawings": drawings,
		}
	).insert()


def _sign(contract):
	"""MD submits the contract, then the Sales Order and Material Request are raised."""
	_as(MD)
	doc = frappe.get_doc("Contract", contract.name)
	doc.submit()
	so = frappe.get_doc("Sales Order", contract_api.make_sales_order(doc.name))
	so.submit()
	_as(OFFICE)
	mr = frappe.get_doc("Material Request", contract_api.make_material_request(doc.name))
	mr.submit()
	frappe.db.commit()
	return doc, so, mr


def _po_from_request(mr, supplier, items):
	"""A draft Purchase Order for some of the Material Request's materials."""
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order

	_as(OFFICE)
	po = make_purchase_order(mr.name)
	po.items = [row for row in po.items if row.item_code in items]
	po.supplier = supplier
	po.schedule_date = add_days(nowdate(), 7)
	for row in po.items:
		row.schedule_date = po.schedule_date
	po.insert()
	frappe.db.commit()
	return po.name


def _po(supplier, lines, project=None, date=None):
	"""A standalone draft Purchase Order: lines are (item, qty)."""
	_as(OFFICE)
	date = date or nowdate()
	po = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": supplier,
			"company": _company(),
			"transaction_date": date,
			"schedule_date": add_days(date, 7),
			"project": project,
			"items": [
				{"item_code": item, "qty": qty, "schedule_date": add_days(date, 7), "warehouse": _warehouse(), "project": project}
				for item, qty in lines
			],
		}
	)
	po.insert()
	frappe.db.commit()
	return po.name


def _act(user, po, action):
	_as(user)
	apply_workflow(frappe.get_doc("Purchase Order", po), action)
	frappe.db.commit()


def _send(po):
	_act(OFFICE, po, "Submit for MD Approval")


def _md_approve(po):
	_act(MD, po, "Approve")


def _md_reject(po, reason):
	_as(MD)
	frappe.db.set_value("Purchase Order", po, "dse_md_rejection_reason", reason)
	_act(MD, po, "Reject")


def _vendor(po, decision, reason=None):
	"""The vendor answers on the portal if they have a login; otherwise purchasing records it."""
	supplier = frappe.db.get_value("Purchase Order", po, "supplier")
	_as(VENDOR)
	if supplier in po_api.suppliers_of_user():
		po_api.vendor_decide(po, decision, reason)
		frappe.db.commit()
		return
	_as(MD)
	if decision == "reject":
		frappe.db.set_value("Purchase Order", po, "dse_vendor_rejection_reason", reason)
	_act(MD, po, "Vendor Accepts" if decision == "accept" else "Vendor Rejects")


def _approve_fully(po):
	_send(po)
	_md_approve(po)
	_vendor(po, "accept")


def _receive(po):
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	_as(MD)
	pr = make_purchase_receipt(po)
	pr.insert()
	pr.submit()
	frappe.db.commit()
	return pr.name


# ---------------------------------------------------------------- the demo


@frappe.whitelist()
def seed_demo_flow():
	frappe.only_for("System Manager")
	if frappe.db.exists("Project", {"project_name": PROJECT_1}):
		return "Demo flow data is already on this site; nothing was added."

	from dse.setup import company as setup

	frappe.set_user("Administrator")
	if not frappe.db.exists("Item", "WRK-BRICK230"):
		setup.seed_masters()
	if not frappe.db.exists("User", MD):
		setup.make_demo_parties()

	customers = [_customer(name, kind) for name, kind in CUSTOMERS]
	vendor_supplier = _supplier(SUPPLIER_VENDOR)
	cement_supplier = _supplier(SUPPLIER_CEMENT)
	steel_supplier = _supplier(SUPPLIER_STEEL)
	frappe.db.commit()
	summary = {}

	# ---- earlier approved orders, so the monthly graphs are not a single bar
	this_month = get_first_day(nowdate())
	for months_back, supplier, lines, received in [
		(3, cement_supplier, [("MAT-CEMENT", 120)], True),
		(2, vendor_supplier, [("MAT-BRICK", 6000), ("MAT-SAND", 12)], True),
		(2, steel_supplier, [("MAT-STEEL", 900)], True),
		(1, cement_supplier, [("MAT-CEMENT", 200)], True),
		(1, steel_supplier, [("MAT-AGG20", 18), ("MAT-STEEL", 400)], False),
	]:
		po = _po(supplier, lines, date=add_days(add_months(this_month, -months_back), 9))
		_approve_fully(po)
		if received:
			_receive(po)

	# ---- Contract 1: a finished job, every step done
	_as(OFFICE)
	project = _project(PROJECT_1, customers[0])
	contract = _contract(
		customers[0], project, "Plot 12, Demo Layout, Chennai",
		"Single-storey residence: four brick walls 6 m long, 3 m high, 230 mm thick with one door opening, "
		"a PCC bed 10 m x 8 m x 100 mm, and 12 mm plaster on both faces of two walls.",
		[
			{"component": "Perimeter walls", "work_item": "WRK-BRICK230", "nos": 4, "length": 6, "width": 0.23, "height": 3},
			{"component": "Door opening", "work_item": "WRK-BRICK230", "nos": 1, "length": 1.0, "width": 0.23, "height": 2.1, "is_deduction": 1},
			{"component": "PCC bed", "work_item": "WRK-PCC148", "nos": 1, "length": 10, "width": 8, "height": 0.1},
			{"component": "Wall plaster", "work_item": "WRK-PLAST12", "nos": 4, "length": 6, "height": 3},
		],
		[_drawing("Ground floor plan", "A-101")],
	)
	contract, so, mr = _sign(contract)
	po = _po_from_request(mr, vendor_supplier, {m.item_code for m in contract.dse_materials})
	_approve_fully(po)
	receipt = _receive(po)

	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

	_as(MD)
	invoice = make_sales_invoice(so.name)
	invoice.insert()
	invoice.submit()
	payment = get_payment_entry("Sales Invoice", invoice.name)
	payment.reference_no = "DEMO-NEFT-001"
	payment.reference_date = nowdate()
	payment.insert()
	payment.submit()
	frappe.db.set_value("Contract", contract.name, "dse_signed_on", add_days(add_months(this_month, -1), 4))
	frappe.db.commit()
	summary["1. Finished job"] = dict(
		contract=contract.name, sales_order=so.name, material_request=mr.name, purchase_order=po,
		purchase_receipt=receipt, sales_invoice=invoice.name, payment=payment.name,
	)

	# ---- Contract 2: a job in progress, with orders at every approval stage
	_as(OFFICE)
	project = _project(PROJECT_2, customers[1])
	contract = _contract(
		customers[1], project, "Survey No. 44, OMR, Chennai",
		"Block A ground floor: RCC slab 20 m x 12 m x 150 mm, brick walls 60 m run, 3 m high, 230 mm thick "
		"with eight door openings, PCC bed 20 m x 12 m x 100 mm, plaster on both faces of all walls.",
		[
			{"component": "Ground floor slab", "work_item": "WRK-RCCM20", "nos": 1, "length": 20, "width": 12, "height": 0.15},
			{"component": "Brick walls", "work_item": "WRK-BRICK230", "nos": 1, "length": 60, "width": 0.23, "height": 3},
			{"component": "Door openings", "work_item": "WRK-BRICK230", "nos": 8, "length": 1.0, "width": 0.23, "height": 2.1, "is_deduction": 1},
			{"component": "PCC bed", "work_item": "WRK-PCC148", "nos": 1, "length": 20, "width": 12, "height": 0.1},
			{"component": "Wall plaster", "work_item": "WRK-PLAST12", "nos": 2, "length": 60, "height": 3},
		],
		[_drawing("Block A ground floor plan", "A-201"), _drawing("Block A slab layout", "S-201")],
		days=240,
	)
	contract, so, mr = _sign(contract)

	waiting_vendor = _po_from_request(mr, vendor_supplier, {"MAT-BRICK", "MAT-SAND"})
	_send(waiting_vendor)
	_md_approve(waiting_vendor)

	waiting_md = _po_from_request(mr, cement_supplier, {"MAT-CEMENT"})
	_send(waiting_md)

	approved = _po_from_request(mr, steel_supplier, {"MAT-STEEL", "MAT-AGG20"})
	_approve_fully(approved)

	waiting_md_2 = _po(steel_supplier, [("MAT-STEEL", 250)], project)
	_send(waiting_md_2)

	waiting_vendor_2 = _po(vendor_supplier, [("MAT-BRICK", 2500)], project)
	_send(waiting_vendor_2)
	_md_approve(waiting_vendor_2)

	rejected_md = _po(cement_supplier, [("MAT-CEMENT", 80)], project)
	_send(rejected_md)
	_md_reject(rejected_md, "Rate is above the agreed price of Rs 410 per bag. Renegotiate and resubmit.")

	rejected_vendor = _po(vendor_supplier, [("MAT-SAND", 15)], project)
	_send(rejected_vendor)
	_md_approve(rejected_vendor)
	_vendor(rejected_vendor, "reject", "River sand is out of stock until the 20th. Can supply M-sand instead.")

	draft = _po(steel_supplier, [("MAT-AGG20", 10)], project)
	summary["2. Job in progress"] = dict(
		contract=contract.name, sales_order=so.name, material_request=mr.name, waiting_for_md=[waiting_md, waiting_md_2],
		waiting_for_vendor=[waiting_vendor, waiting_vendor_2], approved_to_receive=approved, rejected_by_md=rejected_md,
		rejected_by_vendor=rejected_vendor, draft=draft,
	)

	# ---- Contract 3: a draft, ready for someone to walk through signing and buying
	_as(OFFICE)
	project = _project(PROJECT_3, customers[2])
	contract = _contract(
		customers[2], project, "No. 7, Lake View Road, Coimbatore",
		"Compound wall 40 m long, 1.8 m high, 230 mm thick on a PCC footing 40 m x 0.6 m x 0.15 m, "
		"with one gate opening 3 m wide, plastered on both faces.",
		[
			{"component": "Compound wall", "work_item": "WRK-BRICK230", "nos": 1, "length": 40, "width": 0.23, "height": 1.8},
			{"component": "Gate opening", "work_item": "WRK-BRICK230", "nos": 1, "length": 3, "width": 0.23, "height": 1.8, "is_deduction": 1},
			{"component": "PCC footing", "work_item": "WRK-PCC148", "nos": 1, "length": 40, "width": 0.6, "height": 0.15},
			{"component": "Wall plaster", "work_item": "WRK-PLAST12", "nos": 2, "length": 37, "height": 1.8},
		],
		[_drawing("Compound wall layout", "A-301")],
		days=45,
	)
	frappe.db.commit()
	summary["3. Draft to try"] = dict(contract=contract.name, project=project, total=flt(contract.dse_total_contract_value))

	frappe.set_user("Administrator")
	refresh_charts()
	frappe.db.commit()
	return summary


REFERENCE_PROJECT = "Green Valley Villa (reference)"
REFERENCE_CUSTOMER = "Mrs. Lakshmi Narayan"

# The job in docs/CLIENT-DEMO-GUIDE.md. Keep these lines identical to the guide.
REFERENCE_SPEC = [
	{"component": "Foundation PCC bed", "work_item": "WRK-PCC148", "nos": 1, "length": 12, "width": 9, "height": 0.1},
	{"component": "External walls", "work_item": "WRK-BRICK230", "nos": 1, "length": 42, "width": 0.23, "height": 3},
	{"component": "Door openings", "work_item": "WRK-BRICK230", "nos": 3, "length": 1, "width": 0.23, "height": 2.1, "is_deduction": 1},
	{"component": "Window openings", "work_item": "WRK-BRICK230", "nos": 4, "length": 1.2, "width": 0.23, "height": 1.2, "is_deduction": 1},
	{"component": "Roof slab", "work_item": "WRK-RCCM20", "nos": 1, "length": 12, "width": 9, "height": 0.125},
	{"component": "Wall plaster", "work_item": "WRK-PLAST12", "nos": 2, "length": 42, "height": 3},
]


@frappe.whitelist()
def seed_reference_job():
	"""The finished example for the client demo guide: the same villa the guide builds, done
	end to end for a different customer, so the presenter can compare figures and screens.

	It goes through every step, including an MD rejection that is revised and approved, so the
	Approvals tab and the activity trail on the purchase order have something to show.
	"""
	frappe.only_for("System Manager")
	if frappe.db.exists("Project", {"project_name": REFERENCE_PROJECT}):
		return "The reference job is already on this site; nothing was added."

	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

	from dse.setup import company as setup

	frappe.set_user("Administrator")
	if not frappe.db.exists("Item", "WRK-BRICK230"):
		setup.seed_masters()
	if not frappe.db.exists("User", MD):
		setup.make_demo_parties()
	customer = _customer(REFERENCE_CUSTOMER, "Individual")
	supplier = _supplier(SUPPLIER_VENDOR)
	frappe.db.commit()

	_as(OFFICE)
	project = _project(REFERENCE_PROJECT, customer)
	contract = _contract(
		customer, project, "Plot 28, Green Valley Layout, Coimbatore",
		"Ground floor villa 12 m x 9 m: PCC bed 100 mm, external brick walls 42 m run, 3 m high, 230 mm thick "
		"with 3 doors and 4 windows, RCC roof slab 125 mm, plaster on both faces of the walls.",
		[dict(row) for row in REFERENCE_SPEC],
		[_drawing("Ground floor plan", "A-401")],
		days=150,
	)
	contract, so, mr = _sign(contract)

	po = _po_from_request(mr, supplier, {m.item_code for m in contract.dse_materials})
	_send(po)
	_md_reject(po, "Cement rate is above the agreed Rs 410 per bag. Renegotiate and resubmit.")
	_act(OFFICE, po, "Revise")
	_send(po)
	_md_approve(po)
	_vendor(po, "accept")
	receipt = _receive(po)

	_as(MD)
	invoice = make_sales_invoice(so.name)
	invoice.insert()
	invoice.submit()
	payment = get_payment_entry("Sales Invoice", invoice.name)
	payment.reference_no = "NEFT-GVV-REF"
	payment.reference_date = nowdate()
	payment.insert()
	payment.submit()
	frappe.db.commit()

	frappe.set_user("Administrator")
	refresh_charts()
	frappe.db.commit()
	return dict(
		contract=contract.name, contract_value=flt(contract.dse_total_contract_value),
		material_cost=flt(contract.dse_total_material_cost), sales_order=so.name, material_request=mr.name,
		purchase_order=po, purchase_order_total=flt(frappe.db.get_value("Purchase Order", po, "grand_total")),
		purchase_receipt=receipt, sales_invoice=invoice.name, payment=payment.name,
	)


def refresh_boms():
	"""Recalculate the bill of materials on every contract, signed ones included.

	Only for demo sites, after a change to how the bill of materials is worked out: a signed
	contract's bill of materials is normally frozen.
	"""
	frappe.only_for("System Manager")
	done = 0
	for name in frappe.get_all("Contract", filters={"docstatus": ["<", 2]}, pluck="name"):
		doc = frappe.get_doc("Contract", name)
		if not doc.get("dse_specification"):
			continue
		contract_api.calculate_bom(doc, status=doc.dse_bom_status or "Draft")
		for row in doc.dse_materials:
			row.db_insert() if not frappe.db.exists("DSE Material Line", row.name) else row.db_update()
		frappe.db.delete("DSE Material Line", {"parent": name, "name": ["not in", [r.name for r in doc.dse_materials]]})
		doc.db_set("dse_total_material_cost", doc.dse_total_material_cost, update_modified=False)
		done += 1
	refresh_charts()
	frappe.db.commit()
	return f"{done} contracts recalculated"
