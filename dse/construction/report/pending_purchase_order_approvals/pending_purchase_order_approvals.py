"""Everything that is waiting for an approval, and who it is waiting for.

One row per document: purchase orders waiting for the MD or the vendor, and contracts that
are still drafts waiting for the MD to sign them. The summary at the top and the chart
count the same rows.
"""

import frappe
from frappe import _
from frappe.utils import flt, get_datetime, now_datetime

from dse.api.purchase_order import APPROVED, PENDING_MD, PENDING_VENDOR, REJECTED_MD, REJECTED_VENDOR

CONTRACT_DRAFT = "Contract to sign"

WAITING_ON = {
	PENDING_MD: "Managing Director",
	PENDING_VENDOR: "Vendor",
	REJECTED_MD: "Office (rejected by MD)",
	REJECTED_VENDOR: "Office (rejected by vendor)",
}

# The "Show" filter: which approval states the page lists.
SHOW_WAITING, SHOW_APPROVED, SHOW_REJECTED, SHOW_ALL = "Waiting for approval", "Approved", "Rejected", "All"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rows = get_rows(filters)
	return get_columns(), rows, None, get_chart(rows), get_summary(rows)


def get_columns():
	return [
		{"fieldname": "document_type", "label": _("Type"), "fieldtype": "Data", "width": 130},
		{"fieldname": "name", "label": _("Document"), "fieldtype": "Dynamic Link", "options": "document_type", "width": 190},
		{"fieldname": "waiting_on", "label": _("Waiting On"), "fieldtype": "Data", "width": 190},
		{"fieldname": "supplier_name", "label": _("Supplier / Customer"), "fieldtype": "Data", "width": 210},
		{"fieldname": "transaction_date", "label": _("Date"), "fieldtype": "Date", "width": 110},
		{"fieldname": "grand_total", "label": _("Amount"), "fieldtype": "Currency", "options": "currency", "width": 130},
		{"fieldname": "waiting_since", "label": _("Waiting Since"), "fieldtype": "Datetime", "width": 170},
		{"fieldname": "days_waiting", "label": _("Days Waiting"), "fieldtype": "Int", "width": 110},
		{"fieldname": "raised_by", "label": _("Raised By"), "fieldtype": "Link", "options": "User", "width": 190},
		{"fieldname": "md_decision_by", "label": _("MD Decision By"), "fieldtype": "Link", "options": "User", "width": 190},
		{"fieldname": "vendor_decision_by", "label": _("Vendor Decision By"), "fieldtype": "Link", "options": "User", "width": 190},
		{"fieldname": "received_percent", "label": _("Received %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "reason", "label": _("Rejection Reason"), "fieldtype": "Data", "width": 260},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def get_rows(filters):
	show = filters.show or SHOW_WAITING
	if show == SHOW_APPROVED:
		states = [APPROVED]
	elif show == SHOW_REJECTED:
		states = [REJECTED_MD, REJECTED_VENDOR]
	else:
		states = [PENDING_MD, PENDING_VENDOR]
		if filters.waiting_on == "Managing Director":
			states = [PENDING_MD]
		elif filters.waiting_on == "Vendor":
			states = [PENDING_VENDOR]
		if show == SHOW_ALL and not filters.waiting_on:
			states += [REJECTED_MD, REJECTED_VENDOR, APPROVED]
		elif filters.include_rejected and not filters.waiting_on:
			states += [REJECTED_MD, REJECTED_VENDOR]

	conditions = {"docstatus": ["<", 2], "workflow_state": ["in", states]}
	if filters.supplier:
		conditions["supplier"] = filters.supplier
	if filters.company:
		conditions["company"] = filters.company
	if filters.from_date and filters.to_date:
		conditions["transaction_date"] = ["between", [filters.from_date, filters.to_date]]
	elif filters.from_date:
		conditions["transaction_date"] = [">=", filters.from_date]
	elif filters.to_date:
		conditions["transaction_date"] = ["<=", filters.to_date]

	# frappe.get_list applies the viewer's own permissions on Purchase Order.
	orders = frappe.get_list(
		"Purchase Order",
		filters=conditions,
		fields=[
			"name", "workflow_state", "supplier_name", "transaction_date", "grand_total", "currency", "owner", "modified",
			"dse_sent_for_approval_on", "dse_md_decision_by", "dse_md_decision_on", "dse_vendor_decision_by",
			"dse_vendor_decision_on", "dse_md_rejection_reason", "dse_vendor_rejection_reason", "per_received",
		],
		limit_page_length=0,
	)

	now = now_datetime()
	rows = []
	for po in orders:
		state = po.workflow_state
		if state == PENDING_MD:
			since = po.dse_sent_for_approval_on
		elif state in (PENDING_VENDOR, REJECTED_MD):
			since = po.dse_md_decision_on
		else:
			since = po.dse_vendor_decision_on
		since = get_datetime(since or po.modified)
		received = flt(po.per_received)
		if state == APPROVED:
			waiting_on = "Stores (materials to receive)" if received < 100 else "Nobody (received)"
		else:
			waiting_on = WAITING_ON[state]
		rows.append(
			{
				"document_type": "Purchase Order",
				"name": po.name,
				"waiting_on": waiting_on,
				"state": state,
				"supplier_name": po.supplier_name,
				"transaction_date": po.transaction_date,
				"grand_total": flt(po.grand_total),
				"currency": po.currency,
				"waiting_since": since,
				"days_waiting": 0 if (state == APPROVED and received >= 100) else max((now - since).days, 0),
				"raised_by": po.owner,
				"md_decision_by": po.dse_md_decision_by,
				"vendor_decision_by": po.dse_vendor_decision_by,
				"received_percent": received,
				"reason": po.dse_md_rejection_reason if state == REJECTED_MD else po.dse_vendor_rejection_reason if state == REJECTED_VENDOR else None,
			}
		)
	if show in (SHOW_WAITING, SHOW_ALL):
		rows += get_contract_rows(filters, now)
	# Longest wait first: those are the ones to chase.
	rows.sort(key=lambda r: r["waiting_since"])
	return rows


def get_contract_rows(filters, now):
	"""Draft contracts: they wait for the MD to check and submit (sign) them."""
	if filters.waiting_on == "Vendor" or filters.supplier:
		return []
	conditions = {"docstatus": 0}
	if filters.from_date and filters.to_date:
		conditions["creation"] = ["between", [filters.from_date, filters.to_date]]
	contracts = frappe.get_list(
		"Contract",
		filters=conditions,
		fields=["name", "party_name", "party_full_name", "creation", "modified", "owner", "dse_total_contract_value"],
		limit_page_length=0,
	)
	currency = frappe.defaults.get_global_default("currency")
	rows = []
	for c in contracts:
		since = get_datetime(c.creation)
		rows.append(
			{
				"document_type": "Contract",
				"name": c.name,
				"waiting_on": "Managing Director",
				"state": CONTRACT_DRAFT,
				"supplier_name": c.party_full_name or c.party_name,
				"transaction_date": since.date(),
				"grand_total": flt(c.dse_total_contract_value),
				"currency": currency,
				"waiting_since": since,
				"days_waiting": max((now - since).days, 0),
				"raised_by": c.owner,
				"md_decision_by": None,
				"vendor_decision_by": None,
				"received_percent": None,
				"reason": None,
			}
		)
	return rows


def get_summary(rows):
	def total(state, field=None):
		picked = [r for r in rows if r["state"] == state]
		return sum(r[field] for r in picked) if field else len(picked)

	currency = rows[0]["currency"] if rows else frappe.defaults.get_global_default("currency")
	oldest = max((r["days_waiting"] for r in rows if r["state"] in (PENDING_MD, PENDING_VENDOR, CONTRACT_DRAFT)), default=0)
	return [
		{"label": _("Contracts to Sign"), "value": total(CONTRACT_DRAFT), "datatype": "Int", "indicator": "Orange"},
		{"label": _("Waiting for MD"), "value": total(PENDING_MD), "datatype": "Int", "indicator": "Orange"},
		{"label": _("Value Waiting for MD"), "value": total(PENDING_MD, "grand_total"), "datatype": "Currency", "currency": currency, "indicator": "Orange"},
		{"label": _("Waiting for Vendor"), "value": total(PENDING_VENDOR), "datatype": "Int", "indicator": "Blue"},
		{"label": _("Value Waiting for Vendor"), "value": total(PENDING_VENDOR, "grand_total"), "datatype": "Currency", "currency": currency, "indicator": "Blue"},
		{"label": _("Longest Wait (days)"), "value": oldest, "datatype": "Int", "indicator": "Red" if oldest > 3 else "Green"},
		# Always shown, so an order that has just been approved is not simply "gone" from this page.
		{"label": _("Approved, To Receive"), "value": approved_to_receive(), "datatype": "Int", "indicator": "Green"},
	]


def approved_to_receive() -> int:
	"""Orders approved by both the MD and the vendor whose materials have not all arrived."""
	return len(
		frappe.get_list(
			"Purchase Order",
			filters={"docstatus": 1, "workflow_state": APPROVED, "per_received": ["<", 100]},
			pluck="name",
			limit_page_length=0,
		)
	)


def get_chart(rows):
	md = len([r for r in rows if r["state"] == PENDING_MD])
	vendor = len([r for r in rows if r["state"] == PENDING_VENDOR])
	contracts = len([r for r in rows if r["state"] == CONTRACT_DRAFT])
	if not (md or vendor or contracts):
		return None
	return {
		"data": {
			"labels": [_("Contracts to Sign"), _("Orders Waiting for MD"), _("Orders Waiting for Vendor")],
			"datasets": [{"name": _("Documents"), "values": [contracts, md, vendor]}],
		},
		"type": "bar",
		"colors": ["#f59e0b"],
		"height": 240,
		"barOptions": {"spaceRatio": 0.6},
	}
