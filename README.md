# DSE Construction

A Frappe app that adds a construction company's contract-to-billing flow to ERPNext 16.

It runs on ERPNext's own doctypes (Contract, BOM, Material Request, Purchase Order, Purchase Receipt, Sales Invoice) and adds what a builder needs on top:

- **Site specification on the contract:** each component with number, length, width or thickness, and height. Quantities are calculated for you, with deductions for door and window openings.
- **Drawings on the contract:** drawing number, title, type, revision and the file.
- **Bill of materials:** every specification line is multiplied through its work item's material recipe, with waste, and totalled per material. It is a draft while the contract is a draft and is frozen when the contract is signed.
- **Two approvals on every purchase order:** first the Managing Director, then the vendor. Goods cannot be received until the vendor accepts.
- **Vendor page:** vendors accept or reject their orders at `/vendor-approvals`.
- **AI draft (optional):** proposes specification lines from a written scope of work, for a person to check.
- **Dashboard:** the Construction home page shows how many purchase orders are waiting for the MD, waiting for the vendor, approved and rejected, with lists of what is waiting right now and six charts.
- **Pending approvals page:** every order waiting for an approval, who it is waiting for, since when, and for how many days.
- **A Construction module:** its own desktop icon and a menu listing the whole flow in order.

![Flow](docs/flow.svg)

*The diagram is from the original plan. In this app the steps map onto ERPNext doctypes as shown in the table below.*

## The flow

| # | Step | Where in ERPNext | Who |
|---|------|------------------|-----|
| 1 | Customer and project | Customer, Project | Office |
| 2 | Site specification and drawings | Contract: *Site & Specification* and *Drawings* tabs | Office |
| 3 | Draft bill of materials, optional AI draft | Contract: *Bill of Materials* tab | Automatic |
| 4 | Contract signed, Sales Order | Submit the Contract, then *Create > Sales Order* | MD |
| 5 | Final bill of materials | Frozen on the Contract at submit | Automatic |
| 6 | Material request | Contract: *Create > Material Request* | Office |
| 7 | Purchase order | Material Request: *Create > Purchase Order* | Office |
| 8 | Approval 1 | Purchase Order: *Pending MD Approval* | MD |
| 9 | Sent to the vendor | Purchase Order: *Pending Vendor Approval* | Automatic |
| 10 | Approval 2 | Vendor at `/vendor-approvals`, or recorded by a Purchase Manager | Vendor |
| 11 | Purchase receipt | Purchase Receipt (only once the order is *Approved*) | Stores |
| 12 | Customer bill | Sales Invoice from the Sales Order, then Payment Entry | Accounts |

A rejection by the MD or the vendor needs a reason and returns the order to the office, which revises it and sends it through both approvals again.

## Requirements

| | Version |
|---|---|
| Frappe Framework | 16 |
| ERPNext | 16 |
| Python | 3.14 |
| Node.js | 24 or newer |
| MariaDB | 11.8 recommended |
| Redis | any current version |

Install these and the `bench` tool first by following the [Frappe installation guide](https://docs.frappe.io/framework/user/en/installation).

## Install

Run these from the folder where you keep benches. Skip the first three commands if you already have a version 16 bench with ERPNext and a site.

```bash
bench init --frappe-branch version-16 frappe-bench
cd frappe-bench
bench get-app --branch version-16 erpnext
bench new-site dse.localhost --install-app erpnext
```

Then add this app and install it on the site:

```bash
bench get-app https://github.com/mithtech-is/dsengineering
bench --site dse.localhost install-app dse
```

This repository is private, so `bench get-app` needs your GitHub access (a logged-in `gh`, an SSH key, or a personal access token).

Installing the app creates everything it needs: the custom fields, the *Managing Director* role, the purchase order approval workflow and the Construction module menu. They are re-applied on every `bench migrate`, so they cannot drift.

## First-time setup

On a brand-new site, these three commands get you to a working demo.

**1. Create the company** (skip if your site already has one):

```bash
bench --site dse.localhost execute dse.setup.company.run_setup_wizard
```

It creates *DS Engineering*, India, INR, with an April to March fiscal year. To use other details, complete ERPNext's own setup wizard in the browser instead.

**2. Load sample materials, work items and recipes:**

```bash
bench --site dse.localhost execute dse.setup.company.seed_masters
```

**3. Create a demo customer, supplier and three logins:**

```bash
bench --site dse.localhost execute dse.setup.company.make_demo_parties_to_file --args "['demo-logins.txt']"
```

The generated passwords are written to `demo-logins.txt` in the `sites` folder of your bench and are not printed. Keep that file private.

| Demo login | Plays the part of |
|---|---|
| `md@dse.localhost` | Managing Director |
| `purchase@dse.localhost` | Office staff |
| `vendor@dse.localhost` | Vendor |

**4. Optional: demo data that shows the whole flow:**

```bash
bench --site dse.localhost execute dse.setup.demo.seed_demo_flow
```

It adds three jobs: one finished end to end, one in progress with purchase orders waiting for the MD, waiting for the vendor, approved and rejected, and one draft contract to walk through yourself. See [docs/DEMO-GUIDE.md](docs/DEMO-GUIDE.md).

Then start the bench and open the site:

```bash
bench start
```

Open http://dse.localhost:8000, log in, and click the **Construction** icon on the desktop.

## Try it

[docs/TESTING-GUIDE.md](docs/TESTING-GUIDE.md) walks through all 12 steps with the exact numbers to expect, the rejection paths, and the actions that must be refused. A [PDF copy](docs/Construction-flow-testing-guide.pdf) is in the same folder.

## Dashboard and pending approvals

Open **Construction** from the desktop. The home page is the dashboard:

| Section | What it shows |
|---|---|
| Purchase order approvals | Cards: waiting for the MD, waiting for the vendor, approved orders, rejected and back with the office; approved value, value awaiting approval; contracts signed and in draft |
| Waiting right now | Two lists: orders waiting for the MD, and orders waiting for the vendor |
| Insights | Orders by approval status (count and value), orders approved per month, orders raised per month, approved value by supplier, contract value signed per month |
| Contract to billing | Links to every step of the flow |

**Pending Approvals** in the menu opens a separate page with one row per waiting order. The top of the page gives the count and value waiting for the MD and for the vendor and the longest wait in days, with a chart comparing the two. Filter it by who the order is waiting for, supplier or order date, or tick the box to also see rejected orders that are back with the office. Orders waiting longest are listed first.

Every figure is live. Cards and lists are read from the database each time; the charts are recalculated whenever a purchase order or contract changes, so they always agree with the cards.

The dashboard and the page respect ERPNext permissions: anyone who can read purchase orders sees them, and vendor logins cannot.

## How the numbers are worked out

**Quantity of a specification line** = Nos × every dimension that is filled in.

| Work measured in | Fill in | Example |
|---|---|---|
| Cubic metres | length, width or thickness, height | 4 walls × 6 × 0.23 × 3 = 16.56 m³ |
| Square metres | two dimensions | 4 faces × 6 × 3 = 72 m² |
| Metres | length | 2 runs × 12.5 = 25 m |
| Numbers | Nos only | 5 |

Tick *Deduction* on a line to subtract it, for a door or window opening.

**Material to buy** = work quantity × recipe quantity per unit × (1 + waste %), added up per material. Materials counted in Nos or Bag are rounded up.

The **recipe** is the work item's default BOM in ERPNext: the item is the work (for example *Brickwork 230 mm*, per cubic metre) and the BOM lines are the materials for one unit. This app adds a *Waste %* column to each BOM line.

## Roles

| Role | Needed for |
|---|---|
| Managing Director | Approval 1 on purchase orders. Give it only to the MD. |
| Sales Manager | Creating and submitting contracts with a customer |
| Purchase User | Material requests and purchase orders |
| Purchase Manager | Recording a vendor's answer from the desk, cancelling approved orders |
| Stock User | Purchase receipts |
| Supplier | Vendor logins. Also add the user under *Portal Users* on their Supplier record. |

## AI draft (optional)

Open **Construction Settings**, tick *Enable AI draft* and enter an Anthropic API key. On a draft contract, write the *Scope of Work* and click **DSE > AI Draft Specification**.

The AI can only choose from work items that already have a submitted BOM, so the materials always come from your own recipes. The lines it proposes are marked *AI Suggested* and nothing is saved until you save the contract.

## Tests

Both need the company, sample data and demo logins from *First-time setup*.

```bash
bench --site dse.localhost execute dse.tests.flow.run
bench --site dse.localhost execute dse.tests.scenarios.run
```

```bash
bench --site dse.localhost execute dse.tests.dashboard.run
```

The first walks the 12 steps end to end (19 checks). The second tries every path, allowed and refused (170 checks). The third compares every dashboard card, list, chart and the pending approvals page with the database (39 checks). They create real documents on the site, so run them on a test site.

## Project layout

```
dse/
  hooks.py                    wiring: form scripts, document events, desktop icon
  setup/install.py            custom fields, role, workflow, dashboard, workspace (applied on install and migrate)
  setup/company.py            company setup, sample data, demo logins
  setup/demo.py               demo jobs with documents at every stage of the flow
  api/contract.py             quantities, bill of materials, Sales Order, Material Request
  api/purchase_order.py       approval rules, decision stamps, the vendor's action
  api/ai.py                   AI draft of specification lines
  api/dashboard.py            keeps dashboard charts in step with the data
  construction/doctype/       specification line, drawing, material line, settings
  construction/sidebar/       the Construction module menu
  construction/report/        the Pending Purchase Order Approvals page
  public/js/                  additions to the Contract and Purchase Order forms
  www/vendor-approvals.*      the vendor's page
  tests/                      flow.py and scenarios.py
docs/                         testing guide, original plan, flow diagram
```

## Before real use

- **Replace the sample recipes.** The quantities per unit of work are rules of thumb. Set your own in each work item's BOM.
- **Remove the demo logins, customer and supplier**, and any test documents.
- **Tax is not set up.** For GST, install the India Compliance app.
- **Outgoing email is not set up**, so vendors are not notified automatically when an order reaches them.
- **A submitted contract shows *Unsigned*** until ERPNext's own *Signed* box is ticked with a signee. This does not affect the flow.
- **AI draft has only been tested without a key** (its guards and error messages). Try it with your key before relying on it.

## License

MIT
