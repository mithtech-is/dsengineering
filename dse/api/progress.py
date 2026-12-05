"""Where every contract stands in the flow, and what has to happen next.

Used by the Contract Progress page, the dashboard and the Pending Approvals page, so a
contract is visible from the moment it is created, not only once a purchase order exists.
"""

import frappe
from frappe import _
from frappe.utils import flt

from dse.api.purchase_order import APPROVED, PENDING_MD, PENDING_VENDOR, REJECTED_MD, REJECTED_VENDOR

# Stages in flow order: (key, label shown, who it waits on)
STAGES = [
	("to_sign", "1. Draft: to be signed", "Managing Director"),
	("to_order", "2. Signed: sales order / material request pending", "Office"),
	("to_raise_po", "3. Material request raised: purchase order pending", "Office"),
	("po_with_office", "4. Purchase order with office", "Office"),
	("po_with_md", "5. Purchase order waiting for MD", "Managing Director"),
	("po_with_vendor", "6. Purchase order waiting for vendor", "Vendor"),
	("to_receive", "7. Approved: materials to receive", "Stores"),
	("to_bill", "8. Received: customer to be billed", "Accounts"),
	("to_collect", "9. Billed: payment pending", "Accounts"),
	("complete", "10. Complete", ""),
]
STAGE_LABEL = {key: label for key, label, _who in STAGES}
STAGE_WAITS_ON = {key: who for key, _label, who in STAGES}


def contract_progress(filters=None) -> list[dict]:
	"""One dict per contract (cancelled ones left out), longest-open first."""
	filters = frappe._dict(filters or {})
	conditions = {"docstatus": ["<", 2]}
	if filters.get("customer"):
		conditions["party_name"] = filters.customer
	if filters.get("project"):
		conditions["dse_project"] = filters.project

	# frappe.get_list applies the viewer's own permissions on Contract.
	contracts = frappe.get_list(
		"Contract",
		filters=conditions,
		fields=[
			"name", "party_name", "party_full_name", "docstatus", "creation", "dse_project", "dse_signed_on",
			"dse_total_contract_value", "dse_total_material_cost", "dse_sales_order", "dse_material_request",
		],
		order_by="creation asc",
		limit_page_length=0,
	)
	rows = []
	for c in contracts:
		row = frappe._dict(
			contract=c.name,
			customer=c.party_full_name or c.party_name,
			project=c.dse_project,
			created_on=c.creation,
			signed_on=c.dse_signed_on,
			contract_value=flt(c.dse_total_contract_value),
			material_cost=flt(c.dse_total_material_cost),
			sales_order=c.dse_sales_order,
			material_request=c.dse_material_request,
			purchase_orders="",
			received_percent=0.0,
			billed_percent=0.0,
		)
		_fill_stage(row, c)
		row.stage_label = STAGE_LABEL[row.stage]
		row.waiting_on = STAGE_WAITS_ON[row.stage]
		rows.append(row)

	if filters.get("stage"):
		rows = [r for r in rows if r.stage_label == filters.stage]
	if filters.get("waiting_on"):
		rows = [r for r in rows if r.waiting_on == filters.waiting_on]
	if not filters.get("include_complete"):
		rows = [r for r in rows if r.stage != "complete"]
	return rows


def _fill_stage(row, contract):
	"""Set row.stage and row.next_step from the documents raised for this contract."""
	if contract.docstatus == 0:
		row.stage, row.next_step = "to_sign", _("MD to check and submit (sign) the contract")
		return

	so = None
	if row.sales_order:
		so = frappe.db.get_value(
			"Sales Order", row.sales_order, ["docstatus", "per_billed", "grand_total"], as_dict=True
		)
		if so and so.docstatus == 2:
			so = None
	mr_ok = bool(
		row.material_request and frappe.db.get_value("Material Request", row.material_request, "docstatus") in (0, 1)
	)
	mr_submitted = mr_ok and frappe.db.get_value("Material Request", row.material_request, "docstatus") == 1

	orders = []
	if mr_ok:
		names = frappe.get_all(
			"Purchase Order Item",
			filters={"material_request": row.material_request, "docstatus": ["<", 2]},
			pluck="parent",
			distinct=True,
		)
		if names:
			orders = frappe.get_all(
				"Purchase Order",
				filters={"name": ["in", names], "docstatus": ["<", 2]},
				fields=["name", "workflow_state", "per_received", "grand_total"],
				order_by="creation asc",
			)
	row.purchase_orders = ", ".join(f"{o.name} ({o.workflow_state or 'Draft'})" for o in orders)
	if orders:
		total = sum(flt(o.grand_total) for o in orders) or 1.0
		row.received_percent = flt(sum(flt(o.per_received) * flt(o.grand_total) for o in orders) / total, 1)
	if so:
		row.billed_percent = flt(so.per_billed, 1)

	states = [o.workflow_state or "Draft" for o in orders]

	if not mr_ok:
		if not so:
			row.stage, row.next_step = "to_order", _("Create the Sales Order and the Material Request from the contract")
		else:
			row.stage, row.next_step = "to_order", _("Create the Material Request from the contract")
	elif not mr_submitted:
		row.stage, row.next_step = "to_order", _("Submit the Material Request")
	elif not orders:
		row.stage, row.next_step = "to_raise_po", _("Create the Purchase Order from the Material Request")
	elif any(s in ("Draft", REJECTED_MD, REJECTED_VENDOR) for s in states):
		if any(s in (REJECTED_MD, REJECTED_VENDOR) for s in states):
			row.stage, row.next_step = "po_with_office", _("Revise the rejected purchase order and send it again")
		else:
			row.stage, row.next_step = "po_with_office", _("Send the purchase order for MD approval")
	elif PENDING_MD in states:
		row.stage, row.next_step = "po_with_md", _("MD to approve or reject the purchase order")
	elif PENDING_VENDOR in states:
		row.stage, row.next_step = "po_with_vendor", _("Vendor to accept or reject the purchase order")
	elif all(s == APPROVED for s in states) and row.received_percent < 100:
		row.stage, row.next_step = "to_receive", _("Receive the materials (Purchase Receipt)")
	elif not so:
		row.stage, row.next_step = "to_bill", _("Create the Sales Order from the contract, then invoice the customer")
	elif so.docstatus == 0:
		row.stage, row.next_step = "to_bill", _("Submit the Sales Order, then invoice the customer")
	elif flt(so.per_billed) < 100:
		row.stage, row.next_step = "to_bill", _("Raise the Sales Invoice for the customer")
	else:
		outstanding = frappe.db.sql(
			"""select coalesce(sum(si.outstanding_amount), 0) from `tabSales Invoice` si
			where si.docstatus = 1 and exists (
				select 1 from `tabSales Invoice Item` sii where sii.parent = si.name and sii.sales_order = %s)""",
			row.sales_order,
		)[0][0]
		if flt(outstanding) > 0:
			row.stage, row.next_step = "to_collect", _("Collect payment from the customer")
		else:
			row.stage, row.next_step = "complete", ""
