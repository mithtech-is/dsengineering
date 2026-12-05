# Construction ERP: client demo guide

A script for showing the complete flow to a client by building one job live, from a new customer to a paid invoice. Every step says what to click, what to type, what the client should see, and what to say. It takes about 25 minutes.

The job you build is a ground-floor villa. The same villa is already finished on the site as a reference (**Green Valley Villa (reference)** for *Mrs. Lakshmi Narayan*), so you can compare your screens and figures with it at any point.

## Before the client arrives

| Check | Detail |
|---|---|
| Site open | Log in and click the **Construction** icon on the desktop |
| Login | `Administrator` can do every step. To show who does what, use `purchase@dse.localhost` (office), `md@dse.localhost` (MD) and `vendor@dse.localhost` (vendor) |
| A drawing file | Keep any PDF or image on your desktop to upload as the drawing |
| Two browser windows | One for the company, and a private window logged in as the vendor at `/vendor-approvals`. Optional but it makes the vendor step land well |
| Names not used before | The customer and project names below must be new. For a second demo, change the names (for example *Mr. Ravi Shankar 2*) |

## The story in one line

*"We take the measurements off the drawing once. From that one entry the system works out the contract value, the materials to buy, raises the purchase order, gets it approved by the MD and accepted by the vendor, and only then lets the goods in. Nothing is typed twice."*

---

## Step 0. Start on the dashboard (1 minute)

Click **Construction** on the desktop.

![Dashboard](demo-screens/01-dashboard.jpg)

**Say:** "This is what the MD sees every morning: how many purchase orders are waiting for him, how many are with vendors, what has been approved and what was rejected, with the value of each. Below are the lists of what is waiting right now, and graphs."

Do not open anything yet. Come back here at the end to show the numbers move.

## Step 1. Customer (office)

1. Left menu > **Customer** > **Add Customer**.
2. Customer Name: `Mr. Ravi Shankar`. Customer Type: `Individual`. **Save**.

## Step 2. Project (office)

1. Left menu > **Project** > **Add Project**.
2. Project Name: `Green Valley Villa`. Customer: `Mr. Ravi Shankar`. **Save**.

**Say:** "Every order, receipt and invoice from here on is tied to this project."

## Step 3. Contract: site and specification (office)

1. Left menu > **Contract** > **Add Contract**.
2. **Details** tab:
   - Party Name: `Mr. Ravi Shankar`
   - Start Date: today. End Date: five months from today.
   - Open **Contract Details** and type in Contract Terms: `Construction of the ground floor as per the attached specification and drawings.`
3. **Site & Specification** tab:
   - Project: `Green Valley Villa`
   - Site Address: `Plot 27, Green Valley Layout, Coimbatore`
   - Scope of Work: `Ground floor villa 12 m x 9 m: PCC bed, brick walls with 3 doors and 4 windows, RCC roof slab, plaster on both faces.`

![Site details](demo-screens/02-contract-site.jpg)

4. In the **Specification** table click **Add row** for each line below. Pick the **Work Item** first: the component name, unit and rate fill in by themselves. Then type over the component with the name below, and enter the numbers.

| Work Item | Component | Nos | Length | Width / Thickness | Height / Depth | Deduction |
|---|---|---|---|---|---|---|
| WRK-PCC148 | Foundation PCC bed | 1 | 12 | 9 | 0.1 | no |
| WRK-BRICK230 | External walls | 1 | 42 | 0.23 | 3 | no |
| WRK-BRICK230 | Door openings | 3 | 1 | 0.23 | 2.1 | **yes** |
| WRK-BRICK230 | Window openings | 4 | 1.2 | 0.23 | 1.2 | **yes** |
| WRK-RCCM20 | Roof slab | 1 | 12 | 9 | 0.125 | no |
| WRK-PLAST12 | Wall plaster | 2 | 42 | (leave empty) | 3 | no |

To tick **Deduction** on the two opening lines, click the pencil at the right end of the row.

**Show while typing:** picking the work item fills the component, unit and rate. As you enter the dimensions, the quantity, the amount and the Total Contract Value update straight away, and the Bill of Materials tab is already filling in behind it. Nothing is calculated by hand, and nothing has been saved yet.

**Say:** "Walls are 42 metres of running length, 230 mm thick, 3 metres high. Doors and windows are entered as deductions, so we never bill or buy bricks for a hole in the wall. Plaster is an area, so it only needs length and height."

## Step 4. Drawings (office)

1. **Drawings** tab > **Add row**.
2. Drawing No: `A-401`. Title: `Ground floor plan`. Type: `Plan`. Revision: `A`.
3. In **Drawing File** click **Attach** and upload the file from your desktop.

![Drawings](demo-screens/04-drawings.jpg)

**Say:** "The drawings travel with the contract, with their number and revision, so everyone works from the same sheet."

## Step 5. Contract value and bill of materials (automatic)

The rates, amounts and total are already on the screen from step 3. Click **Save** to keep them.

On **Site & Specification**:

![Specification](demo-screens/03-specification.jpg)

| Component | Quantity | Rate | Amount |
|---|---|---|---|
| Foundation PCC bed | 10.800 | 6,000 | 64,800.00 |
| External walls | 28.980 | 7,500 | 2,17,350.00 |
| Door openings | -1.449 | 7,500 | -10,867.50 |
| Window openings | -1.325 | 7,500 | -9,937.50 |
| Roof slab | 13.500 | 14,500 | 1,95,750.00 |
| Wall plaster | 252.000 | 320 | 80,640.00 |
| **Total Contract Value** | | | **5,37,735.00** |

Now open the **Bill of Materials** tab. The status is **Draft** and the materials are already worked out (they appear even before you save):

| Material | Net Qty | Waste | Qty to Buy | UOM | Amount |
|---|---|---|---|---|---|
| MAT-CEMENT | 200.420 | 4.008 | **205** | Bag | 86,100.00 |
| MAT-SAND | 21.602 | 1.080 | **22.682** | Cubic Meter | 54,436.80 |
| MAT-AGG20 | 21.492 | 1.075 | **22.567** | Cubic Meter | 40,620.60 |
| MAT-BRICK | 13,103 | 655.150 | **13,759** | Nos | 1,23,831.00 |
| MAT-STEEL | 1,080.000 | 32.400 | **1,112.400** | Kg | 75,643.20 |
| **Total Material Cost** | | | | | **3,80,631.60** |

**Say:** "We typed six lines of measurements. The system has produced the contract value of 5.37 lakh and the full shopping list: 13,759 bricks, 205 bags of cement, over a tonne of steel. Before we have even signed, we know the material cost is 3.80 lakh against a contract of 5.37 lakh."

**Show it is live (optional, strong moment):** go back to *Site & Specification* and change the External walls length from `42` to `45`. Without saving, the quantity becomes 31.050, the total rises, and on the Bill of Materials tab the bricks and cement go up. Change it back to `42` and **Save**.

**Show where the quantities come from (optional):** left menu > **Material Recipe (BOM)** > open the one for WRK-BRICK230.

![Recipe](demo-screens/05-recipe.jpg)

**Say:** "This is your recipe for one cubic metre of brickwork: 500 bricks, 1.26 bags of cement, 0.27 cubic metres of sand, each with its own waste percentage. You set these once from your own site experience and every job uses them."

## Step 6. Sign the contract (MD)

On the contract click **Submit**, then **Yes**.

![Final bill of materials](demo-screens/06-bill-of-materials.jpg)

**Expect:** BOM Status changes to **Final**. The specification and the materials are locked.

**Say:** "Once the MD signs, the bill of materials is frozen. Nobody can quietly change the quantities afterwards."

## Step 7. Sales Order (MD)

On the contract click **Create > Sales Order**. A draft opens. Click **Submit**, then **Yes**.

![Sales Order](demo-screens/07-sales-order.jpg)

**Expect:** four lines and a grand total of **5,37,735.00**. The door and window deductions are netted into the brickwork line (26.206).

## Step 8. Material Request (office)

Go back to the contract (browser back, or open it from **Contract**). Click **Create > Material Request**, then **Submit**, then **Yes**.

![Material Request](demo-screens/08-material-request.jpg)

**Expect:** the five materials with exactly the quantities from the bill of materials: 205 / 22.682 / 22.567 / 13,759 / 1,112.400.

**Say:** "The site does not write a requirement list. It comes straight from the signed bill of materials."

## Step 9. Purchase Order (office)

1. On the Material Request click **Create > Purchase Order**.
2. Supplier: `Demo Building Supplies`. Click **Save**.

**Expect:** status **Draft**, total **3,80,631.60**, the same as the bill of materials.

3. Click **Actions > Submit for MD Approval**.

![Purchase Order draft](demo-screens/09-po-draft.jpg)

**Expect:** status **Pending MD Approval**. The office can no longer change it.

## Step 10. Approval 1: the MD rejects, then approves

Open **Actions**. The MD sees **Approve** and **Reject**.

![MD actions](demo-screens/10-po-pending-md.jpg)

1. Click **Reject**. A box asks for the reason. Type `Cement rate is above the agreed Rs 410 per bag. Renegotiate and resubmit.` and click **Reject**.

![Reason box](demo-screens/11-reject-dialog.jpg)

**Expect:** status **Rejected by MD** and a red banner with the reason.

![Rejected](demo-screens/12-rejected-by-md.jpg)

**Say:** "The MD cannot reject without saying why, and the office sees the reason at the top of the order."

2. Click **Actions > Revise**. The order is a **Draft** again and can be corrected.
3. Click **Actions > Submit for MD Approval**.
4. Click **Actions > Approve**.

![Waiting for vendor](demo-screens/13-pending-vendor.jpg)

**Expect:** status **Pending Vendor Approval** with a blue banner.

## Step 11. Approval 2: the vendor accepts

**With the vendor window:** in the private window (logged in as `vendor@dse.localhost`) open `/vendor-approvals`. Find the order for 3,80,631.60 and click **Accept Order**.

![Vendor page](demo-screens/14-vendor-page.jpg)

**Without the vendor login:** on the order click **Actions > Vendor Accepts**. This records the vendor's answer on their behalf.

**Expect:** status **Approved**. The order is now submitted and shows *To Receive and Bill*.

**Say:** "The vendor sees only their own orders, with no access to anything else. They accept or reject with a reason. Until they accept, the order is not live."

## Step 12. The approval trail

On the purchase order open the **Approvals** tab.

![Approvals tab](demo-screens/15-approvals-tab.jpg)

**Say:** "Who sent it, who approved as MD, who accepted as vendor, and the exact time of each. The earlier rejection and its reason stay in the activity log below."

**Point out:** before the vendor accepted there was no **Create > Purchase Receipt** on this order. Goods cannot be received against an order that has not passed both approvals.

## Step 13. Purchase Receipt (stores)

On the approved order click **Create > Purchase Receipt**, then **Save**, then **Submit**, then **Yes**.

![Purchase Receipt](demo-screens/16-purchase-receipt.jpg)

**Expect:** the order shows 100% received and the materials are in stock in *Stores - DSE*.

## Step 14. Customer bill and payment (accounts)

1. Open the Sales Order from step 7 (left menu > **Sales Order**).
2. Click **Create > Sales Invoice**, then **Save**, then **Submit**, then **Yes**.
3. On the invoice click **Create > Payment**. If it asks, enter Reference No `NEFT-001` and today's date. **Save**, then **Submit**.

![Invoice paid](demo-screens/17-invoice-paid.jpg)

**Expect:** invoice total **5,37,735.00** and status **Paid**.

## Step 15. Close on the dashboard (2 minutes)

1. Click **Dashboard**. *Approved Orders* has gone up by one, *Contracts Signed* by one, and the approved value by 3.80 lakh.
2. Click **Pending Approvals** in the left menu.

![Pending approvals](demo-screens/18-pending-approvals.jpg)

**Say:** "At any moment the MD can see what is stuck and with whom, for how many days, and what it is worth. Filter by *Managing Director* or *Vendor*, or tick the box to see rejected orders with their reasons."

---

## Features covered, and where

| Feature | Shown in |
|---|---|
| Construction module with its own menu and dashboard | Step 0, 15 |
| Customer and project | Steps 1, 2 |
| Specification by dimensions: Nos, length, width, height | Step 3 |
| Work item fills component, unit and rate; figures update as you type | Step 3, 5 |
| Deductions for door and window openings | Step 3 |
| Drawings with number, type, revision and file | Step 4 |
| Contract value calculated from measurements | Step 5 |
| Bill of materials with waste, rounded to whole bricks and bags | Step 5 |
| Material recipes per work item | Step 5 |
| Bill of materials frozen at signing | Step 6 |
| Sales Order from the contract | Step 7 |
| Material Request from the bill of materials | Step 8 |
| Purchase Order from the request | Step 9 |
| MD approval, rejection with a mandatory reason, revise and resubmit | Step 10 |
| Vendor approval on the vendor's own page | Step 11 |
| Approval trail: who and when | Step 12 |
| No receipt until both approvals | Step 12 |
| Purchase Receipt and stock | Step 13 |
| Invoice and payment | Step 14 |
| Pending approvals page | Step 15 |

**Not shown, and why:** the *AI Draft Specification* button (in the **DSE** menu on a draft contract) proposes specification lines from the Scope of Work. It needs an AI key in Construction Settings and has not been tested with one, so leave it out unless you have set it up and tried it.

## If something does not go as expected

| What you see | What to do |
|---|---|
| "Contract Terms" is mandatory | Open *Contract Details* on the Details tab and type any terms |
| A row's Deduction box is not visible | Click the pencil at the right end of the row |
| The rate is empty after picking a work item | That work item has no selling price. Type the rate in, or add a price for it under Item |
| The component shows the work item's name | Normal. Type over it with your own name for the part; it is kept even if you change the work item |
| "Drawing File" is mandatory | Attach a file to the drawing row, or delete the row |
| No *Create* button on the contract | The contract is not submitted yet |
| No *Approve* in Actions | You are logged in as office staff. Use the MD login or Administrator |
| Vendor page says the login is not linked to a supplier | You are not logged in as the vendor. Use *Actions > Vendor Accepts* instead |
| The customer name already exists | Someone ran this demo before. Use a different name |

## The reference job

*Green Valley Villa (reference)*, customer *Mrs. Lakshmi Narayan*, is the same villa taken through every step, including the MD's rejection and re-approval. Open its contract to compare any figure with yours. To create it on a site:

```bash
bench --site <your-site> execute dse.setup.demo.seed_reference_job
```

The quantities come from sample material recipes, so they are right for this demo and not for a real job.
