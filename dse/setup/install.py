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
	backfill_signed_contracts()
	make_dashboard()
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
			dict(fieldname="dse_project", label="Project", fieldtype="Link", options="Project", allow_on_submit=1, insert_after="dse_company"),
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
			dict(
				fieldname="dse_signed_on",
				label="Signed (Submitted) On",
				fieldtype="Date",
				read_only=1,
				no_copy=1,
				allow_on_submit=1,
				insert_after="dse_total_contract_value",
				description="Set when the contract is submitted. The dashboard counts contract value in this month.",
			),
			# --- Drawings
			dict(fieldname="dse_tab_drawings", label="Drawings", fieldtype="Tab Break", insert_after="dse_signed_on"),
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
			dict(fieldname="dse_sent_for_approval_on", label="Sent for Approval On", fieldtype="Datetime", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_tab_approval"),
			dict(fieldname="dse_md_decision_by", label="MD Decision By", fieldtype="Link", options="User", read_only=1, no_copy=1, allow_on_submit=1, insert_after="dse_sent_for_approval_on"),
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
		"Reports",
		[
			("Contract Progress", "Contract Progress", "list-checks"),
			("Purchase Order Approvals", "Pending Purchase Order Approvals", "clock"),
		],
	),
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


def backfill_signed_contracts():
	"""Contracts submitted before submitting counted as signing: mark them signed too, so
	they stop showing as Unsigned."""
	from frappe.utils import get_datetime

	for name in frappe.get_all("Contract", filters={"docstatus": 1, "is_signed": 0}, pluck="name"):
		doc = frappe.get_doc("Contract", name)
		doc.is_signed = 1
		doc.signee = doc.signee or doc.party_full_name or doc.party_name
		doc.signed_on = doc.signed_on or get_datetime(doc.dse_signed_on or doc.modified)
		doc.update_contract_status()
		for field in ("is_signed", "signee", "signed_on", "status"):
			doc.db_set(field, doc.get(field), update_modified=False)


PO = "Purchase Order"
REPORTS = {"Pending Purchase Order Approvals", "Contract Progress"}


def _po_state(*states):
	if len(states) == 1:
		return [[PO, "workflow_state", "=", states[0], False]]
	return [[PO, "workflow_state", "in", list(states), False]]


# Number cards on the home page: (label, doctype, function, sum field, filters, colour)
NUMBER_CARDS = [
	("Waiting for MD", PO, "Count", None, _po_state("Pending MD Approval"), "#f59e0b"),
	("Waiting for Vendor", PO, "Count", None, _po_state("Pending Vendor Approval"), "#3b82f6"),
	("Approved Orders", PO, "Count", None, _po_state("Approved"), "#16a34a"),
	("Rejected, with Office", PO, "Count", None, _po_state("Rejected by MD", "Rejected by Vendor"), "#dc2626"),
	("Approved Value", PO, "Sum", "grand_total", _po_state("Approved"), "#16a34a"),
	("Value Awaiting Approval", PO, "Sum", "grand_total", _po_state("Pending MD Approval", "Pending Vendor Approval"), "#f59e0b"),
	(
		"Approved, To Receive", PO, "Count", None,
		[[PO, "workflow_state", "=", "Approved", False], [PO, "per_received", "<", 100, False]], "#16a34a",
	),
	("Contracts Signed", "Contract", "Count", None, [["Contract", "docstatus", "=", 1, False]], "#16a34a"),
	("Contracts to Sign", "Contract", "Count", None, [["Contract", "docstatus", "=", 0, False]], "#f59e0b"),
	(
		"Signed, Not Yet Ordered", "Contract", "Count", None,
		[["Contract", "docstatus", "=", 1, False], ["Contract", "dse_material_request", "is", "not set", False]], "#dc2626",
	),
]

OLD_NUMBER_CARDS = [
	"Contracts in Draft",
	"Orders Waiting for MD", "Orders Waiting for Vendor", "Orders Approved", "Orders Rejected",
	"Approved Order Value", "Order Value Awaiting Approval",
]

# Charts on the home page. Each dict is the Dashboard Chart's own fields.
CHARTS = [
	dict(
		chart_name="Purchase Orders by Approval Status", chart_type="Group By", document_type=PO, type="Donut",
		group_by_based_on="workflow_state", group_by_type="Count", filters_json="[]",
	),
	dict(
		chart_name="Purchase Order Value by Approval Status", chart_type="Group By", document_type=PO, type="Bar",
		group_by_based_on="workflow_state", group_by_type="Sum", aggregate_function_based_on="grand_total", filters_json="[]",
	),
	dict(
		chart_name="Purchase Orders Approved per Month", chart_type="Count", document_type=PO, type="Bar", timeseries=1,
		based_on="transaction_date", timespan="Last Year", time_interval="Monthly", color="#16a34a",
		filters_json=json.dumps(_po_state("Approved")),
	),
	dict(
		chart_name="Purchase Orders Raised per Month", chart_type="Count", document_type=PO, type="Line", timeseries=1,
		based_on="transaction_date", timespan="Last Year", time_interval="Monthly", filters_json="[]",
	),
	dict(
		chart_name="Approved Purchase Value by Supplier", chart_type="Group By", document_type=PO, type="Bar",
		group_by_based_on="supplier", group_by_type="Sum", aggregate_function_based_on="grand_total", number_of_groups=8,
		filters_json=json.dumps(_po_state("Approved")),
	),
	dict(
		chart_name="Contract Value Signed per Month", chart_type="Sum", document_type="Contract", type="Bar", timeseries=1,
		based_on="dse_signed_on", value_based_on="dse_total_contract_value", timespan="Last Year", time_interval="Monthly",
		color="#3b82f6", filters_json=json.dumps([["Contract", "docstatus", "=", 1, False]]),
	),
]

# Lists on the home page: (label, doctype, filters). Quick lists take a {field: [operator, value]} dict.
QUICK_LISTS = [
	("Waiting for MD", PO, {"workflow_state": ["=", "Pending MD Approval"]}),
	("Waiting for Vendor", PO, {"workflow_state": ["=", "Pending Vendor Approval"]}),
	("Approved, to receive", PO, {"workflow_state": ["=", "Approved"], "per_received": ["<", 100]}),
	("Rejected, back with office", PO, {"workflow_state": ["in", ["Rejected by MD", "Rejected by Vendor"]]}),
]

# Contract lists on the home page, so a contract is visible from the moment it is created.
CONTRACT_LISTS = [
	("Contracts to sign", "Contract", {"docstatus": ["=", 0]}),
	("Signed, purchasing not started", "Contract", {"docstatus": ["=", 1], "dse_material_request": ["is", "not set"]}),
]


def make_dashboard():
	"""Number cards and charts for the Construction home page."""
	# Contracts signed before the signed-on date existed: use the day they were submitted.
	frappe.db.sql("update `tabContract` set dse_signed_on = date(modified) where docstatus = 1 and dse_signed_on is null")
	# Cards from earlier versions that were renamed.
	for old in OLD_NUMBER_CARDS:
		if frappe.db.exists("Number Card", old):
			frappe.delete_doc("Number Card", old, force=True, ignore_permissions=True)

	for label, doctype, function, sum_field, filters, color in NUMBER_CARDS:
		card = frappe.get_doc("Number Card", label) if frappe.db.exists("Number Card", label) else frappe.new_doc("Number Card")
		card.update(
			dict(
				label=label, type="Document Type", document_type=doctype, function=function,
				aggregate_function_based_on=sum_field, filters_json=json.dumps(filters), is_public=1,
				show_percentage_stats=0, color=color, module="Construction",
			)
		)
		card.flags.ignore_permissions = True
		card.save()

	for spec in CHARTS:
		name = spec["chart_name"]
		chart = frappe.get_doc("Dashboard Chart", name) if frappe.db.exists("Dashboard Chart", name) else frappe.new_doc("Dashboard Chart")
		chart.update(dict(is_public=1, module="Construction", **spec))
		chart.flags.ignore_permissions = True
		chart.save()

	from dse.api.dashboard import clear_all

	clear_all()


def make_workspace():
	"""The module's home page: approval counts, lists, charts, then links for each stage."""
	name = "Construction"
	if frappe.db.exists("Workspace", name):
		ws = frappe.get_doc("Workspace", name)
		for table in ("shortcuts", "links", "number_cards", "charts", "quick_lists"):
			ws.set(table, [])
	else:
		ws = frappe.new_doc("Workspace")
		ws.name = name
		ws.label = name
		ws.title = name
	ws.module = "Construction"
	ws.public = 1
	ws.icon = "organization"
	ws.sequence_id = 1.0

	content = []
	counter = iter(range(1000))

	def block(kind, data):
		content.append({"id": f"dse_{next(counter)}", "type": kind, "data": data})

	def header(text):
		block("header", {"text": f"<span class='h4'>{text}</span>", "col": 12})

	header("Purchase order approvals")
	for label, *_rest in NUMBER_CARDS[:4]:
		ws.append("number_cards", {"number_card_name": label, "label": label})
		block("number_card", {"number_card_name": label, "col": 3})
	for label, *_rest in NUMBER_CARDS[4:7]:
		ws.append("number_cards", {"number_card_name": label, "label": label})
		block("number_card", {"number_card_name": label, "col": 3})

	header("Contracts")
	for label, *_rest in NUMBER_CARDS[7:]:
		ws.append("number_cards", {"number_card_name": label, "label": label})
		block("number_card", {"number_card_name": label, "col": 3})
	ws.append("shortcuts", {"label": "Contract Progress (every contract)", "type": "Report", "link_to": "Contract Progress", "color": "Blue", "report_ref_doctype": "Contract"})
	block("shortcut", {"shortcut_name": "Contract Progress (every contract)", "col": 3})
	for label, doctype, filters in CONTRACT_LISTS:
		ws.append("quick_lists", {"label": label, "document_type": doctype, "quick_list_filter": json.dumps(filters)})
		block("quick_list", {"quick_list_name": label, "col": 6})

	header("Shortcuts")

	ws.append("shortcuts", {"label": "Purchase Order Approvals", "type": "Report", "link_to": "Pending Purchase Order Approvals", "color": "Orange", "report_ref_doctype": PO})
	block("shortcut", {"shortcut_name": "Purchase Order Approvals", "col": 3})
	for label, doctype in [("Contracts", "Contract"), ("Purchase Orders", PO), ("Purchase Receipts", "Purchase Receipt")]:
		ws.append("shortcuts", {"label": label, "type": "DocType", "link_to": doctype, "color": "Blue"})
		block("shortcut", {"shortcut_name": label, "col": 3})

	header("Purchase orders right now")
	for label, doctype, filters in QUICK_LISTS:
		ws.append("quick_lists", {"label": label, "document_type": doctype, "quick_list_filter": json.dumps(filters)})
		block("quick_list", {"quick_list_name": label, "col": 6})

	header("Insights")
	for i, spec in enumerate(CHARTS):
		ws.append("charts", {"chart_name": spec["chart_name"], "label": spec["chart_name"]})
		block("chart", {"chart_name": spec["chart_name"], "col": 6})

	header("Contract to billing")
	for section, links in MENU:
		ws.append("links", {"type": "Card Break", "label": section, "hidden": 0, "is_query_report": 0, "link_count": len(links), "onboard": 0})
		for label, target, _icon in links:
			is_report = target in REPORTS
			ws.append(
				"links",
				{
					"type": "Link", "label": label, "link_type": "Report" if is_report else "DocType", "link_to": target,
					"hidden": 0, "is_query_report": 1 if is_report else 0, "onboard": 0,
				},
			)
		block("card", {"card_name": section, "col": 4})

	ws.content = json.dumps(content)
	ws.flags.ignore_permissions = True
	ws.flags.ignore_links = True
	ws.save()
