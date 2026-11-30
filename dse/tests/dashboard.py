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
		"Contracts Signed": frappe.db.count("Contract", {"docstatus": 1}), "Contracts in Draft": frappe.db.count("Contract", {"docstatus": 0}),
	}
	for label, want in expected.items():
		card = frappe.get_doc("Number Card", label)
		got = flt(get_result(card, card.filters_json))
		check(f"card '{label}' = {want:,.0f}", abs(got - flt(want)) < 0.01, f"card shows {got}")
	check("no card title is long enough to be cut off", all(len(label) <= 24 for label in expected))

	# the two lists on the home page: exactly the orders in that state, nothing else
	ws = frappe.get_doc("Workspace", "Construction")
	for ql in ws.quick_lists:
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
	check("graph 'Purchase Orders Approved per Month': year total and this month match", total == a_all and last == a_month == approved if a_all == approved else total == a_all and last == a_month, f"chart {total}/{last} vs {a_all}/{a_month}")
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
	check("page lists every waiting order", len(rows) == md + vendor, f"{len(rows)} rows vs {md + vendor}")
	check("summary: Waiting for MD", summary["Waiting for MD"] == md, str(summary))
	check("summary: Waiting for Vendor", summary["Waiting for Vendor"] == vendor, str(summary))
	check("summary: values add up", abs(summary["Value Waiting for MD"] - value("Pending MD Approval")) < 0.01 and abs(summary["Value Waiting for Vendor"] - value("Pending Vendor Approval")) < 0.01)
	check("chart on the page shows the two counts", out["chart"]["data"]["datasets"][0]["values"] == [md, vendor])
	check("longest wait is listed first", rows == sorted(rows, key=lambda r: r["waiting_since"]))
	only_md = [r for r in report(waiting_on="Managing Director")["result"] if isinstance(r, dict)]
	only_vendor = [r for r in report(waiting_on="Vendor")["result"] if isinstance(r, dict)]
	check("filter 'Managing Director' shows only orders waiting for the MD", len(only_md) == md and all(r["waiting_on"] == "Managing Director" for r in only_md))
	check("filter 'Vendor' shows only orders waiting for the vendor", len(only_vendor) == vendor and all(r["waiting_on"] == "Vendor" for r in only_vendor))
	with_rejected = [r for r in report(include_rejected=1)["result"] if isinstance(r, dict)]
	check("ticking 'show rejected' adds the rejected orders with their reasons", len(with_rejected) == md + vendor + rejected and all(r["reason"] for r in with_rejected if r["waiting_on"].startswith("Office")))
	supplier = frappe.db.get_value("Supplier", {"supplier_name": "Other Demo Supplier"}, "name")
	if supplier:
		n = frappe.db.count("Purchase Order", {"supplier": supplier, "workflow_state": ["in", ["Pending MD Approval", "Pending Vendor Approval"]]})
		check("supplier filter narrows the list", len([r for r in report(supplier=supplier)["result"] if isinstance(r, dict)]) == n)
	check("office staff can open the page", len([r for r in report(user=BUYER)["result"] if isinstance(r, dict)]) == md + vendor)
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
	check("home page has 8 number cards, 6 charts and 2 lists", (len(ws.number_cards), len(ws.charts), len(ws.quick_lists)) == (8, 6, 2), str((len(ws.number_cards), len(ws.charts), len(ws.quick_lists))))
	check("menu links to the pending-approvals page", frappe.db.exists("Sidebar Item", {"parent": "Construction", "link_to": REPORT}))
	failed = results.count(False)
	print(f"\n{len(results) - failed} passed, {failed} failed, {len(results)} checks")
	return {"passed": len(results) - failed, "failed": failed}
