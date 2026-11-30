"""Vendor portal page: purchase orders waiting for this vendor's approval (flow step 10)."""

import frappe
from frappe import _

from dse.api.purchase_order import pending_orders_for_vendor, suppliers_of_user

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/vendor-approvals"
		raise frappe.Redirect
	context.title = _("Purchase Orders Awaiting Your Approval")
	context.show_sidebar = False
	context.is_vendor = bool(suppliers_of_user())
	context.orders = pending_orders_for_vendor()
	return context
