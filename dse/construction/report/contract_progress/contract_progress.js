frappe.query_reports["Contract Progress"] = {
	filters: [
		{
			fieldname: "waiting_on",
			label: __("Waiting On"),
			fieldtype: "Select",
			options: ["", "Managing Director", "Office", "Vendor", "Stores", "Accounts"],
		},
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "project", label: __("Project"), fieldtype: "Link", options: "Project" },
		{ fieldname: "include_complete", label: __("Also show completed contracts"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "waiting_on" && data && data.waiting_on) {
			const colors = { "Managing Director": "orange", Office: "red", Vendor: "blue", Stores: "green", Accounts: "green" };
			value = `<span class="indicator-pill ${colors[data.waiting_on] || "gray"}">${value}</span>`;
		}
		if (column.fieldname === "next_step" && data && data.next_step) {
			value = `<b>${value}</b>`;
		}
		return value;
	},
};
