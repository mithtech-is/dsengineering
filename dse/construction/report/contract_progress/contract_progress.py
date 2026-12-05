"""Every contract, the stage it has reached, and the next thing that has to happen."""

import frappe
from frappe import _

from dse.api.progress import STAGES, contract_progress


def execute(filters=None):
	rows = contract_progress(filters)
	return get_columns(), rows, None, get_chart(rows), get_summary(rows)


def get_columns():
	return [
		{"fieldname": "contract", "label": _("Contract"), "fieldtype": "Link", "options": "Contract", "width": 160},
		{"fieldname": "customer", "label": _("Customer"), "fieldtype": "Data", "width": 190},
		{"fieldname": "stage_label", "label": _("Stage"), "fieldtype": "Data", "width": 300},
		{"fieldname": "next_step", "label": _("Next Step"), "fieldtype": "Data", "width": 340},
		{"fieldname": "waiting_on", "label": _("Waiting On"), "fieldtype": "Data", "width": 150},
		{"fieldname": "contract_value", "label": _("Contract Value"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "material_cost", "label": _("Material Cost"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "project", "label": _("Project"), "fieldtype": "Link", "options": "Project", "width": 110},
		{"fieldname": "signed_on", "label": _("Signed On"), "fieldtype": "Date", "width": 105},
		{"fieldname": "sales_order", "label": _("Sales Order"), "fieldtype": "Link", "options": "Sales Order", "width": 170},
		{"fieldname": "material_request", "label": _("Material Request"), "fieldtype": "Link", "options": "Material Request", "width": 170},
		{"fieldname": "purchase_orders", "label": _("Purchase Orders"), "fieldtype": "Data", "width": 320},
		{"fieldname": "received_percent", "label": _("Received %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "billed_percent", "label": _("Billed %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "stage", "label": _("Stage Key"), "fieldtype": "Data", "hidden": 1},
	]


def get_summary(rows):
	def n(*stages):
		return len([r for r in rows if r["stage"] in stages])

	return [
		{"label": _("Open Contracts"), "value": n(*[k for k, _l, _w in STAGES if k != "complete"]), "datatype": "Int", "indicator": "Blue"},
		{"label": _("To Be Signed"), "value": n("to_sign"), "datatype": "Int", "indicator": "Orange"},
		{"label": _("Signed, Ordering Not Started"), "value": n("to_order", "to_raise_po"), "datatype": "Int", "indicator": "Red"},
		{"label": _("In Purchase Approval"), "value": n("po_with_office", "po_with_md", "po_with_vendor"), "datatype": "Int", "indicator": "Orange"},
		{"label": _("To Receive / Bill / Collect"), "value": n("to_receive", "to_bill", "to_collect"), "datatype": "Int", "indicator": "Green"},
	]


def get_chart(rows):
	if not rows:
		return None
	labels, values = [], []
	for key, label, _who in STAGES:
		count = len([r for r in rows if r["stage"] == key])
		if count:
			labels.append(label.split(":")[0].split(". ", 1)[1] if ". " in label else label)
			values.append(count)
	return {
		"data": {"labels": labels, "datasets": [{"name": _("Contracts"), "values": values}]},
		"type": "bar",
		"colors": ["#3b82f6"],
		"height": 240,
		"barOptions": {"spaceRatio": 0.6},
	}
