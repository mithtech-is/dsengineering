"""Checks that the dashboard and the pending-approvals page show the right numbers.

  bench --site dse.localhost execute dse.tests.dashboard.run
"""

import json

import frappe
from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.query_report import run as run_report
from frappe.utils import flt

from dse.setup import install

REPORT = "Pending Purchase Order Approvals"
MD, BUYER, VENDOR = "md@dse.localhost", "purchase@dse.localhost", "vendor@dse.localhost"


def run():
	results = []

	def check(name, ok, detail=""):
		results.append(ok)
		print(f"  {'ok  ' if ok else 'FAIL'} {name}" + (f"  [{detail}]" if not ok else ""))

	frappe.set_user(MD)
	count = lambda state: frappe.db.count("Purchase Order", {"workflow_state": state})  # noqa: E731
	value = lambda state: flt(frappe.db.sql("select sum(grand_total) from `tabPurchase Order` where workflow_state=%s", state)[0][0])  # noqa: E731
	md, vendor, approved = count("Pending MD Approval"), count("Pending Vendor Approval"), count("Approved")
	rejected = count("Rejected by MD") + count("Rejected by Vendor")

	# number cards
	expected = {
		"Waiting for MD": md, "Waiting for Vendor": vendor, "Approved Orders": approved, "Rejected, with Office": rejected,
		"Approved Value": value("Approved"),
		"Value Awaiting Approval": value("Pending MD Approval") + value("Pending Vendor Approval"),
		"Contracts Signed": frappe.db.count("Contract", {"docstatus": 1}), "Contracts to Sign": frappe.db.count("Contract", {"docstatus": 0}),
		"Approved, To Receive": frappe.db.sql("select count(*) from `tabPurchase Order` where workflow_state='Approved' and docstatus=1 and per_received < 100")[0][0],
		"Signed, Not Yet Ordered": frappe.db.sql("select count(*) from `tabContract` where docstatus=1 and ifnull(dse_material_request,'')=''")[0][0],
	}
	drafts = frappe.db.count("Contract", {"docstatus": 0})
	for label, want in expected.items():
		card = frappe.get_doc("Number Card", label)
		got = flt(get_result(card, card.filters_json))
		check(f"card '{label}' = {want:,.0f}", abs(got - flt(want)) < 0.01, f"card shows {got}")
	check("no card title is long enough to be cut off", all(len(label) <= 24 for label in expected))

	# the two lists on the home page: exactly the orders in that state, nothing else
	ws = frappe.get_doc("Workspace", "Construction")
	for ql in ws.quick_lists:
		if ql.document_type != "Purchase Order" or ql.label not in ("Waiting for MD", "Waiting for Vendor"):
			continue
		state = "Pending MD Approval" if ql.label == "Waiting for MD" else "Pending Vendor Approval"
		raw = json.loads(ql.quick_list_filter)
		listed = frappe.get_list("Purchase Order", filters={k: v for k, v in raw.items()}, fields=["name", "workflow_state"], limit_page_length=0)
		states = {r.workflow_state for r in listed}
		check(f"list '{ql.label}' holds only orders that are '{state}'", raw == {"workflow_state": ["=", state]} and states <= {state} and len(listed) == count(state), f"filter {raw}, states {states}, {len(listed)} rows")

	# charts: every bar and slice compared with the database
	from frappe.desk.doctype.dashboard_chart.dashboard_chart import get as get_chart

	def chart(name, refresh=0):
		data = get_chart(chart_name=name, refresh=refresh)
		return dict(zip(data["labels"], [flt(v) for v in data["datasets"][0]["values"]]))

	def sql_map(query):
		return {str(k): flt(v) for k, v in frappe.db.sql(query)}

	def same(got, want):
		got = {k: v for k, v in got.items() if v}
		want = {k: v for k, v in want.items() if v}
		return got.keys() == want.keys() and all(abs(got[k] - want[k]) < 0.01 for k in want)

	live = "docstatus < 2"
	check("graph 'Purchase Orders by Approval Status': every slice matches",
		same(chart("Purchase Orders by Approval Status"), sql_map(f"select workflow_state, count(*) from `tabPurchase Order` where {live} group by workflow_state")))
	check("graph 'Purchase Order Value by Approval Status': every bar matches",
		same(chart("Purchase Order Value by Approval Status"), sql_map(f"select workflow_state, sum(grand_total) from `tabPurchase Order` where {live} group by workflow_state")))
	check("graph 'Approved Purchase Value by Supplier': every bar matches",
		same(chart("Approved Purchase Value by Supplier"), sql_map("select supplier, sum(grand_total) from `tabPurchase Order` where workflow_state='Approved' and docstatus < 2 group by supplier")))

	def month_total(name):
		data = get_chart(chart_name=name)
		return sum(flt(v) for v in data["datasets"][0]["values"]), flt(data["datasets"][0]["values"][-1])

	year_ago = frappe.utils.add_to_date(frappe.utils.nowdate(), years=-1)
	month_start = frappe.utils.get_first_day(frappe.utils.nowdate())
	n_all = frappe.db.sql(f"select count(*) from `tabPurchase Order` where {live} and transaction_date >= %s", year_ago)[0][0]
	n_month = frappe.db.sql(f"select count(*) from `tabPurchase Order` where {live} and transaction_date >= %s", month_start)[0][0]
	total, last = month_total("Purchase Orders Raised per Month")
	check("graph 'Purchase Orders Raised per Month': year total and this month match", total == n_all and last == n_month, f"chart {total}/{last} vs {n_all}/{n_month}")
	a_all = frappe.db.sql("select count(*) from `tabPurchase Order` where workflow_state='Approved' and docstatus<2 and transaction_date >= %s", year_ago)[0][0]
	a_month = frappe.db.sql("select count(*) from `tabPurchase Order` where workflow_state='Approved' and docstatus<2 and transaction_date >= %s", month_start)[0][0]
	total, last = month_total("Purchase Orders Approved per Month")
	check("graph 'Purchase Orders Approved per Month': year total and this month match", total == a_all and last == a_month, f"chart {total}/{last} vs {a_all}/{a_month}")
	c_all = flt(frappe.db.sql("select sum(dse_total_contract_value) from `tabContract` where docstatus=1 and dse_signed_on >= %s", year_ago)[0][0])
	c_month = flt(frappe.db.sql("select sum(dse_total_contract_value) from `tabContract` where docstatus=1 and dse_signed_on >= %s", month_start)[0][0])
	total, last = month_total("Contract Value Signed per Month")
	check("graph 'Contract Value Signed per Month': year total and this month match", abs(total - c_all) < 0.01 and abs(last - c_month) < 0.01, f"chart {total}/{last} vs {c_all}/{c_month}")
	check("every signed contract has its signing date", frappe.db.count("Contract", {"docstatus": 1, "dse_signed_on": ["is", "not set"]}) == 0)

	# report
	def report(user=MD, **filters):
		frappe.set_user(user)
		return run_report(REPORT, filters=filters, ignore_prepared_report=True)

	out = report()
	rows = [r for r in out["result"] if isinstance(r, dict)]
	summary = {s["label"]: s["value"] for s in out["report_summary"]}
	check("page lists every waiting order and every contract to sign", len(rows) == md + vendor + drafts, f"{len(rows)} rows vs {md + vendor + drafts}")
	check("summary: Contracts to Sign", summary["Contracts to Sign"] == drafts, str(summary))
	check("summary: Waiting for MD", summary["Waiting for MD"] == md, str(summary))
	check("summary: Waiting for Vendor", summary["Waiting for Vendor"] == vendor, str(summary))
	check("summary: values add up", abs(summary["Value Waiting for MD"] - value("Pending MD Approval")) < 0.01 and abs(summary["Value Waiting for Vendor"] - value("Pending Vendor Approval")) < 0.01)
	check("chart on the page shows the three counts", out["chart"]["data"]["datasets"][0]["values"] == [drafts, md, vendor])
	check("longest wait is listed first", rows == sorted(rows, key=lambda r: r["waiting_since"]))
	only_md = [r for r in report(waiting_on="Managing Director")["result"] if isinstance(r, dict)]
	only_vendor = [r for r in report(waiting_on="Vendor")["result"] if isinstance(r, dict)]
	check("filter 'Managing Director' shows only what waits for the MD (orders and contracts)", len(only_md) == md + drafts and all(r["waiting_on"] == "Managing Director" for r in only_md))
	check("filter 'Vendor' shows only orders waiting for the vendor", len(only_vendor) == vendor and all(r["waiting_on"] == "Vendor" for r in only_vendor))
	with_rejected = [r for r in report(include_rejected=1)["result"] if isinstance(r, dict)]
	check("ticking 'show rejected' adds the rejected orders with their reasons", len(with_rejected) == md + vendor + rejected + drafts and all(r["reason"] for r in with_rejected if r["waiting_on"].startswith("Office")))
	supplier = frappe.db.get_value("Supplier", {"supplier_name": "Other Demo Supplier"}, "name")
	if supplier:
		n = frappe.db.count("Purchase Order", {"supplier": supplier, "workflow_state": ["in", ["Pending MD Approval", "Pending Vendor Approval"]]})
		check("supplier filter narrows the list", len([r for r in report(supplier=supplier)["result"] if isinstance(r, dict)]) == n)
	check("office staff can open the page", len([r for r in report(user=BUYER)["result"] if isinstance(r, dict)]) == md + vendor + drafts)
	try:
		report(user=VENDOR)
		check("vendor login cannot open the page", False, "it opened")
	except Exception:
		frappe.clear_messages()
		check("vendor login cannot open the page", True)

	# a new order moves the numbers
	from dse.tests.scenarios import act, new_po, po_api

	before = report()["report_summary"]
	po = new_po()
	act(BUYER, po, "Submit for MD Approval")
	stamp = frappe.db.get_value("Purchase Order", po, "dse_sent_for_approval_on")
	mid = {s["label"]: s["value"] for s in report()["report_summary"]}
	act(MD, po, "Approve")
	after_md = {s["label"]: s["value"] for s in report()["report_summary"]}
	frappe.set_user(VENDOR)
	po_api.vendor_decide(po, "accept")
	frappe.db.commit()
	end = {s["label"]: s["value"] for s in report()["report_summary"]}
	b = {s["label"]: s["value"] for s in before}
	check("sending an order for approval stamps the time", bool(stamp))
	check("a new order adds 1 to 'Waiting for MD'", mid["Waiting for MD"] == b["Waiting for MD"] + 1)
	check("MD approval moves it from MD to vendor", after_md["Waiting for MD"] == b["Waiting for MD"] and after_md["Waiting for Vendor"] == b["Waiting for Vendor"] + 1)
	check("vendor acceptance takes it off the page", end["Waiting for Vendor"] == b["Waiting for Vendor"] and end["Waiting for MD"] == b["Waiting for MD"])

	# graphs must follow the data without anyone pressing refresh
	frappe.set_user(MD)
	before_chart = chart("Purchase Orders by Approval Status")
	po2 = new_po()
	act(BUYER, po2, "Submit for MD Approval")
	frappe.set_user(MD)
	mid_chart = chart("Purchase Orders by Approval Status")
	check("a new order waiting for the MD shows on the status graph straight away", mid_chart.get("Pending MD Approval", 0) == before_chart.get("Pending MD Approval", 0) + 1, f"{before_chart} -> {mid_chart}")
	act(MD, po2, "Approve")
	frappe.set_user(MD)
	end_chart = chart("Purchase Orders by Approval Status")
	check("after MD approval the graph moves it to the vendor slice", end_chart.get("Pending Vendor Approval", 0) == before_chart.get("Pending Vendor Approval", 0) + 1 and end_chart.get("Pending MD Approval", 0) == before_chart.get("Pending MD Approval", 0))
	card_md = flt(get_result(frappe.get_doc("Number Card", "Waiting for MD"), frappe.get_doc("Number Card", "Waiting for MD").filters_json))
	card_vendor = flt(get_result(frappe.get_doc("Number Card", "Waiting for Vendor"), frappe.get_doc("Number Card", "Waiting for Vendor").filters_json))
	page = {s["label"]: s["value"] for s in report()["report_summary"]}
	check("cards, status graph and the pending page all agree with each other", card_md == end_chart.get("Pending MD Approval", 0) == page["Waiting for MD"] and card_vendor == end_chart.get("Pending Vendor Approval", 0) == page["Waiting for Vendor"], f"cards {card_md}/{card_vendor}, graph {end_chart.get('Pending MD Approval')}/{end_chart.get('Pending Vendor Approval')}, page {page['Waiting for MD']}/{page['Waiting for Vendor']}")

	frappe.set_user("Administrator")
	ws = frappe.get_doc("Workspace", "Construction")
	check("home page has 10 number cards, 6 charts and 6 lists", (len(ws.number_cards), len(ws.charts), len(ws.quick_lists)) == (10, 6, 6), str((len(ws.number_cards), len(ws.charts), len(ws.quick_lists))))

	# ---- approved orders stay visible: the page's "Show" filter and the to-receive count
	frappe.set_user(MD)
	to_receive = frappe.db.sql("select count(*) from `tabPurchase Order` where workflow_state='Approved' and docstatus=1 and per_received < 100")[0][0]
	n_approved = frappe.db.count("Purchase Order", {"workflow_state": "Approved", "docstatus": 1})
	n_rejected = count("Rejected by MD") + count("Rejected by Vendor")
	n_md, n_vendor, n_drafts = count("Pending MD Approval"), count("Pending Vendor Approval"), frappe.db.count("Contract", {"docstatus": 0})
	check("the summary always counts approved orders still to receive", {s["label"]: s["value"] for s in report()["report_summary"]}["Approved, To Receive"] == to_receive)
	approved_rows = [r for r in report(show="Approved")["result"] if isinstance(r, dict)]
	check("Show = Approved lists every approved order and nothing else", len(approved_rows) == n_approved and all(r["state"] == "Approved" for r in approved_rows), f"{len(approved_rows)} vs {n_approved}")
	check("approved rows say who approved and who accepted", all(r["md_decision_by"] and r["vendor_decision_by"] for r in approved_rows))
	check("approved rows say whether materials are still to receive", all(("Stores" in r["waiting_on"]) == (r["received_percent"] < 100) for r in approved_rows))
	rejected_rows = [r for r in report(show="Rejected")["result"] if isinstance(r, dict)]
	check("Show = Rejected lists the rejected orders with their reasons", len(rejected_rows) == n_rejected and all(r["reason"] for r in rejected_rows))
	check("Show = All lists everything", len([r for r in report(show="All")["result"] if isinstance(r, dict)]) == n_md + n_vendor + n_rejected + n_approved + n_drafts)
	check("the default view is unchanged: only what is waiting", len([r for r in report()["result"] if isinstance(r, dict)]) == n_md + n_vendor + n_drafts)
	check("menu links to the contract progress page", frappe.db.exists("Sidebar Item", {"parent": "Construction", "link_to": "Contract Progress"}))

	# ---- contract progress: a contract is visible, with the right next step, at every stage
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order

	from dse.api import contract as contract_api
	from dse.api.progress import contract_progress
	from dse.tests.scenarios import customer, new_contract, supplier

	def stage(name):
		frappe.set_user(MD)
		row = [r for r in contract_progress({"include_complete": 1}) if r["contract"] == name]
		return (row[0]["stage"], row[0]["waiting_on"]) if row else (None, None)

	def progress_page(**filters):
		frappe.set_user(MD)
		return [r for r in run_report("Contract Progress", filters=filters, ignore_prepared_report=True)["result"] if isinstance(r, dict)]

	c = new_contract([{"component": "wall", "work_item": "WRK-BRICK230", "nos": 1, "length": 10, "width": 0.23, "height": 3}])
	check("a new draft contract shows as 'to be signed', waiting on the MD", stage(c.name) == ("to_sign", "Managing Director"), str(stage(c.name)))
	check("the draft contract is on the Pending Approvals page", c.name in [r["name"] for r in report()["result"] if isinstance(r, dict)])
	frappe.set_user(MD)
	doc = frappe.get_doc("Contract", c.name)
	doc.submit()
	frappe.db.commit()
	check("submitting marks the contract signed (status no longer Unsigned)", doc.is_signed == 1 and doc.status != "Unsigned" and bool(doc.signee), f"{doc.is_signed} {doc.status}")
	check("signed with nothing raised: 'ordering not started', waiting on the office", stage(c.name) == ("to_order", "Office"), str(stage(c.name)))
	check("the signed contract has left the Pending Approvals page", c.name not in [r["name"] for r in report()["result"] if isinstance(r, dict)])
	check("it is on the Contract Progress page with a next step", any(r["contract"] == c.name and "Sales Order" in r["next_step"] for r in progress_page()))
	so = frappe.get_doc("Sales Order", contract_api.make_sales_order(c.name))
	so.submit()
	check("sales order only: still 'ordering not started'", stage(c.name)[0] == "to_order")
	frappe.set_user(BUYER)
	mr = frappe.get_doc("Material Request", contract_api.make_material_request(c.name))
	check("material request in draft: still with the office", stage(c.name)[0] == "to_order")
	frappe.set_user(BUYER)
	mr.submit()
	frappe.db.commit()
	check("material request submitted: 'purchase order pending'", stage(c.name) == ("to_raise_po", "Office"), str(stage(c.name)))
	frappe.set_user(BUYER)
	po_doc = make_purchase_order(mr.name)
	po_doc.supplier = supplier()
	po_doc.schedule_date = frappe.utils.add_days(frappe.utils.nowdate(), 7)
	for item in po_doc.items:
		item.schedule_date = po_doc.schedule_date
	po_doc.insert()
	frappe.db.commit()
	check("purchase order drafted: 'with office'", stage(c.name) == ("po_with_office", "Office"), str(stage(c.name)))
	act(BUYER, po_doc.name, "Submit for MD Approval")
	check("sent for approval: waiting on the MD", stage(c.name) == ("po_with_md", "Managing Director"), str(stage(c.name)))
	act(MD, po_doc.name, "Approve")
	check("MD approved: waiting on the vendor", stage(c.name) == ("po_with_vendor", "Vendor"), str(stage(c.name)))
	frappe.set_user(VENDOR)
	po_api.vendor_decide(po_doc.name, "reject", "No stock.")
	frappe.db.commit()
	check("vendor rejected: back with the office", stage(c.name) == ("po_with_office", "Office"), str(stage(c.name)))
	act(BUYER, po_doc.name, "Revise")
	act(BUYER, po_doc.name, "Submit for MD Approval")
	act(MD, po_doc.name, "Approve")
	frappe.set_user(VENDOR)
	po_api.vendor_decide(po_doc.name, "accept")
	frappe.db.commit()
	check("vendor accepted: materials to receive, waiting on stores", stage(c.name) == ("to_receive", "Stores"), str(stage(c.name)))
	frappe.set_user(MD)
	pr = make_purchase_receipt(po_doc.name)
	pr.insert()
	pr.submit()
	frappe.db.commit()
	check("received: customer to be billed, waiting on accounts", stage(c.name) == ("to_bill", "Accounts"), str(stage(c.name)))
	frappe.set_user(MD)
	si = make_sales_invoice(so.name)
	si.insert()
	si.submit()
	frappe.db.commit()
	check("invoiced: payment pending", stage(c.name) == ("to_collect", "Accounts"), str(stage(c.name)))
	frappe.set_user(MD)
	pe = get_payment_entry("Sales Invoice", si.name)
	pe.reference_no, pe.reference_date = "TEST-PROGRESS", frappe.utils.nowdate()
	pe.insert()
	pe.submit()
	frappe.db.commit()
	check("paid: complete", stage(c.name)[0] == "complete", str(stage(c.name)))
	check("completed contracts are hidden unless asked for", c.name not in [r["contract"] for r in progress_page()] and c.name in [r["contract"] for r in progress_page(include_complete=1)])
	check("the 'Waiting On' filter narrows the page", all(r["waiting_on"] == "Office" for r in progress_page(waiting_on="Office")))
	try:
		frappe.set_user(VENDOR)
		run_report("Contract Progress", filters={}, ignore_prepared_report=True)
		check("vendor login cannot open Contract Progress", False, "it opened")
	except Exception:
		frappe.clear_messages()
		check("vendor login cannot open Contract Progress", True)
	frappe.set_user("Administrator")
	check("menu links to the pending-approvals page", frappe.db.exists("Sidebar Item", {"parent": "Construction", "link_to": REPORT}))
	failed = results.count(False)
	print(f"\n{len(results) - failed} passed, {failed} failed, {len(results)} checks")
	return {"passed": len(results) - failed, "failed": failed}
