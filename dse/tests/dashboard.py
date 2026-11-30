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
		"Orders Waiting for MD": md, "Orders Waiting for Vendor": vendor, "Orders Approved": approved, "Orders Rejected": rejected,
		"Approved Order Value": value("Approved"),
		"Order Value Awaiting Approval": value("Pending MD Approval") + value("Pending Vendor Approval"),
		"Contracts Signed": frappe.db.count("Contract", {"docstatus": 1}), "Contracts in Draft": frappe.db.count("Contract", {"docstatus": 0}),
	}
	for label, want in expected.items():
		card = frappe.get_doc("Number Card", label)
		got = flt(get_result(card, card.filters_json))
		check(f"card '{label}' = {want:,.0f}", abs(got - flt(want)) < 0.01, f"card shows {got}")

	# charts
	from frappe.desk.doctype.dashboard_chart.dashboard_chart import get as get_chart

	for spec in install.CHARTS:
		try:
			data = get_chart(chart_name=spec["chart_name"], refresh=1)
			ok = bool(data.get("labels")) and bool(data.get("datasets"))
			detail = "no data returned"
			if spec["chart_name"] == "Purchase Orders by Approval Status":
				by = dict(zip(data["labels"], data["datasets"][0]["values"]))
				ok = by.get("Pending MD Approval", 0) == md and by.get("Pending Vendor Approval", 0) == vendor and by.get("Approved", 0) == approved
				detail = str(by)
			check(f"chart '{spec['chart_name']}' draws", ok, detail)
		except Exception as e:
			check(f"chart '{spec['chart_name']}' draws", False, f"{type(e).__name__}: {str(e)[:150]}")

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

	frappe.set_user("Administrator")
	ws = frappe.get_doc("Workspace", "Construction")
	check("home page has 8 number cards, 6 charts and 2 lists", (len(ws.number_cards), len(ws.charts), len(ws.quick_lists)) == (8, 6, 2), str((len(ws.number_cards), len(ws.charts), len(ws.quick_lists))))
	check("menu links to the pending-approvals page", frappe.db.exists("Sidebar Item", {"parent": "Construction", "link_to": REPORT}))
	failed = results.count(False)
	print(f"\n{len(results) - failed} passed, {failed} failed, {len(results)} checks")
	return {"passed": len(results) - failed, "failed": failed}
