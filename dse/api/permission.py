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
