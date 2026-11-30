"""Everything the DSE flow adds on top of ERPNext, applied on install and on every migrate.

All of it is idempotent: custom fields, the Managing Director role, the two-step
Purchase Order approval workflow and the workspace.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

MD_ROLE = "Managing Director"
WORKFLOW_NAME = "DSE Purchase Order Approval"

# Workflow states: (name, docstatus, role allowed to edit, style)
PO_STATES = [
	("Draft", 0, "Purchase User", ""),
	("Pending MD Approval", 0, MD_ROLE, "Warning"),
	("Rejected by MD", 0, "Purchase User", "Danger"),
	("Pending Vendor Approval", 0, "Purchase Manager", "Primary"),
	("Rejected by Vendor", 0, "Purchase User", "Danger"),
	("Approved", 1, "Purchase Manager", "Success"),
	("Cancelled", 2, "Purchase Manager", "Inverse"),
]

# Transitions: (state, action, next state, role)
PO_TRANSITIONS = [
	("Draft", "Submit for MD Approval", "Pending MD Approval", "Purchase User"),
	("Pending MD Approval", "Approve", "Pending Vendor Approval", MD_ROLE),
	("Pending MD Approval", "Reject", "Rejected by MD", MD_ROLE),
	("Rejected by MD", "Revise", "Draft", "Purchase User"),
	("Pending Vendor Approval", "Vendor Accepts", "Approved", "Supplier"),
	("Pending Vendor Approval", "Vendor Accepts", "Approved", "Purchase Manager"),
	("Pending Vendor Approval", "Vendor Rejects", "Rejected by Vendor", "Supplier"),
	("Pending Vendor Approval", "Vendor Rejects", "Rejected by Vendor", "Purchase Manager"),
	("Rejected by Vendor", "Revise", "Draft", "Purchase User"),
	("Approved", "Cancel", "Cancelled", "Purchase Manager"),
]


def after_install():
	apply_all()


def after_migrate():
	apply_all()


def apply_all():
	make_roles()
	make_custom_fields()
	make_property_setters()
	make_workflow()
	make_workspace()
	frappe.clear_cache()


def make_roles():
	if not frappe.db.exists("Role", MD_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": MD_ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def make_custom_fields():
	currency = "Company:dse_company:default_currency"
	fields = {
		"Contract": [
			# --- Site and specification
			dict(fieldname="dse_tab_spec", label="Site & Specification", fieldtype="Tab Break", insert_after="party_full_name"),
			dict(fieldname="dse_company", label="Company", fieldtype="Link", options="Company", insert_after="dse_tab_spec"),
			dict(fieldname="dse_project", label="Project", fieldtype="Link", options="Project", insert_after="dse_company"),
			dict(fieldname="dse_cb_site", fieldtype="Column Break", insert_after="dse_project"),
			dict(fieldname="dse_site_address", label="Site Address", fieldtype="Small Text", insert_after="dse_cb_site"),
			dict(fieldname="dse_sb_scope", label="Scope", fieldtype="Section Break", insert_after="dse_site_address"),
			dict(
				fieldname="dse_scope",
				label="Scope of Work",
				fieldtype="Small Text",
				insert_after="dse_sb_scope",
				description="Plain description of the job. The AI draft button reads this to propose specification lines.",
			),
			dict(fieldname="dse_sb_spec", label="Specification (dimensions)", fieldtype="Section Break", insert_after="dse_scope"),
			dict(
				fieldname="dse_specification",
				label="Specification",
				fieldtype="Table",
				options="DSE Specification Item",
				insert_after="dse_sb_spec",
			),
			dict(fieldname="dse_sb_spec_total", fieldtype="Section Break", insert_after="dse_specification"),
			dict(
				fieldname="dse_total_contract_value",
				label="Total Contract Value",
				fieldtype="Currency",
				options=currency,
				read_only=1,
				insert_after="dse_sb_spec_total",
			),
			# --- Drawings
			dict(fieldname="dse_tab_drawings", label="Drawings", fieldtype="Tab Break", insert_after="dse_total_contract_value"),
			dict(fieldname="dse_drawings", label="Drawings", fieldtype="Table", options="DSE Drawing", insert_after="dse_tab_drawings"),
			# --- Bill of materials
			dict(fieldname="dse_tab_bom", label="Bill of Materials", fieldtype="Tab Break", insert_after="dse_drawings"),
			dict(
				fieldname="dse_bom_status",
				label="BOM Status",
				fieldtype="Select",
				options="Not Calculated\nDraft\nFinal",
				default="Not Calculated",
				read_only=1,
				in_standard_filter=1,
				insert_after="dse_tab_bom",
			),
			dict(fieldname="dse_bom_calculated_on", label="BOM Calculated On", fieldtype="Datetime", read_only=1, insert_after="dse_bom_status"),
			dict(fieldname="dse_cb_bom", fieldtype="Column Break", insert_after="dse_bom_calculated_on"),
			dict(
				fieldname="dse_total_material_cost",
				label="Total Material Cost",
				fieldtype="Currency",
				options=currency,
				read_only=1,
				insert_after="dse_cb_bom",
			),
			dict(fieldname="dse_missing_recipes", label="Work Items Without a Recipe", fieldtype="Small Text", read_only=1, insert_after="dse_total_material_cost"),
			dict(fieldname="dse_sb_materials", fieldtype="Section Break", insert_after="dse_missing_recipes"),
			dict(
				fieldname="dse_materials",
				label="Materials",
				fieldtype="Table",
				options="DSE Material Line",
				read_only=1,
				insert_after="dse_sb_materials",
			),
			dict(fieldname="dse_sb_links", label="Created Documents", fieldtype="Section Break", insert_after="dse_materials"),
			dict(
				fieldname="dse_sales_order",
				label="Sales Order",
				fieldtype="Link",
				options="Sales Order",
				read_only=1,
				allow_on_submit=1,
				no_copy=1,
				insert_after="dse_sb_links",
			),
			dict(fieldname="dse_cb_links", fieldtype="Column Break", insert_after="dse_sales_order"),
			dict(
				fieldname="dse_material_request",
				label="Material Request",
				fieldtype="Link",
				options="Material Request",
				read_only=1,
				allow_on_submit=1,
				no_copy=1,
				insert_after="dse_cb_links",
			),
		],
		"BOM Item": [
			dict(
				fieldname="dse_waste_percent",
				label="Waste %",
				fieldtype="Percent",
				insert_after="qty",
				in_list_view=1,
				columns=1,
				description="Extra bought for breakage, laps and cutting",
			),
		],
		"Sales Order": [
			dict(fieldname="dse_contract", label="Contract", fieldtype="Link", options="Contract", read_only=1, no_copy=1, insert_after="project"),
		],
		"Material Request": [
			dict(fieldname="dse_contract", label="Contract", fieldtype="Link", options="Contract", read_only=1, no_copy=1, insert_after="schedule_date"),
			dict(fieldname="dse_project", label="Project", fieldtype="Link", options="Project", read_only=1, no_copy=1, insert_after="dse_contract"),
		],
		"Purchase Order": [
			dict(fieldname="dse_tab_approval", label="Approvals", fieldtype="Tab Break", insert_after="per_received"),
			dict(fieldname="dse_md_decision_by", label="MD Decision By", fieldtype="Link", options="User", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_tab_approval"),
			dict(fieldname="dse_md_decision_on", label="MD Decision On", fieldtype="Datetime", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_md_decision_by"),
			dict(fieldname="dse_md_rejection_reason", label="MD Rejection Reason", fieldtype="Small Text", no_copy=1, insert_after="dse_md_decision_on"),
			dict(fieldname="dse_cb_approval", fieldtype="Column Break", insert_after="dse_md_rejection_reason"),
			dict(fieldname="dse_vendor_decision_by", label="Vendor Decision By", fieldtype="Link", options="User", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_cb_approval"),
			dict(fieldname="dse_vendor_decision_on", label="Vendor Decision On", fieldtype="Datetime", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_vendor_decision_by"),
			dict(fieldname="dse_vendor_rejection_reason", label="Vendor Rejection Reason", fieldtype="Small Text", no_copy=1, insert_after="dse_vendor_decision_on"),
		],
	}
	create_custom_fields(fields, ignore_validate=True, update=True)


def make_property_setters():
	# A construction contract is with a customer by default.
	make_property_setter("Contract", "party_type", "default", "Customer", "Text", validate_fields_for_doctype=False)
	# Let the vendor and the MD print or view a Purchase Order before it is finally submitted.
	if not frappe.db.get_single_value("Print Settings", "allow_print_for_draft"):
		frappe.db.set_single_value("Print Settings", "allow_print_for_draft", 1)


def make_workflow():
	for state, _docstatus, _role, style in PO_STATES:
		if not frappe.db.exists("Workflow State", state):
			frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state, "style": style}).insert(
				ignore_permissions=True
			)
	for action in {t[1] for t in PO_TRANSITIONS}:
		if not frappe.db.exists("Workflow Action Master", action):
			frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
				ignore_permissions=True
			)

	if frappe.db.exists("Workflow", WORKFLOW_NAME):
		workflow = frappe.get_doc("Workflow", WORKFLOW_NAME)
		workflow.states = []
		workflow.transitions = []
	else:
		workflow = frappe.new_doc("Workflow")
		workflow.workflow_name = WORKFLOW_NAME

	workflow.document_type = "Purchase Order"
	workflow.workflow_state_field = "workflow_state"
	workflow.is_active = 1
	workflow.override_status = 0
	workflow.send_email_alert = 0
	for state, docstatus, role, _style in PO_STATES:
		workflow.append("states", {"state": state, "doc_status": str(docstatus), "allow_edit": role})
	for state, action, next_state, role in PO_TRANSITIONS:
		workflow.append(
			"transitions",
			{"state": state, "action": action, "next_state": next_state, "allowed": role, "allow_self_approval": 1},
		)
	workflow.flags.ignore_permissions = True
	workflow.save()


# The module menu, in flow order: (section, [(label, doctype, icon)])
MENU = [
	("1. Customer & Project", [("Customer", "Customer", "users"), ("Project", "Project", "folder")]),
	(
		"2. Specification & Contract",
		[
			("Contract", "Contract", "file-text"),
			("Material Recipe (BOM)", "BOM", "list"),
			("Sales Order", "Sales Order", "receipt"),
		],
	),
	(
		"3. Purchasing",
		[
			("Material Request", "Material Request", "notepad-text"),
			("Purchase Order", "Purchase Order", "shopping-cart"),
			("Purchase Receipt", "Purchase Receipt", "package"),
		],
	),
	("4. Billing", [("Sales Invoice", "Sales Invoice", "file-text"), ("Payment Entry", "Payment Entry", "wallet")]),
	(
		"Masters & Settings",
		[
			("Supplier", "Supplier", "truck"),
			("Item", "Item", "box"),
			("Warehouse", "Warehouse", "warehouse"),
			("Construction Settings", "DSE Settings", "settings"),
		],
	),
]


def make_workspace():
	"""The module's home page: one card of links per stage of the flow."""
	name = "Construction"
	content = []
	if frappe.db.exists("Workspace", name):
		ws = frappe.get_doc("Workspace", name)
		ws.shortcuts = []
		ws.links = []
	else:
		ws = frappe.new_doc("Workspace")
		ws.name = name
		ws.label = name
		ws.title = name
	ws.module = "Construction"
	ws.public = 1
	ws.icon = "organization"
	ws.sequence_id = 1.0

	content.append({"id": "dse_h1", "type": "header", "data": {"text": "<span class='h4'>Start here</span>", "col": 12}})
	for i, (label, doctype) in enumerate([("New / Open Contracts", "Contract"), ("Purchase Orders", "Purchase Order"), ("Purchase Receipts", "Purchase Receipt"), ("Sales Invoices", "Sales Invoice")]):
		ws.append("shortcuts", {"label": label, "type": "DocType", "link_to": doctype, "color": "Blue"})
		content.append({"id": f"dse_s{i}", "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})

	content.append({"id": "dse_h2", "type": "header", "data": {"text": "<span class='h4'>Contract to billing</span>", "col": 12}})
	for i, (section, links) in enumerate(MENU):
		ws.append("links", {"type": "Card Break", "label": section, "hidden": 0, "is_query_report": 0, "link_count": len(links), "onboard": 0})
		for label, doctype, _icon in links:
			ws.append("links", {"type": "Link", "label": label, "link_type": "DocType", "link_to": doctype, "hidden": 0, "is_query_report": 0, "onboard": 0})
		content.append({"id": f"dse_c{i}", "type": "card", "data": {"card_name": section, "col": 4}})

	ws.content = json.dumps(content)
	ws.flags.ignore_permissions = True
	ws.flags.ignore_links = True
	ws.save()
