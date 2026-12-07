"""Contract: site specification, bill of materials and the documents created from it.

Flow steps covered here:
  2. Site specification  - dimensions per component (Nos x L x W x H)
  3. Draft BOM           - recalculated on every save while the contract is a draft
  5. Final BOM           - frozen when the contract is submitted
  4. Sales Order         - created from the specification
  6. Material Request    - created from the final BOM
"""

import math

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, now_datetime, nowdate

DIMENSIONS = ("length", "width", "height")
# Units that are only bought whole, so the quantity to buy is rounded up.
WHOLE_UNITS = {"Nos", "Bag"}
# The largest amount or quantity a field can store (12 digits before the decimal point).
# Anything bigger is a typing slip, and without this check saving fails with a database error.
MAX_VALUE = 999_999_999_999


# ---------------------------------------------------------------- doc events


def validate(doc, method=None):
	"""Runs on every save of a Contract."""
	check_project(doc)
	if not doc.get("dse_specification"):
		return
	if not doc.get("dse_company"):
		doc.dse_company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
			"Global Defaults", "default_company"
		)
	calculate_specification(doc)
	calculate_bom(doc, status="Draft")
	check_size(doc)


def check_project(doc, method=None):
	"""The contract's project must be the same customer's (or have no customer).

	ERPNext refuses a Sales Order whose project belongs to someone else, so say so here,
	where the project is chosen, instead of several steps later.
	"""
	if doc.party_type != "Customer" or not doc.get("dse_project"):
		return
	owner = frappe.db.get_value("Project", doc.dse_project, "customer")
	if owner and owner != doc.party_name:
		frappe.throw(
			_(
				"Project {0} belongs to customer {1}, not {2}. Choose one of {2}'s projects in the "
				"Project field, or create a new project for {2} and choose that."
			).format(frappe.bold(doc.dse_project), frappe.bold(owner), frappe.bold(doc.party_name)),
			title=_("Project is for another customer"),
		)


def before_update_after_submit(doc, method=None):
	"""A signed contract's project may be corrected until documents have been made from it."""
	before = doc.get_doc_before_save()
	if before and before.get("dse_project") != doc.get("dse_project"):
		for field, label in (("dse_sales_order", "Sales Order"), ("dse_material_request", "Material Request")):
			linked = doc.get(field)
			if linked and frappe.db.exists(label, {"name": linked, "docstatus": ["<", 2]}):
				frappe.throw(
					_("The project cannot be changed: {0} {1} was already created from this contract.").format(
						_(label), linked
					)
				)
	check_project(doc)


def before_submit(doc, method=None):
	"""Submitting is signing: it marks the contract signed and freezes the bill of materials."""
	doc.dse_signed_on = nowdate()
	mark_signed(doc)
	if not doc.get("dse_specification"):
		return
	calculate_specification(doc)
	calculate_bom(doc, status="Final")


def mark_signed(doc):
	"""In this flow the MD submits a contract once the customer has agreed to it, so a
	submitted contract is a signed one. Without this ERPNext keeps showing it as Unsigned."""
	if not doc.is_signed:
		doc.is_signed = 1
		doc.signee = doc.signee or doc.party_full_name or doc.party_name
		doc.signed_on = doc.signed_on or now_datetime()
	doc.update_contract_status()


# ---------------------------------------------------------------- calculation


def row_quantity(row) -> float:
	"""Nos x every dimension that is filled in. Deductions come out negative.

	Nos defaults to 1 on a new line; a line with Nos 0 counts for nothing.
	"""
	qty = flt(row.nos)
	for dim in DIMENSIONS:
		value = flt(row.get(dim))
		if value:
			qty *= value
	if row.is_deduction:
		qty = -abs(qty)
	return flt(qty, 3)


def too_large(doc) -> str | None:
	"""A plain explanation if any figure is too big to store, naming the line to look at."""
	rows = doc.get("dse_specification") or []
	if not rows:
		return None
	total = sum(flt(r.amount) for r in rows)
	material_cost = flt(doc.get("dse_total_material_cost"))
	material_qty = max((flt(m.qty) for m in doc.get("dse_materials") or []), default=0)
	worst = max(rows, key=lambda r: abs(flt(r.amount)))
	if max(abs(total), material_cost, material_qty, abs(flt(worst.quantity)), abs(flt(worst.amount))) <= MAX_VALUE:
		return None
	parts = [frappe.format(flt(worst.nos), {"fieldtype": "Float"})]
	parts += [frappe.format(flt(worst.get(d)), {"fieldtype": "Float"}) for d in DIMENSIONS if flt(worst.get(d))]
	return _(
		"The figures are too large to save. Row {0} ({1}) works out to {2} = {3} {4}, "
		"which at {5} per {4} is {6}. Check Nos and the dimensions on that row: dimensions are in metres, "
		"and Nos is the number of identical components."
	).format(
		worst.idx,
		worst.component or worst.work_item,
		" x ".join(parts),
		frappe.format(flt(worst.quantity), {"fieldtype": "Float"}),
		worst.uom or "",
		frappe.format(flt(worst.rate), {"fieldtype": "Currency"}),
		frappe.format(flt(worst.amount), {"fieldtype": "Currency"}),
	)


def check_size(doc):
	message = too_large(doc)
	if message:
		frappe.throw(message, title=_("Quantities too large"))


def calculate_specification(doc):
	total = 0.0
	for row in doc.dse_specification:
		if flt(row.nos) < 0 or any(flt(row.get(d)) < 0 for d in DIMENSIONS):
			frappe.throw(
				_("Row {0}: Nos and dimensions cannot be negative. Tick Deduction to subtract an opening.").format(row.idx)
			)
		if not row.uom:
			row.uom = frappe.db.get_value("Item", row.work_item, "stock_uom")
		row.quantity = row_quantity(row)
		if not flt(row.rate):
			row.rate = get_selling_rate(row.work_item)
		row.amount = flt(row.quantity * flt(row.rate), 2)
		total += row.amount
	doc.dse_total_contract_value = flt(total, 2)


def get_selling_rate(item_code) -> float:
	rate = frappe.db.get_value("Item Price", {"item_code": item_code, "selling": 1}, "price_list_rate")
	return flt(rate) or flt(frappe.db.get_value("Item", item_code, "standard_rate"))


def get_recipe(item_code):
	"""The default, submitted BOM of a work item, or None."""
	bom = frappe.db.get_value("Item", item_code, "default_bom")
	if bom and frappe.db.get_value("BOM", bom, "docstatus") == 1:
		return bom
	return frappe.db.get_value(
		"BOM", {"item": item_code, "docstatus": 1, "is_active": 1}, "name", order_by="is_default desc, creation desc"
	)


def calculate_bom(doc, status="Draft"):
	"""Explode every specification line through its work item's BOM and total per material.

	material net qty = work quantity x (BOM item qty / BOM quantity)
	qty to buy       = net qty x (1 + waste %), rounded up for whole-number units
	"""
	totals: dict[str, dict] = {}
	missing: list[str] = []
	recipe_cache: dict[str, tuple] = {}

	for row in doc.dse_specification:
		if row.work_item not in recipe_cache:
			bom = get_recipe(row.work_item)
			if bom:
				bom_qty = flt(frappe.db.get_value("BOM", bom, "quantity")) or 1.0
				bom_items = frappe.get_all(
					"BOM Item",
					filters={"parent": bom, "parenttype": "BOM"},
					fields=["item_code", "item_name", "stock_qty", "stock_uom", "base_rate", "dse_waste_percent"],
					order_by="idx",
				)
			else:
				bom_qty, bom_items = 1.0, []
			recipe_cache[row.work_item] = (bom, bom_qty, bom_items)
		bom, bom_qty, bom_items = recipe_cache[row.work_item]
		if not bom:
			if row.work_item not in missing:
				missing.append(row.work_item)
			continue
		for item in bom_items:
			net = flt(row.quantity) * flt(item.stock_qty) / bom_qty
			line = totals.setdefault(
				item.item_code,
				dict(item_name=item.item_name, uom=item.stock_uom, net=0.0, waste=0.0, rate=flt(item.base_rate), used_in=[]),
			)
			line["net"] += net
			line["waste"] += net * flt(item.dse_waste_percent) / 100.0
			if row.work_item not in line["used_in"]:
				line["used_in"].append(row.work_item)

	doc.set("dse_materials", [])
	total_cost = 0.0
	for item_code, line in totals.items():
		net = max(line["net"], 0.0)
		waste = max(line["waste"], 0.0)
		qty = net + waste
		if line["uom"] in WHOLE_UNITS or frappe.db.get_value("UOM", line["uom"], "must_be_whole_number"):
			qty = float(math.ceil(round(qty, 6)))
		# Price the quantity that is shown and ordered (3 decimals), so the bill of materials
		# total equals the purchase order raised from it.
		qty = flt(qty, 3)
		rate = line["rate"] or get_buying_rate(item_code)
		amount = flt(qty * rate, 2)
		total_cost += amount
		if not qty:
			continue
		doc.append(
			"dse_materials",
			dict(
				item_code=item_code,
				item_name=line["item_name"],
				net_qty=flt(net, 3),
				waste_qty=flt(waste, 3),
				qty=flt(qty, 3),
				uom=line["uom"],
				rate=rate,
				amount=amount,
				used_in=", ".join(line["used_in"]),
			),
		)

	doc.dse_total_material_cost = flt(total_cost, 2)
	doc.dse_missing_recipes = ", ".join(missing)
	doc.dse_bom_status = status
	doc.dse_bom_calculated_on = now_datetime()


def get_buying_rate(item_code) -> float:
	rate = frappe.db.get_value("Item Price", {"item_code": item_code, "buying": 1}, "price_list_rate")
	if rate:
		return flt(rate)
	item = frappe.db.get_value("Item", item_code, ["last_purchase_rate", "valuation_rate"], as_dict=True) or {}
	return flt(item.get("last_purchase_rate")) or flt(item.get("valuation_rate"))


# ---------------------------------------------------------------- live form support


@frappe.whitelist()
def get_work_item_details(item_code: str):
	"""What the form fills in when a work item is picked: its name, unit and selling rate."""
	frappe.has_permission("Contract", "read", throw=True)
	item = frappe.db.get_value("Item", item_code, ["name", "item_name", "stock_uom"], as_dict=True)
	if not item:
		frappe.throw(_("Work item {0} was not found.").format(item_code))
	return {
		"item_code": item.name,
		"item_name": item.item_name,
		"uom": item.stock_uom,
		"rate": get_selling_rate(item.name),
		"has_recipe": bool(get_recipe(item.name)),
	}


@frappe.whitelist()
def preview(doc):
	"""Work out rates, amounts and the bill of materials for a contract that is still being
	typed, without saving anything. The form calls this as the specification changes."""
	frappe.has_permission("Contract", "write", throw=True)
	data = frappe.parse_json(doc)
	contract = frappe.new_doc("Contract")
	contract.dse_company = data.get("dse_company")
	names = []
	for row in data.get("dse_specification") or []:
		if not row.get("work_item"):
			continue  # a line still being filled in
		if flt(row.get("nos")) < 0 or any(flt(row.get(d)) < 0 for d in DIMENSIONS):
			continue  # save will explain; do not interrupt typing
		contract.append(
			"dse_specification",
			{
				"component": row.get("component") or row.get("work_item"),
				"work_item": row.get("work_item"),
				"nos": row.get("nos"),
				"length": row.get("length"),
				"width": row.get("width"),
				"height": row.get("height"),
				"is_deduction": row.get("is_deduction"),
				"rate": row.get("rate"),
			},
		)
		names.append(row.get("name"))
	calculate_specification(contract)
	calculate_bom(contract, status="Draft")
	warning = too_large(contract)
	rows = {
		name: {"uom": r.uom, "quantity": r.quantity, "rate": r.rate, "amount": r.amount}
		for name, r in zip(names, contract.dse_specification)
	}
	materials = [
		{k: m.get(k) for k in ("item_code", "item_name", "net_qty", "waste_qty", "qty", "uom", "rate", "amount", "used_in")}
		for m in contract.dse_materials
	]
	return {
		"rows": rows,
		"total_contract_value": contract.dse_total_contract_value,
		"materials": materials,
		"total_material_cost": contract.dse_total_material_cost,
		"warning": warning,
		"missing_recipes": contract.dse_missing_recipes,
	}


# ---------------------------------------------------------------- created documents


def _get_contract(name, need_submitted=True):
	doc = frappe.get_doc("Contract", name)
	doc.check_permission("read")
	if need_submitted and doc.docstatus != 1:
		frappe.throw(_("Submit the contract first. The bill of materials is final only after signing."))
	return doc


@frappe.whitelist()
def make_sales_order(contract: str):
	"""Step 4: a draft Sales Order for the customer, one line per work item."""
	doc = _get_contract(contract)
	if doc.party_type != "Customer":
		frappe.throw(_("A Sales Order can only be created for a contract with a Customer."))
	if doc.dse_sales_order and frappe.db.exists("Sales Order", {"name": doc.dse_sales_order, "docstatus": ["<", 2]}):
		frappe.throw(_("Sales Order {0} already exists for this contract.").format(doc.dse_sales_order))
	check_project(doc)

	lines: dict[tuple, dict] = {}
	for row in doc.dse_specification:
		key = (row.work_item, flt(row.rate))
		line = lines.setdefault(key, dict(item_code=row.work_item, rate=flt(row.rate), qty=0.0, uom=row.uom, parts=[]))
		line["qty"] += flt(row.quantity)
		line["parts"].append(row.component)

	delivery_date = getdate(doc.end_date) if doc.end_date and getdate(doc.end_date) >= getdate(nowdate()) else add_days(nowdate(), 30)
	so = frappe.new_doc("Sales Order")
	so.customer = doc.party_name
	so.company = doc.dse_company
	so.project = doc.dse_project
	so.transaction_date = nowdate()
	so.delivery_date = delivery_date
	so.dse_contract = doc.name
	for line in lines.values():
		if flt(line["qty"], 3) <= 0:
			continue
		so.append(
			"items",
			dict(
				item_code=line["item_code"],
				qty=flt(line["qty"], 3),
				uom=line["uom"],
				rate=line["rate"],
				delivery_date=delivery_date,
				project=doc.dse_project,
				description=", ".join(dict.fromkeys(line["parts"])),
			),
		)
	if not so.items:
		frappe.throw(_("The specification has no billable quantity."))
	so.insert()
	doc.db_set("dse_sales_order", so.name)
	return so.name


@frappe.whitelist()
def make_material_request(contract: str):
	"""Step 6: a draft Material Request (purchase) from the final bill of materials."""
	doc = _get_contract(contract)
	if not doc.dse_materials:
		frappe.throw(_("The bill of materials is empty. Check that every work item has a submitted BOM."))
	if doc.dse_material_request and frappe.db.exists(
		"Material Request", {"name": doc.dse_material_request, "docstatus": ["<", 2]}
	):
		frappe.throw(_("Material Request {0} already exists for this contract.").format(doc.dse_material_request))

	settings = frappe.get_cached_doc("DSE Settings")
	schedule_date = add_days(nowdate(), int(settings.lead_time_days or 7))
	if doc.start_date and getdate(doc.start_date) > getdate(schedule_date):
		schedule_date = doc.start_date

	mr = frappe.new_doc("Material Request")
	mr.material_request_type = "Purchase"
	mr.company = doc.dse_company
	mr.transaction_date = nowdate()
	mr.schedule_date = schedule_date
	mr.dse_contract = doc.name
	mr.dse_project = doc.dse_project
	if settings.default_warehouse:
		mr.set_warehouse = settings.default_warehouse
	for line in doc.dse_materials:
		mr.append(
			"items",
			dict(
				item_code=line.item_code,
				qty=line.qty,
				uom=line.uom,
				schedule_date=schedule_date,
				project=doc.dse_project,
				warehouse=settings.default_warehouse or None,
			),
		)
	mr.insert()
	doc.db_set("dse_material_request", mr.name)
	return mr.name
