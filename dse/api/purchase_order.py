"""Purchase Order: two approvals before it can be received against.

  8.  Approval 1 - Managing Director   (workflow: Pending MD Approval)
  10. Approval 2 - Vendor              (workflow: Pending Vendor Approval)

The order is only submitted (docstatus 1) when the vendor accepts, so ERPNext's own
rule "a Purchase Receipt needs a submitted Purchase Order" gates the receipt.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

PENDING_MD = "Pending MD Approval"
PENDING_VENDOR = "Pending Vendor Approval"
REJECTED_MD = "Rejected by MD"
REJECTED_VENDOR = "Rejected by Vendor"
APPROVED = "Approved"


# While an order waits for an approval, only the approver's side may change it.
LOCKED_STATES = {PENDING_MD: "Managing Director", PENDING_VENDOR: "Purchase Manager"}


def before_submit(doc, method=None):
	"""An order can only be submitted by the vendor's acceptance, never directly.

	Without this, anyone with submit permission could submit a draft and skip both approvals.
	"""
	if doc.get("workflow_state") != APPROVED:
		frappe.throw(
			_("This purchase order needs MD approval and then vendor approval before it can be submitted."),
			title=_("Approvals pending"),
		)


def validate(doc, method=None):
	"""Stamp who decided and when, and insist on a reason for every rejection."""
	previous = doc.get_doc_before_save()
	old = previous.get("workflow_state") if previous else None
	new = doc.get("workflow_state")
	if old and old == new:
		enforce_lock(doc, new)
	if not new or old == new:
		return

	user, now = doc.flags.get("dse_acting_user") or frappe.session.user, now_datetime()
	if old == PENDING_MD and new in (PENDING_VENDOR, REJECTED_MD):
		doc.dse_md_decision_by, doc.dse_md_decision_on = user, now
		if new == REJECTED_MD and not (doc.dse_md_rejection_reason or "").strip():
			frappe.throw(_("Enter the MD rejection reason on the Approvals tab before rejecting."))
		if new == PENDING_VENDOR:
			doc.dse_md_rejection_reason = None
	elif old == PENDING_VENDOR and new in (APPROVED, REJECTED_VENDOR):
		doc.dse_vendor_decision_by, doc.dse_vendor_decision_on = user, now
		if new == REJECTED_VENDOR and not (doc.dse_vendor_rejection_reason or "").strip():
			frappe.throw(_("Enter the vendor rejection reason on the Approvals tab before rejecting."))
		if new == APPROVED:
			doc.dse_vendor_rejection_reason = None
	elif new == PENDING_MD:
		doc.dse_sent_for_approval_on = now
		# Resubmitted after a revision: clear the earlier decisions.
		for field in (
			"dse_md_decision_by",
			"dse_md_decision_on",
			"dse_vendor_decision_by",
			"dse_vendor_decision_on",
		):
			doc.set(field, None)


def enforce_lock(doc, state):
	"""Refuse edits to an order that is waiting for an approval, except by the approver's side."""
	role = LOCKED_STATES.get(state)
	if not role or doc.flags.get("dse_acting_user") or frappe.session.user == "Administrator":
		return
	if role not in frappe.get_roles():
		frappe.throw(
			_("This purchase order is {0} and cannot be changed until that decision is made.").format(state),
			frappe.PermissionError,
		)


# ---------------------------------------------------------------- vendor side


def suppliers_of_user(user=None) -> list[str]:
	"""Suppliers whose portal users include this user."""
	user = user or frappe.session.user
	if user in ("Guest", None):
		return []
	return frappe.get_all(
		"Portal User", filters={"user": user, "parenttype": "Supplier"}, pluck="parent", ignore_permissions=True
	)


def pending_orders_for_vendor(user=None) -> list[dict]:
	suppliers = suppliers_of_user(user)
	if not suppliers:
		return []
	orders = frappe.get_all(
		"Purchase Order",
		filters={"supplier": ["in", suppliers], "workflow_state": PENDING_VENDOR, "docstatus": 0},
		fields=["name", "supplier", "supplier_name", "transaction_date", "schedule_date", "grand_total", "currency"],
		order_by="transaction_date desc",
		ignore_permissions=True,
	)
	for order in orders:
		order["items"] = frappe.get_all(
			"Purchase Order Item",
			filters={"parent": order["name"], "parenttype": "Purchase Order"},
			fields=["item_code", "item_name", "qty", "uom", "rate", "amount", "schedule_date"],
			order_by="idx",
			ignore_permissions=True,
		)
	return orders


@frappe.whitelist()
def vendor_decide(purchase_order: str, decision: str, reason: str | None = None):
	"""Approval 2: the vendor accepts or rejects an order sent to them.

	Called from the /vendor-approvals portal page. The caller must be a portal user of
	the order's supplier. Purchase staff record a vendor's answer from the desk instead,
	through the normal workflow buttons.
	"""
	if decision not in ("accept", "reject"):
		frappe.throw(_("Decision must be accept or reject."))

	doc = frappe.get_doc("Purchase Order", purchase_order)
	if doc.supplier not in suppliers_of_user():
		frappe.throw(_("You are not allowed to decide on this purchase order."), frappe.PermissionError)
	if doc.docstatus != 0 or doc.workflow_state != PENDING_VENDOR:
		frappe.throw(_("This purchase order is not waiting for vendor approval."))

	if decision == "reject":
		if not (reason or "").strip():
			frappe.throw(_("Please give a reason for rejecting."))
		doc.dse_vendor_rejection_reason = reason.strip()
		doc.workflow_state = REJECTED_VENDOR
	else:
		doc.workflow_state = APPROVED

	# The vendor's link to this order and the order's state were verified above. Saving a
	# Purchase Order makes ERPNext read items, prices and accounts, which a portal user may
	# not read, so the save itself runs as Administrator. The vendor's own login is what
	# gets recorded as the decision maker (see `validate`).
	vendor_user = frappe.session.user
	doc.flags.dse_acting_user = vendor_user
	frappe.set_user("Administrator")
	try:
		if decision == "accept":
			doc.submit()
		else:
			doc.save()
	finally:
		frappe.set_user(vendor_user)
	doc.flags.ignore_permissions = True
	doc.add_comment(
		"Workflow",
		_("Vendor {0} the order from the vendor portal.").format(_("accepted") if decision == "accept" else _("rejected")),
	)
	return {"name": doc.name, "workflow_state": doc.workflow_state}
