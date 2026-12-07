app_name = "dse"
app_title = "DSE Construction"
app_publisher = "DS Engineering"
app_description = "Contract-to-billing flow for DS Engineering: site specification, BOM and two-step purchase order approval"
app_email = "admin@dse.localhost"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "dse",
# 		"logo": "/assets/dse/logo.png",
# 		"title": "DSE Construction",
# 		"route": "/dse",
# 		"has_permission": "dse.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `dse/dock/dse/dse.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/dse/css/dse.css"
# app_include_js = "/assets/dse/js/dse.js"

# include js, css files in header of web template
# web_include_css = "/assets/dse/css/dse.css"
# web_include_js = "/assets/dse/js/dse.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "dse/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "dse/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "dse.utils.jinja_methods",
# 	"filters": "dse.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "dse.install.before_install"
# after_install = "dse.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "dse.uninstall.before_uninstall"
# after_uninstall = "dse.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "dse.utils.before_app_install"
# after_app_install = "dse.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "dse.utils.before_app_uninstall"
# after_app_uninstall = "dse.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "dse.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "dse.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "dse.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["dse.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"dse.tasks.all"
# 	],
# 	"daily": [
# 		"dse.tasks.daily"
# 	],
# 	"hourly": [
# 		"dse.tasks.hourly"
# 	],
# 	"weekly": [
# 		"dse.tasks.weekly"
# 	],
# 	"monthly": [
# 		"dse.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "dse.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "dse.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "dse.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "dse.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["dse.utils.before_request"]
# after_request = ["dse.utils.after_request"]

# Job Events
# ----------
# before_job = ["dse.utils.before_job"]
# after_job = ["dse.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"dse.auth.validate"
# ]

# on_social_login = "dse.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# ---------------------------------------------------------------- DSE flow

# Shows "Construction" as its own app on the desktop; it opens the Construction module.
add_to_apps_screen = [
	{
		"name": "dse",
		"logo": "/assets/dse/images/construction-logo.svg",
		"title": "Construction",
		"route": "/desk/construction",
		"has_permission": "dse.api.permission.has_app_permission",
	}
]

# A vendor lands on their approvals page after login. This is decided per user, not per role:
# Administrator holds every role, Supplier included, and must still land on the desk.
get_website_user_home_page = "dse.api.permission.website_user_home_page"

required_apps = ["erpnext"]

after_install = "dse.setup.install.after_install"
after_migrate = "dse.setup.install.after_migrate"

# Form scripts added to ERPNext's own doctypes
doctype_js = {
	"Contract": "public/js/contract.js",
	"Purchase Order": "public/js/purchase_order.js",
}

_refresh_charts = "dse.api.dashboard.clear_chart_cache"

doc_events = {
	"Contract": {
		"validate": "dse.api.contract.validate",
		"before_submit": "dse.api.contract.before_submit",
		"before_update_after_submit": "dse.api.contract.before_update_after_submit",
		"on_update": _refresh_charts,
		"on_submit": _refresh_charts,
		"on_cancel": _refresh_charts,
		"on_trash": _refresh_charts,
	},
	"Purchase Order": {
		"validate": "dse.api.purchase_order.validate",
		"before_submit": "dse.api.purchase_order.before_submit",
		"on_update": _refresh_charts,
		"on_submit": _refresh_charts,
		"on_cancel": _refresh_charts,
		"on_trash": _refresh_charts,
	},
}

# Portal menu entry for vendors
standard_portal_menu_items = [
	{"title": "PO Approvals", "route": "/vendor-approvals", "role": "Supplier"},
]
