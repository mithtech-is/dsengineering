// DSE additions to the Contract form:
//   * picking a work item fills the component name, unit and rate
//   * quantity, amount, contract total and the bill of materials update as you type
//   * AI draft, and the buttons that create the Sales Order and the Material Request

const DSE_DIMS = ["length", "width", "height"];

function dse_row_quantity(row) {
	let qty = flt(row.nos);
	DSE_DIMS.forEach((dim) => {
		if (flt(row[dim])) qty *= flt(row[dim]);
	});
	return flt(row.is_deduction ? -Math.abs(qty) : qty, 3);
}

function dse_set_total(frm) {
	let total = 0;
	(frm.doc.dse_specification || []).forEach((r) => (total += flt(r.amount)));
	frm.set_value("dse_total_contract_value", flt(total, 2));
}

// Instant maths on the row being edited, then ask the server for rates and materials.
function dse_recalculate(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row) return;
	row.quantity = dse_row_quantity(row);
	row.amount = flt(row.quantity * flt(row.rate), 2);
	dse_set_total(frm);
	frm.refresh_field("dse_specification");
	dse_queue_preview(frm);
}

// The bill of materials is worked out on the server (it reads the recipes). Wait until
// typing pauses, then fetch it, so the Bill of Materials tab is right before saving.
function dse_queue_preview(frm) {
	if (frm.doc.docstatus !== 0) return;
	clearTimeout(frm.dse_preview_timer);
	frm.dse_preview_timer = setTimeout(() => dse_preview(frm), 500);
}

function dse_preview(frm) {
	if (frm.doc.docstatus !== 0 || frm.dse_saving) return;
	const ticket = (frm.dse_preview_ticket = (frm.dse_preview_ticket || 0) + 1);
	frappe
		.call({ method: "dse.api.contract.preview", args: { doc: frm.doc }, quiet: true })
		.then((r) => {
			// A newer edit, a save, or a different document makes this answer stale.
			const out = r.message;
			if (!out || ticket !== frm.dse_preview_ticket || frm.doc.docstatus !== 0 || frm.dse_saving) return;
			(frm.doc.dse_specification || []).forEach((row) => {
				const calc = out.rows[row.name];
				if (!calc) return;
				row.uom = calc.uom;
				row.quantity = calc.quantity;
				row.rate = calc.rate;
				row.amount = calc.amount;
			});
			// Tell the user straight away if the numbers are too big to save, rather than at save.
			if (out.warning && out.warning !== frm.dse_last_warning) {
				frappe.show_alert({ message: out.warning, indicator: "red" }, 15);
			}
			frm.dse_last_warning = out.warning || null;
			frm.doc.dse_total_contract_value = out.total_contract_value;
			frm.clear_table("dse_materials");
			out.materials.forEach((line) => frm.add_child("dse_materials", line));
			frm.doc.dse_total_material_cost = out.total_material_cost;
			frm.doc.dse_missing_recipes = out.missing_recipes;
			frm.doc.dse_bom_status = out.materials.length ? "Draft" : "Not Calculated";
			[
				"dse_specification",
				"dse_total_contract_value",
				"dse_materials",
				"dse_total_material_cost",
				"dse_missing_recipes",
				"dse_bom_status",
			].forEach((field) => frm.refresh_field(field));
		});
}

frappe.ui.form.on("Contract", {
	setup(frm) {
		// A work item is something you sell; materials are bought.
		frm.set_query("work_item", "dse_specification", () => ({ filters: { is_sales_item: 1, disabled: 0 } }));
		// Only this customer's projects (and projects with no customer) can be picked.
		frm.set_query("dse_project", () =>
			frm.doc.party_type === "Customer" && frm.doc.party_name
				? { filters: { customer: ["in", [frm.doc.party_name, ""]] } }
				: {}
		);
	},

	before_save(frm) {
		// Stop a pending preview from overwriting what the save returns.
		frm.dse_saving = true;
		clearTimeout(frm.dse_preview_timer);
	},

	after_save(frm) {
		frm.dse_saving = false;
	},

	refresh(frm) {
		frm.dse_saving = false;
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
	// Picking the work item fills the component name, the unit and the selling rate.
	work_item(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.work_item) {
			row.uom = null;
			row.rate = 0;
			dse_recalculate(frm, cdt, cdn);
			return;
		}
		frappe
			.call({ method: "dse.api.contract.get_work_item_details", args: { item_code: row.work_item } })
			.then((r) => {
				const item = r.message;
				if (!item || locals[cdt][cdn] !== row || row.work_item !== item.item_code) return;
				// Fill the component unless the user has typed their own name for it.
				if (!row.component || row.component === row.__dse_auto_component) {
					row.component = item.item_name;
				}
				row.__dse_auto_component = item.item_name;
				row.uom = item.uom;
				row.rate = item.rate;
				dse_recalculate(frm, cdt, cdn);
			});
	},
	nos: dse_recalculate,
	length: dse_recalculate,
	width: dse_recalculate,
	height: dse_recalculate,
	rate: dse_recalculate,
	is_deduction: dse_recalculate,
	dse_specification_remove(frm) {
		dse_set_total(frm);
		dse_queue_preview(frm);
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
		dse_queue_preview(frm);
		let msg = __("{0} draft lines were added and marked AI Suggested. Check every line, then save.", [
			out.lines.length,
		]);
		if (out.notes) msg += "<br><br><b>" + __("Notes") + ":</b> " + frappe.utils.escape_html(out.notes);
		if (out.skipped && out.skipped.length)
			msg += "<br><br>" + __("Left out (no matching work item): {0}", [frappe.utils.escape_html(out.skipped.join(", "))]);
		frappe.msgprint({ title: __("AI draft added"), message: msg, indicator: "blue" });
	});
}
