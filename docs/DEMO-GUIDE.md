# Construction ERP: demo guide

How to show the flow using the demo data on the site. Part 1 is a five-minute tour of what is already there. Part 2 runs one job from a draft contract to a paid invoice, about ten minutes. Part 3 shows the two rejection paths.

## Before you start

**Open the site** and log in as `Administrator`. Click the **Construction** icon on the desktop.

Administrator can do every step in this guide, so one login is enough. To show who does what, use the three demo logins instead:

| Login | Plays the part of |
|---|---|
| `purchase@dse.localhost` | Office staff |
| `md@dse.localhost` | Managing Director |
| `vendor@dse.localhost` | Vendor, at `/vendor-approvals` |

## What the demo data contains

| Job | Customer | State |
|---|---|---|
| Residence at Plot 12 | Demo Customer (Residence) | **Finished.** Contract signed, order approved by MD and vendor, goods received, invoice paid. |
| Sunrise Apartments Block A | Sunrise Developers Pvt Ltd | **In progress.** Purchase orders at every approval stage. |
| Kumar Villa Compound Wall | Mr. Arun Kumar | **Draft contract.** Yours to run in Part 2. |

Purchase orders on the site:

| State | How many | Supplier |
|---|---|---|
| Waiting for MD | 2 | Shree Cement Traders; National Steel & Aggregates |
| Waiting for vendor | 2 | Demo Building Supplies (the demo vendor login) |
| Approved, to receive | 2 | National Steel & Aggregates |
| Approved and received | 5 | all three suppliers, over the last three months |
| Rejected by MD | 1 | Shree Cement Traders |
| Rejected by vendor | 1 | Demo Building Supplies |
| Draft | 1 | National Steel & Aggregates |

---

## Part 1: tour (5 minutes)

**1. Dashboard.** Construction opens on the dashboard.

- The top row shows **Waiting for MD 2**, **Waiting for Vendor 2**, approved and rejected orders.
- *Waiting right now* lists the orders behind those two numbers. Click a row to open the order.
- *Insights* has six graphs: orders by approval status, value by status, approved per month, raised per month, value by supplier, contract value signed per month.

**2. Pending Approvals.** Click **Pending Approvals** in the left menu. It lists every waiting order with who it is waiting on, the supplier, the amount and days waiting. Set *Waiting On* to *Managing Director* or *Vendor* to filter. Tick the box to also see the two rejected orders with their reasons.

**3. A finished job, document by document.** Open **Contract** and pick the one for *Demo Customer (Residence)*.

- *Site & Specification* tab: four lines with Nos, length, width and height. The door opening is a deduction and shows a negative quantity.
- *Drawings* tab: drawing A-101 with its file.
- *Bill of Materials* tab: status **Final**, the materials to buy, and links to the Sales Order and Material Request created from this contract.
- Follow the links: Sales Order → Sales Invoice (Paid). Material Request → Purchase Order (**Approved**) → Purchase Receipt.
- On the Purchase Order, the **Approvals** tab shows who approved as MD, who accepted as vendor, and when.

---

## Part 2: run a job yourself (10 minutes)

Use the draft contract for **Mr. Arun Kumar** (project *Kumar Villa Compound Wall*).

### Step 1. Look at the specification and the draft bill of materials

Open **Contract** and pick the one for *Mr. Arun Kumar* (status Unsigned, not submitted).

*Site & Specification* tab, expect:

| Component | Quantity | Rate | Amount |
|---|---|---|---|
| Compound wall | 16.560 | 7,500 | 1,24,200.00 |
| Gate opening (deduction) | -1.242 | 7,500 | -9,315.00 |
| PCC footing | 3.600 | 6,000 | 21,600.00 |
| Wall plaster | 133.200 | 320 | 42,624.00 |
| **Total Contract Value** | | | **1,79,109.00** |

*Bill of Materials* tab, expect status **Draft** and:

| Material | Net Qty | Waste | Qty to Buy | UOM | Amount |
|---|---|---|---|---|---|
| MAT-BRICK | 7,659.000 | 382.950 | **8,042** | Nos | 72,378.00 |
| MAT-CEMENT | 43.529 | 0.871 | **45** | Bag | 18,900.00 |
| MAT-SAND | 7.826 | 0.391 | **8.217** | Cubic Meter | 19,720.80 |
| MAT-AGG20 | 3.384 | 0.169 | **3.553** | Cubic Meter | 6,395.40 |
| **Total Material Cost** | | | | | **1,17,394.20** |

**To show it is live:** on the Compound wall line change Length from 40 to 50 and click **Save**. The quantity becomes 20.700 and the materials go up. Change it back to 40 and save again.

### Step 2. Sign the contract (MD)

Click **Submit** and confirm.

**Expect:** BOM Status becomes **Final** and the specification is locked.

### Step 3. Sales Order

Click **Create > Sales Order**. A draft opens. Click **Submit**.

**Expect:** grand total **1,79,109.00**, three lines (the gate deduction is netted into the wall line: 15.318).

### Step 4. Material Request (office)

Go back to the contract. Click **Create > Material Request**. Click **Submit**.

**Expect:** four materials with quantities 8,042 / 45 / 8.217 / 3.553.

### Step 5. Purchase Order (office)

On the Material Request click **Create > Purchase Order**. Set **Supplier** to `Demo Building Supplies`. Click **Save**.

**Expect:** status **Draft**, total **1,17,394.20**.

Click **Actions > Submit for MD Approval**.

**Expect:** status **Pending MD Approval**. The dashboard's *Waiting for MD* goes from 2 to 3.

### Step 6. Approval 1: Managing Director

Click **Actions > Approve**.

**Expect:** status **Pending Vendor Approval** with a blue banner. *Waiting for MD* drops back, *Waiting for Vendor* goes up by one.

### Step 7. Approval 2: vendor

Either of these:

- **As the vendor:** log in as `vendor@dse.localhost`, open `/vendor-approvals`, find the order and click **Accept Order**.
- **Without the vendor login:** on the order click **Actions > Vendor Accepts** (this records the vendor's answer on their behalf).

**Expect:** status **Approved**. The order is now submitted and shows *To Receive and Bill*.

### Step 8. Purchase Receipt

On the approved order click **Create > Purchase Receipt**, then **Save** and **Submit**.

**Expect:** the order shows 100% received and stock of MAT-BRICK rises by 8,042.

### Step 9. Customer bill and payment

Open the Sales Order from step 3. Click **Create > Sales Invoice**, then **Save** and **Submit**. On the invoice click **Create > Payment**, enter any Reference No and today's date if asked, then **Save** and **Submit**.

**Expect:** invoice total **1,79,109.00**, status **Paid**.

---

## Part 3: the rejection paths (5 minutes)

### MD rejects

1. Open **Pending Approvals**, filter *Waiting On* = *Managing Director*, and open one of the two orders.
2. Click **Actions > Reject**. A box asks for the reason. Type one and click **Reject**.

**Expect:** status **Rejected by MD** with a red banner showing the reason.

3. Click **Actions > Revise**. The order returns to **Draft** for the office to change and send again.

### Vendor rejects

1. Log in as `vendor@dse.localhost` and open `/vendor-approvals`. Two orders from the demo data are listed.
2. Click **Reject Order** on one without typing a reason: a message asks for a reason and nothing changes.
3. Type a reason and click **Reject Order**.

**Expect:** the card shows **Rejected by Vendor**. In the office view the order has a red banner with the vendor's reason, and it must be revised and pass the MD again.

### What must be refused

| Try this | What should happen |
|---|---|
| Create a Purchase Receipt for an order that is still waiting for an approval | Not offered: the order is not submitted yet |
| Submit a draft Purchase Order directly | "needs MD approval and then vendor approval" |
| Change the specification of a submitted contract | Fields are locked |
| Open `/vendor-approvals` as office staff | "Your login is not linked to a supplier" |

---

## Loading or reloading the demo data

```bash
bench --site <your-site> execute dse.setup.demo.seed_demo_flow
```

It does nothing if the demo data is already there. The material recipes behind the quantities are samples, so the figures are right for this demo, not for a real job.
