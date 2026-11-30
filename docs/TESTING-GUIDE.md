# Construction flow: testing guide

A step-by-step walk through the whole flow, from a new customer to a paid invoice, with the exact numbers you should see at each step. It takes about 20 minutes.

## Before you start

**1. Start the system** (skip if it is already running): run `bench start` in your bench folder.

**2. Open** your site, for example http://dse.localhost:8000

**3. Logins.** The demo logins are created by the setup command in the README, which writes their passwords to the file you name (for example `demo-logins.txt`).

| Login | Plays the part of | Used in steps |
|---|---|---|
| `purchase@dse.localhost` | Office staff | 1, 2, 3, 6, 7 |
| `md@dse.localhost` | Managing Director | 4, 8, 11, 12 |
| `vendor@dse.localhost` | Vendor (supplier's own login) | 10 |

**Tip:** keep three browser windows open, one per login (for example a normal window, a private window, and a second browser). Then you do not have to log out and in.

**4. Find the module.** After logging in, click the **Construction** icon on the desktop. The menu on the left lists everything in flow order.

The test data already loaded: customer *Demo Customer (Residence)*, supplier *Demo Building Supplies*, five materials and four work items with material recipes.

---

## Part A: the main flow

### Step 1. Customer and project (office)

1. Log in as `purchase@dse.localhost`.
2. Construction > **Project** > **Add Project**.
3. Project Name: `Test House 1`. Customer: `Demo Customer (Residence)`. Save.

**Expect:** the project is saved with a number such as `PROJ-0003`.

### Step 2. Contract with site specification and drawings (office)

1. Construction > **Contract** > **Add Contract**.
2. On the **Details** tab:
   - Party Name: `Demo Customer (Residence)`
   - Start Date: today. End Date: three months from today.
   - Open **Contract Details** and type any text in Contract Terms, for example `As per attached specification`.
3. On the **Site & Specification** tab:
   - Project: `Test House 1`
   - Site Address: `Plot 12, Demo Layout`
   - In the **Specification** table add these four rows:

| Component | Work Item | Nos | Length | Width / Thickness | Height / Depth | Deduction |
|---|---|---|---|---|---|---|
| Perimeter walls | WRK-BRICK230 | 4 | 6 | 0.23 | 3 | no |
| Door opening | WRK-BRICK230 | 1 | 1 | 0.23 | 2.1 | **yes** |
| PCC bed | WRK-PCC148 | 1 | 10 | 8 | 0.1 | no |
| Wall plaster | WRK-PLAST12 | 4 | 6 | (leave empty) | 3 | no |

   To tick **Deduction**, open the row with the pencil icon at its right end.

4. On the **Drawings** tab add one row: Drawing No `A-101`, Title `Ground floor plan`, and attach any PDF or image as the Drawing File.
5. **Save**.

**Expect, on the Site & Specification tab:**

| Component | Quantity | Rate | Amount |
|---|---|---|---|
| Perimeter walls | 16.560 | 7,500 | 1,24,200.00 |
| Door opening | -0.483 | 7,500 | -3,622.50 |
| PCC bed | 8.000 | 6,000 | 48,000.00 |
| Wall plaster | 72.000 | 320 | 23,040.00 |
| **Total Contract Value** | | | **1,91,617.50** |

The quantity is Nos multiplied by every dimension that is filled in. The quantity and amount update as you type, before you save.

### Step 3. Draft bill of materials (automatic)

Open the **Bill of Materials** tab of the same contract.

**Expect:** BOM Status is **Draft**, and the Materials table shows:

| Material | Net Qty | Waste Qty | Qty to Buy | UOM | Amount |
|---|---|---|---|---|---|
| MAT-BRICK | 8,038.500 | 401.925 | **8,441** | Nos | 75,969.00 |
| MAT-CEMENT | 53.937 | 1.079 | **56** | Bag | 23,520.00 |
| MAT-SAND | 9.181 | 0.459 | **9.640** | Cubic Meter | 23,136.00 |
| MAT-AGG20 | 7.520 | 0.376 | **7.896** | Cubic Meter | 14,212.80 |
| **Total Material Cost** | | | | | **1,36,837.80** |

Bricks and bags are rounded up to whole numbers. Change a length in the specification and save again: the materials recalculate.

**Optional, AI draft:** this needs an Anthropic API key in Construction Settings. With a key set, write a description in Scope of Work, then click **DSE > AI Draft Specification**. It adds suggested rows marked *AI Suggested* for you to check. Without a key it shows a message saying AI draft is switched off.

### Step 4 and 5. Sign the contract; the BOM becomes final (MD)

1. Log in as `md@dse.localhost` and open the contract.
2. Click **Submit** and confirm.

**Expect:** BOM Status changes to **Final**. The specification and materials can no longer be edited.

3. Click **Create > Sales Order**. A draft Sales Order opens. Click **Submit**.

**Expect:** the Sales Order grand total is **1,91,617.50** and it has three lines (the door deduction is netted into the brickwork line, giving 16.077).

### Step 6. Material request (office)

1. As `purchase@dse.localhost`, open the contract.
2. Click **Create > Material Request**. A draft Material Request opens with the four materials and the quantities to buy from step 3.
3. Click **Submit**.

**Expect:** quantities 8,441 / 56 / 9.640 / 7.896, and the Contract field filled in.

### Step 7. Purchase order (office)

1. On the submitted Material Request click **Create > Purchase Order**.
2. Set Supplier to `Demo Building Supplies`. Save.

**Expect:** the order is saved with status **Draft** and a total of **1,36,837.80**.

3. Click **Actions > Submit for MD Approval**.

**Expect:** status **Pending MD Approval**. The office can no longer edit the order.

### Step 8. Approval 1: Managing Director

1. As `md@dse.localhost`, open the purchase order.
2. Click **Actions > Approve**.

**Expect:** status **Pending Vendor Approval** and a blue banner saying it is waiting for the vendor. The **Approvals** tab shows who approved and when.

### Step 10. Approval 2: vendor

1. Log in as `vendor@dse.localhost`. Go to http://dse.localhost:8000/vendor-approvals
2. Find your purchase order in the list and click **Accept Order**.

**Expect:** the card changes to `PUR-ORD-... — Approved`. Back in the office or MD window, the order now shows **Approved** and is submitted (status *To Receive and Bill*).

### Step 11. Purchase receipt (MD or stores)

1. As `md@dse.localhost`, open the approved purchase order.
2. Click **Create > Purchase Receipt**, then **Save** and **Submit**.

**Expect:** the purchase order shows 100% received, and the stock of bricks in *Stores - DSE* goes up by 8,441 (open Construction > Item > MAT-BRICK to see stock levels).

### Step 12. Customer bill and payment (MD or accounts)

1. Open the Sales Order from step 4. Click **Create > Sales Invoice**, then **Save** and **Submit**.
2. On the invoice click **Create > Payment**, then **Save** and **Submit**. If it asks for a Reference No and date, enter any reference and today's date.

**Expect:** invoice total **1,91,617.50**, and after the payment the invoice status is **Paid**.

**The main flow is complete.**

---

## Part B: the rejection paths

Create a second purchase order for these (Construction > Purchase Order > Add, supplier `Demo Building Supplies`, one line: item `MAT-BRICK`, quantity 100), and send it with **Actions > Submit for MD Approval**.

### B1. MD rejects

1. As MD, click **Actions > Reject**. A box asks for the reason.
2. Type a reason and click **Reject**.

**Expect:** status **Rejected by MD**, and a red banner showing the reason.

3. As office, click **Actions > Revise**. The order returns to **Draft**. Change something, save, and **Submit for MD Approval** again.

### B2. Vendor rejects

1. As MD, **Approve** the order so it reaches the vendor.
2. As vendor, on `/vendor-approvals`, click **Reject Order** without typing a reason.

**Expect:** a message asks for a reason and nothing changes.

3. Type a reason and click **Reject Order**.

**Expect:** the card shows **Rejected by Vendor**. In the office window the order shows a red banner with the vendor's reason.

4. As office, **Revise**, then **Submit for MD Approval**. The order must pass the MD again before it goes back to the vendor.

---

## Part C: things that must be refused

Try each of these. Every one should be blocked with a message.

| # | Try this | Logged in as | What should happen |
|---|---|---|---|
| 1 | Click **Approve** on an order in Pending MD Approval | office | No Approve option in the Actions menu |
| 2 | Edit an order while it is Pending MD Approval | office | Form is read-only |
| 3 | Create a Purchase Receipt for an order that is Pending Vendor Approval | MD | No Create > Purchase Receipt; the order is not submitted |
| 4 | **Create > Material Request** on a contract that is not submitted | office | The Create menu is not shown on a draft contract |
| 5 | **Create > Sales Order** a second time on the same contract | MD | The Sales Order entry is gone from the Create menu |
| 6 | Enter a negative length in the specification and save | office | "Nos and dimensions cannot be negative" |
| 7 | Add a drawing row without attaching a file | office | "Drawing File" is mandatory |
| 8 | Open `/vendor-approvals` while logged in as office | office | "Your login is not linked to a supplier" |
| 9 | Change the specification of a submitted contract | MD | The fields are locked |

---

## Part D: checklist

Tick each line once you have seen it work.

- [ ] Construction icon on the desktop opens the module menu
- [ ] Specification quantities match the table in step 2
- [ ] A deduction row gives a negative quantity
- [ ] Bill of materials matches the table in step 3
- [ ] BOM turns Final when the contract is submitted
- [ ] Sales Order total equals the contract value
- [ ] Material Request has the BOM's quantities
- [ ] Purchase order goes Draft → Pending MD Approval → Pending Vendor Approval → Approved
- [ ] MD rejection asks for a reason and returns the order to the office
- [ ] Vendor rejection asks for a reason and returns the order to the office
- [ ] Purchase Receipt is only possible after the vendor accepts
- [ ] Stock increases after the receipt
- [ ] Sales Invoice and payment complete; invoice shows Paid
- [ ] All nine refusals in Part C are blocked

---

## Automated tests

The same flow, plus every allowed and refused action, can be run from the command line. Each takes a few minutes.

    cd frappe-bench
    bench --site dse.localhost execute dse.tests.flow.run
    bench --site dse.localhost execute dse.tests.scenarios.run

**Expect:** `ALL 19 CHECKS PASSED` from the first and `170 passed, 0 failed` from the second.

## Notes for testers

- The material recipes are samples (rules of thumb), so the quantities above are right for the test data, not for a real job.
- The Sales Order is created from the signed contract (step 4), and the customer's bill is the Sales Invoice (step 12).
- A submitted contract still shows the badge *Unsigned* until ERPNext's own **Signed** box is ticked with a signee name. This does not affect the flow.
- Emails are not set up, so the vendor is not notified automatically; tell them to open `/vendor-approvals`.
- Each test run leaves its documents on the site.
