frappe.query_reports["Pending Purchase Order Approvals"] = {
	filters: [
		{
			fieldname: "show",
			label: __("Show"),
			fieldtype: "Select",
			options: ["Waiting for approval", "Approved", "Rejected", "All"],
			default: "Waiting for approval",
		},
		{
			fieldname: "waiting_on",
			label: __("Waiting On"),
			fieldtype: "Select",
			options: ["", "Managing Director", "Vendor"],
		},
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
		{ fieldname: "from_date", label: __("Order Date From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("Order Date To"), fieldtype: "Date" },
		{
			fieldname: "include_rejected",
			label: __("Also show rejected orders back with the office"),
			fieldtype: "Check",
			depends_on: "eval:!doc.waiting_on",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "waiting_on" && data) {
			const color =
				data.state === "Pending MD Approval" || data.state === "Contract to sign"
					? "orange"
					: data.state === "Pending Vendor Approval"
						? "blue"
						: data.state === "Approved"
							? "green"
							: "red";
			value = `<span class="indicator-pill ${color}">${value}</span>`;
		}
		if (column.fieldname === "days_waiting" && data && data.days_waiting > 3) {
			value = `<span style="color: var(--red-600); font-weight: 600">${value}</span>`;
		}
		return value;
	},
};
