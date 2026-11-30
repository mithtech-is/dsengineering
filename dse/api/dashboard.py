"""Keeps the Construction dashboard charts in step with the data.

Frappe stores a chart's result and reuses it until someone presses refresh on the chart,
while number cards and lists are always live. Left alone, the charts would lag behind the
cards. Dropping the stored result whenever a Purchase Order or Contract changes makes the
next view of the dashboard recalculate, so every figure on the page agrees.
"""

import frappe

CHARTS_BY_DOCTYPE = {
	"Purchase Order": [
		"Purchase Orders by Approval Status",
		"Purchase Order Value by Approval Status",
		"Purchase Orders Approved per Month",
		"Purchase Orders Raised per Month",
		"Approved Purchase Value by Supplier",
	],
	"Contract": ["Contract Value Signed per Month"],
}


def clear_chart_cache(doc, method=None):
	for chart in CHARTS_BY_DOCTYPE.get(doc.doctype, []):
		frappe.cache.delete_value(f"chart-data:{chart}")


def clear_all():
	for charts in CHARTS_BY_DOCTYPE.values():
		for chart in charts:
			frappe.cache.delete_value(f"chart-data:{chart}")
