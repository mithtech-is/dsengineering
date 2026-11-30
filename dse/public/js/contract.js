// DSE additions to the Contract form: live quantity maths, AI draft, and the
// buttons that create the Sales Order and the Material Request.

const DSE_DIMS = ["length", "width", "height"];

function dse_row_quantity(row) {
	let qty = flt(row.nos);
	DSE_DIMS.forEach((dim) => {
		if (flt(row[dim])) qty *= flt(row[dim]);
	});
	return flt(row.is_deduction ? -Math.abs(qty) : qty, 3);
}

function dse_recalculate(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	row.quantity = dse_row_quantity(row);
	row.amount = flt(row.quantity * flt(row.rate), 2);
	let total = 0;
	(frm.doc.dse_specification || []).forEach((r) => (total += flt(r.amount)));
	frm.set_value("dse_total_contract_value", flt(total, 2));
	frm.refresh_field("dse_specification");
}

frappe.ui.form.on("Contract", {
	setup(frm) {
		// A work item is something you sell; materials are bought.
		frm.set_query("work_item", "dse_specification", () => ({ filters: { is_sales_item: 1, disabled: 0 } }));
	},

	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("AI Draft Specification"), () => dse_ai_draft(frm), __("DSE"));
		}
		if (frm.doc.docstatus === 1 && (frm.doc.dse_specification || []).length) {
			if (!frm.doc.dse_sales_order) {
				frm.add_custom_button(
					__("Sales Order"),
					() => dse_make(frm, "dse.api.contract.make_sales_order", "Sales Order"),
					__("Create")
				);
			}
			if (!frm.doc.dse_material_request) {
				frm.add_custom_button(
					__("Material Request"),
					() => dse_make(frm, "dse.api.contract.make_material_request", "Material Request"),
					__("Create")
				);
			}
		}
		if (frm.doc.dse_missing_recipes) {
			frm.dashboard.set_headline_alert(
				__("No material recipe (BOM) for: {0}. These lines add nothing to the bill of materials.", [
					frm.doc.dse_missing_recipes,
				]),
				"orange"
			);
		}
	},
});

frappe.ui.form.on("DSE Specification Item", {
	nos: dse_recalculate,
	length: dse_recalculate,
	width: dse_recalculate,
	height: dse_recalculate,
	rate: dse_recalculate,
	is_deduction: dse_recalculate,
	dse_specification_remove(frm) {
		let total = 0;
		(frm.doc.dse_specification || []).forEach((r) => (total += flt(r.amount)));
		frm.set_value("dse_total_contract_value", flt(total, 2));
	},
});

function dse_make(frm, method, doctype) {
	frappe.call({
		method: method,
		args: { contract: frm.doc.name },
		freeze: true,
		freeze_message: __("Creating {0}...", [__(doctype)]),
	}).then((r) => {
		if (r.message) frappe.set_route("Form", doctype, r.message);
	});
}

function dse_ai_draft(frm) {
	if (!(frm.doc.dse_scope || "").trim()) {
		frappe.msgprint(__("Write the Scope of Work first; the AI draft reads it."));
		return;
	}
	frappe.call({
		method: "dse.api.ai.draft_specification",
		args: { scope: frm.doc.dse_scope },
		freeze: true,
		freeze_message: __("Drafting specification lines..."),
	}).then((r) => {
		const out = r.message;
		if (!out || !out.lines.length) {
			frappe.msgprint(__("The AI did not propose any lines.") + (out && out.notes ? "<br><br>" + out.notes : ""));
			return;
		}
		out.lines.forEach((line) => {
			const row = frm.add_child("dse_specification", line);
			row.quantity = dse_row_quantity(row);
		});
		frm.refresh_field("dse_specification");
		frm.dirty();
		let msg = __("{0} draft lines were added and marked AI Suggested. Check every line, then save.", [
			out.lines.length,
		]);
		if (out.notes) msg += "<br><br><b>" + __("Notes") + ":</b> " + frappe.utils.escape_html(out.notes);
		if (out.skipped && out.skipped.length)
			msg += "<br><br>" + __("Left out (no matching work item): {0}", [frappe.utils.escape_html(out.skipped.join(", "))]);
		frappe.msgprint({ title: __("AI draft added"), message: msg, indicator: "blue" });
	});
}
