"""End-to-end walk through the 12-step flow with the demo users.

  bench --site dse.localhost execute dse.tests.flow.run

Creates real documents on the site (a contract, orders, a receipt, an invoice) so the
flow can also be inspected in the browser afterwards.
"""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, flt, nowdate

MD, BUYER, VENDOR = "md@dse.localhost", "purchase@dse.localhost", "vendor@dse.localhost"
log = []


def step(text):
	frappe.db.commit()
	log.append(text)
	print("  ok  " + text)


def expect_failure(label, fn):
	try:
		fn()
	except Exception as e:
		frappe.db.rollback()
		frappe.clear_messages()
		step(f"{label} -> correctly blocked ({type(e).__name__})")
		return
	raise AssertionError(f"{label} should have been blocked but went through")


def act(user, po_name, action):
	frappe.set_user(user)
	doc = apply_workflow(frappe.get_doc("Purchase Order", po_name), action)
	frappe.db.commit()
	return doc


def run():
	from dse.api import contract as contract_api
	from dse.api.purchase_order import pending_orders_for_vendor, vendor_decide

	frappe.set_user("Administrator")
	company = "DS Engineering"
	customer = frappe.db.get_value("Customer", {"customer_name": "Demo Customer (Residence)"}, "name")
	supplier = frappe.db.get_value("Supplier", {"supplier_name": "Demo Building Supplies"}, "name")
	assert customer and supplier, "run dse.setup.company.make_demo_parties first"

	# 1. Customer and project
	frappe.set_user(BUYER)
	project = frappe.get_doc({"doctype": "Project", "project_name": f"Demo Residence {frappe.generate_hash(length=5)}", "company": company, "customer": customer}).insert()
	step(f"1. Project {project.name} for customer {customer}")

	# 2. Site specification with dimensions and a drawing
	drawing = frappe.get_doc({"doctype": "File", "file_name": "ground-floor-plan.txt", "content": "placeholder drawing for the flow test", "is_private": 1}).insert()
	contract = frappe.get_doc(
		{
			"doctype": "Contract", "party_type": "Customer", "party_name": customer, "dse_company": company,
			"dse_project": project.name, "dse_site_address": "Plot 12, Demo Layout", "start_date": nowdate(),
			"end_date": add_days(nowdate(), 120), "contract_terms": "Construction as per the attached specification and drawings.",
			"dse_scope": "Four brick walls 6 m long, 3 m high, 230 mm thick with one door opening; PCC bed; plaster both faces of two walls.",
			"dse_specification": [
				{"component": "Perimeter walls", "work_item": "WRK-BRICK230", "nos": 4, "length": 6, "width": 0.23, "height": 3},
				{"component": "Door opening", "work_item": "WRK-BRICK230", "nos": 1, "length": 1.0, "width": 0.23, "height": 2.1, "is_deduction": 1},
				{"component": "PCC bed", "work_item": "WRK-PCC148", "nos": 1, "length": 10, "width": 8, "height": 0.1},
				{"component": "Wall plaster", "work_item": "WRK-PLAST12", "nos": 4, "length": 6, "height": 3},
			],
			"dse_drawings": [{"drawing_no": "A-101", "title": "Ground floor plan", "drawing_type": "Plan", "revision": "0", "file": drawing.file_url}],
		}
	).insert()
	rows = {r.component: r for r in contract.dse_specification}
	assert flt(rows["Perimeter walls"].quantity, 3) == 16.56, rows["Perimeter walls"].quantity
	assert flt(rows["Door opening"].quantity, 3) == -0.483
	assert flt(rows["PCC bed"].quantity, 3) == 8.0
	assert flt(rows["Wall plaster"].quantity, 3) == 72.0
	step(f"2. Contract {contract.name}: quantities 16.56 m3 walls, -0.483 m3 opening, 8 m3 PCC, 72 m2 plaster; 1 drawing attached")

	# 3. Draft BOM (calculated on save)
	mats = {m.item_code: m for m in contract.dse_materials}
	net_brickwork = 16.56 - 0.483
	assert contract.dse_bom_status == "Draft"
	assert abs(mats["MAT-BRICK"].net_qty - net_brickwork * 500) < 0.01, mats["MAT-BRICK"].net_qty
	assert mats["MAT-BRICK"].qty == float(__import__("math").ceil(net_brickwork * 500 * 1.05)), mats["MAT-BRICK"].qty
	cement_net = net_brickwork * 1.26 + 8 * 3.4 + 72 * 0.09
	assert abs(mats["MAT-CEMENT"].net_qty - cement_net) < 0.01, (mats["MAT-CEMENT"].net_qty, cement_net)
	step(f"3. Draft BOM: {len(mats)} materials; bricks net {mats['MAT-BRICK'].net_qty:.0f} -> buy {mats['MAT-BRICK'].qty:.0f}; cement buy {mats['MAT-CEMENT'].qty:.0f} bags; material cost {contract.dse_total_material_cost:,.0f}")

	expect_failure("Material Request before the contract is signed", lambda: contract_api.make_material_request(contract.name))

	# 4-5. Sign the contract: BOM becomes final; create the Sales Order
	frappe.set_user(MD)
	contract = frappe.get_doc("Contract", contract.name)
	contract.submit()
	assert contract.dse_bom_status == "Final"
	so_name = contract_api.make_sales_order(contract.name)
	so = frappe.get_doc("Sales Order", so_name)
	so.submit()
	frappe.db.commit()
	step(f"4-5. Contract signed, BOM final; Sales Order {so.name} total {so.grand_total:,.0f} (contract value {contract.dse_total_contract_value:,.0f})")
	expect_failure("Second Sales Order for the same contract", lambda: contract_api.make_sales_order(contract.name))

	# 6. Material Request from the final BOM
	frappe.set_user(BUYER)
	mr = frappe.get_doc("Material Request", contract_api.make_material_request(contract.name))
	assert len(mr.items) == len(contract.dse_materials)
	mr.submit()
	frappe.db.commit()
	step(f"6. Material Request {mr.name} with {len(mr.items)} lines, submitted")

	# 7. Purchase Order from the Material Request
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order

	po = make_purchase_order(mr.name)
	po.supplier = supplier
	po.schedule_date = add_days(nowdate(), 7)
	for item in po.items:
		item.schedule_date = po.schedule_date
	po.insert()
	frappe.db.commit()
	assert po.workflow_state == "Draft", po.workflow_state
	step(f"7. Purchase Order {po.name} drafted for {supplier}, total {po.grand_total:,.0f}")

	# 8. Approval 1: MD
	expect_failure("Buyer approving as MD", lambda: (act(BUYER, po.name, "Submit for MD Approval"), act(BUYER, po.name, "Approve")))
	frappe.set_user(BUYER)
	if frappe.db.get_value("Purchase Order", po.name, "workflow_state") == "Draft":
		act(BUYER, po.name, "Submit for MD Approval")
	assert frappe.db.get_value("Purchase Order", po.name, "workflow_state") == "Pending MD Approval"
	expect_failure("MD rejecting without a reason", lambda: act(MD, po.name, "Reject"))
	frappe.set_user(MD)
	frappe.db.set_value("Purchase Order", po.name, "dse_md_rejection_reason", "Cement rate is above the agreed price.")
	doc = act(MD, po.name, "Reject")
	assert doc.workflow_state == "Rejected by MD" and doc.dse_md_decision_by == MD
	step("8a. MD rejected with a reason -> Rejected by MD")
	act(BUYER, po.name, "Revise")
	act(BUYER, po.name, "Submit for MD Approval")
	doc = act(MD, po.name, "Approve")
	assert doc.workflow_state == "Pending Vendor Approval" and doc.docstatus == 0
	step("8b. Buyer revised and resubmitted; MD approved -> Pending Vendor Approval (order sent to vendor)")

	# Receipt must be impossible until the vendor accepts
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	def early_receipt():
		frappe.set_user(MD)
		pr = make_purchase_receipt(po.name)
		pr.insert()
		pr.submit()

	expect_failure("Purchase Receipt before vendor approval", early_receipt)

	# 10. Approval 2: vendor
	frappe.set_user(VENDOR)
	pending = pending_orders_for_vendor()
	assert [p["name"] for p in pending] == [po.name] or po.name in [p["name"] for p in pending]
	expect_failure("Vendor rejecting without a reason", lambda: vendor_decide(po.name, "reject", ""))
	frappe.set_user(BUYER)
	expect_failure("Non-vendor user deciding for the vendor on the portal", lambda: vendor_decide(po.name, "accept"))
	frappe.set_user(VENDOR)
	out = vendor_decide(po.name, "reject", "Cannot deliver bricks before the 20th.")
	frappe.db.commit()
	assert out["workflow_state"] == "Rejected by Vendor"
	step("10a. Vendor rejected on the portal with a reason -> Rejected by Vendor")
	act(BUYER, po.name, "Revise")
	act(BUYER, po.name, "Submit for MD Approval")
	act(MD, po.name, "Approve")
	frappe.set_user(VENDOR)
	out = vendor_decide(po.name, "accept")
	frappe.db.commit()
	doc = frappe.get_doc("Purchase Order", po.name)
	assert doc.workflow_state == "Approved" and doc.docstatus == 1 and doc.dse_vendor_decision_by == VENDOR
	step(f"10b. Revised, MD approved again, vendor accepted -> Approved, order submitted (status {doc.status})")

	# 11. Purchase receipt
	frappe.set_user(MD)
	pr = make_purchase_receipt(po.name)
	pr.insert()
	pr.submit()
	frappe.db.commit()
	bricks = frappe.db.get_value("Bin", {"item_code": "MAT-BRICK", "warehouse": pr.items[0].warehouse}, "actual_qty")
	step(f"11. Purchase Receipt {pr.name} submitted; bricks in stock: {bricks:.0f}; PO received {frappe.db.get_value('Purchase Order', po.name, 'per_received'):.0f}%")

	# 12. Customer bill
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

	si = make_sales_invoice(so.name)
	si.insert()
	si.submit()
	frappe.db.commit()
	step(f"12. Sales Invoice {si.name} submitted, total {si.grand_total:,.0f}")

	frappe.set_user("Administrator")
	print(f"\nALL {len(log)} CHECKS PASSED")
	return {"contract": contract.name, "sales_order": so.name, "material_request": mr.name, "purchase_order": po.name, "purchase_receipt": pr.name, "sales_invoice": si.name}
