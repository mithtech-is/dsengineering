// DSE additions to the Purchase Order form: ask for a reason before either rejection.

const DSE_REJECTIONS = {
	Reject: { field: "dse_md_rejection_reason", label: __("MD rejection reason") },
	"Vendor Rejects": { field: "dse_vendor_rejection_reason", label: __("Vendor rejection reason") },
};

frappe.ui.form.on("Purchase Order", {
	before_workflow_action(frm) {
		const rejection = DSE_REJECTIONS[frm.selected_workflow_action];
		if (!rejection) return;
		return new Promise((resolve, reject) => {
			// The framework freezes the page while a workflow action runs.
			frappe.dom.unfreeze();
			const dialog = new frappe.ui.Dialog({
				title: rejection.label,
				fields: [{ fieldname: "reason", fieldtype: "Small Text", label: rejection.label, reqd: 1 }],
				primary_action_label: __("Reject"),
				primary_action(values) {
					dialog.hide();
					frappe.db
						.set_value("Purchase Order", frm.doc.name, rejection.field, values.reason)
						.then(() => frm.reload_doc())
						.then(() => resolve())
						.catch(reject);
				},
			});
			dialog.onhide = () => {
				if (!dialog.get_value("reason")) reject();
			};
			dialog.show();
		});
	},

	refresh(frm) {
		const state = frm.doc.workflow_state;
		if (state === "Rejected by MD" && frm.doc.dse_md_rejection_reason) {
			frm.dashboard.set_headline_alert(__("Rejected by MD: {0}", [frm.doc.dse_md_rejection_reason]), "red");
		} else if (state === "Rejected by Vendor" && frm.doc.dse_vendor_rejection_reason) {
			frm.dashboard.set_headline_alert(
				__("Rejected by vendor: {0}", [frm.doc.dse_vendor_rejection_reason]),
				"red"
			);
		} else if (state === "Pending Vendor Approval") {
			frm.dashboard.set_headline_alert(
				__("Waiting for the vendor. They can answer at /vendor-approvals, or record their answer here."),
				"blue"
			);
		}
	},
});
