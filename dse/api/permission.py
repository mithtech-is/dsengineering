"""Who sees the Construction app, and where a vendor lands after logging in."""

import frappe


def has_app_permission() -> bool:
	"""The Construction app (a desk page) is for staff only.

	Without this check a vendor, who is a website user with no desk access, had Construction as
	their only "app", so login sent them to /desk/construction and they saw Not Permitted.
	"""
	user = frappe.session.user
	if user in ("Guest", None):
		return False
	if user == "Administrator":
		return True
	return frappe.get_cached_value("User", user, "user_type") == "System User"


def website_user_home_page(user=None):
	"""The page a website user lands on: vendors go to their approvals page.

	Returns None for everyone else (staff, Administrator, other portal users), which leaves
	Frappe's own choice in place.
	"""
	user = user or frappe.session.user
	if user in ("Guest", "Administrator", None):
		return None
	if frappe.get_cached_value("User", user, "user_type") != "Website User":
		return None
	from dse.api.purchase_order import suppliers_of_user

	return "vendor-approvals" if suppliers_of_user(user) else None
