"""One-off site setup, run by hand with bench execute.

  bench --site dse.localhost execute dse.setup.company.run_setup_wizard
  bench --site dse.localhost execute dse.setup.company.seed_masters
  bench --site dse.localhost execute dse.setup.company.make_demo_parties

`seed_masters` loads SAMPLE materials, work items and recipes so the flow can be tried
straight away. The quantities per unit are common rules of thumb, not DS Engineering's
own consumption figures: review every BOM before using it on a real job.
"""

import frappe
from frappe.utils import flt, random_string

COMPANY = "DS Engineering"
ABBR = "DSE"


def run_setup_wizard():
	"""Complete ERPNext's setup wizard: company, India, INR, April-March fiscal year."""
	if frappe.db.exists("Company", COMPANY):
		print("Company already exists; setup wizard skipped.")
		return
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = frappe.utils.getdate().year if frappe.utils.getdate().month >= 4 else frappe.utils.getdate().year - 1
	setup_complete(
		{
			"language": "English",
			"country": "India",
			"timezone": "Asia/Kolkata",
			"currency": "INR",
			"full_name": "Administrator",
			"email": "admin@dse.localhost",
			"company_name": COMPANY,
			"company_abbr": ABBR,
			"chart_of_accounts": "India - Chart of Accounts",
			"fy_start_date": f"{year}-04-01",
			"fy_end_date": f"{year + 1}-03-31",
			"setup_demo": 0,
		}
	)
	frappe.db.commit()
	print("Setup wizard completed for", COMPANY)


# ---------------------------------------------------------------- sample masters

# Bag is not a whole-number UOM in ERPNext terms, because recipes need fractions of a bag
# per unit of work. The bill of materials still rounds bags up when buying (see WHOLE_UNITS).
UOMS = [("Nos", 1), ("Bag", 0), ("Kg", 0), ("Cubic Meter", 0), ("Square Meter", 0), ("Meter", 0)]

# (code, name, uom, buying rate in INR)
MATERIALS = [
	("MAT-BRICK", "Red Clay Brick 230x110x75", "Nos", 9.0),
	("MAT-CEMENT", "Cement OPC 53 Grade (50 kg bag)", "Bag", 420.0),
	("MAT-SAND", "River Sand", "Cubic Meter", 2400.0),
	("MAT-AGG20", "Coarse Aggregate 20 mm", "Cubic Meter", 1800.0),
	("MAT-STEEL", "TMT Steel Bar Fe500", "Kg", 68.0),
]

# (code, name, uom, selling rate, [(material, qty per unit, waste %)])
WORK_ITEMS = [
	("WRK-BRICK230", "Brickwork 230 mm in CM 1:6", "Cubic Meter", 7500.0,
		[("MAT-BRICK", 500, 5), ("MAT-CEMENT", 1.26, 2), ("MAT-SAND", 0.27, 5)]),
	("WRK-PCC148", "Plain Cement Concrete 1:4:8", "Cubic Meter", 6000.0,
		[("MAT-CEMENT", 3.4, 2), ("MAT-SAND", 0.47, 5), ("MAT-AGG20", 0.94, 5)]),
	("WRK-RCCM20", "Reinforced Cement Concrete M20", "Cubic Meter", 14500.0,
		[("MAT-CEMENT", 8.0, 2), ("MAT-SAND", 0.42, 5), ("MAT-AGG20", 0.84, 5), ("MAT-STEEL", 80, 3)]),
	("WRK-PLAST12", "Cement Plaster 12 mm in CM 1:6", "Square Meter", 320.0,
		[("MAT-CEMENT", 0.09, 2), ("MAT-SAND", 0.015, 5)]),
]


def _ensure(doctype, name, **values):
	if frappe.db.exists(doctype, name):
		return frappe.get_doc(doctype, name)
	doc = frappe.get_doc({"doctype": doctype, **values})
	doc.insert(ignore_permissions=True)
	return doc


def seed_masters():
	company = frappe.db.get_single_value("Global Defaults", "default_company") or COMPANY
	for uom, whole in UOMS:
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom, "must_be_whole_number": whole}).insert(ignore_permissions=True)
		else:
			frappe.db.set_value("UOM", uom, "must_be_whole_number", whole)

	root_group = frappe.db.get_value("Item Group", {"is_group": 1, "parent_item_group": ["in", ["", None]]}, "name") or "All Item Groups"
	for group in ("Construction Materials", "Construction Work Items"):
		_ensure("Item Group", group, item_group_name=group, parent_item_group=root_group, is_group=0)

	buying_list = frappe.db.get_value("Price List", {"buying": 1, "enabled": 1}, "name")
	selling_list = frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name")
	warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0, "warehouse_name": "Stores"}, "name")

	for code, name, uom, rate in MATERIALS:
		_ensure(
			"Item", code, item_code=code, item_name=name, item_group="Construction Materials", stock_uom=uom,
			is_stock_item=1, is_purchase_item=1, is_sales_item=0, valuation_rate=rate, description=name,
			item_defaults=[{"company": company, "default_warehouse": warehouse}],
		)
		if buying_list and not frappe.db.exists("Item Price", {"item_code": code, "price_list": buying_list}):
			frappe.get_doc({"doctype": "Item Price", "item_code": code, "price_list": buying_list, "price_list_rate": rate}).insert(ignore_permissions=True)

	for code, name, uom, rate, recipe in WORK_ITEMS:
		_ensure(
			"Item", code, item_code=code, item_name=name, item_group="Construction Work Items", stock_uom=uom,
			is_stock_item=0, is_sales_item=1, is_purchase_item=0, standard_rate=rate,
			description=f"{name} (SAMPLE recipe - verify before use)",
		)
		if selling_list and not frappe.db.exists("Item Price", {"item_code": code, "price_list": selling_list}):
			frappe.get_doc({"doctype": "Item Price", "item_code": code, "price_list": selling_list, "price_list_rate": rate}).insert(ignore_permissions=True)
		if frappe.db.exists("BOM", {"item": code, "docstatus": 1}):
			continue
		bom = frappe.new_doc("BOM")
		bom.item = code
		bom.company = company
		bom.quantity = 1
		bom.is_active = 1
		bom.is_default = 1
		bom.rm_cost_as_per = "Price List"
		bom.buying_price_list = buying_list
		bom.currency = "INR"
		for material, qty, waste in recipe:
			bom.append("items", {"item_code": material, "qty": qty, "dse_waste_percent": waste})
		bom.insert(ignore_permissions=True)
		bom.submit()

	settings = frappe.get_doc("DSE Settings")
	if not settings.default_warehouse and warehouse:
		settings.default_warehouse = warehouse
		settings.save(ignore_permissions=True)
	frappe.db.commit()
	print("Sample masters ready:", len(MATERIALS), "materials,", len(WORK_ITEMS), "work items with BOMs")


# ---------------------------------------------------------------- demo people

DEMO_USERS = [
	# (email, first name, roles, is website user)
	("md@dse.localhost", "Managing Director",
		["Managing Director", "Purchase Manager", "Purchase User", "Sales Manager", "Sales User", "Stock Manager",
		 "Stock User", "Projects Manager", "Accounts Manager", "Item Manager", "Manufacturing Manager"], False),
	("purchase@dse.localhost", "Purchase Officer",
		# Sales Manager is what lets office staff create a Contract with a Customer in ERPNext.
		["Purchase User", "Sales Manager", "Sales User", "Stock User", "Projects User", "Manufacturing User", "Item Manager"], False),
	("vendor@dse.localhost", "Demo Vendor", ["Supplier"], True),
]


def make_demo_parties():
	"""A demo customer, supplier and three logins to try the flow. Prints nothing secret:
	the generated passwords are returned so the caller can store them in a private file."""
	passwords = {}
	for email, first_name, roles, website in DEMO_USERS:
		if frappe.db.exists("User", email):
			frappe.get_doc("User", email).add_roles(*roles)
			continue
		password = random_string(14)
		user = frappe.get_doc(
			{
				"doctype": "User", "email": email, "first_name": first_name, "send_welcome_email": 0,
				"user_type": "Website User" if website else "System User", "new_password": password,
				"roles": [{"role": role} for role in roles],
			}
		)
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
		passwords[email] = password

	customer_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
	territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
	supplier_group = frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
	if not frappe.db.exists("Customer", {"customer_name": "Demo Customer (Residence)"}):
		frappe.get_doc({"doctype": "Customer", "customer_name": "Demo Customer (Residence)", "customer_type": "Individual",
			"customer_group": customer_group, "territory": territory}).insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", {"supplier_name": "Demo Building Supplies"}):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": "Demo Building Supplies", "supplier_group": supplier_group,
			"portal_users": [{"user": "vendor@dse.localhost"}]}).insert(ignore_permissions=True)
	frappe.db.commit()
	return passwords


def make_demo_parties_to_file(path: str):
	"""Create the demo parties and append the generated logins to a private file,
	so the passwords never reach the terminal or a log."""
	passwords = make_demo_parties()
	if passwords:
		with open(path, "a") as f:
			f.write("\nDemo logins (delete these users before going live):\n")
			for email, password in passwords.items():
				f.write(f"  {email:<26} {password}\n")
	return f"{len(passwords)} demo logins written"
