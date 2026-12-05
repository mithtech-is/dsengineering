"""Step 3: AI draft estimate.

Reads the contract's scope of work and proposes specification lines (component, work
item, Nos, dimensions). It can only pick work items that already exist with a submitted
BOM, so the materials always come from your own recipes, never from the model. Nothing
is saved: the lines are returned to the form for a person to review.
"""

import json

import frappe
from frappe import _

DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """You help a construction company turn a written scope of work into a draft \
site specification for estimating.

You are given the scope and a catalogue of work items. Each work item has a unit of measure \
and a material recipe behind it. Produce one specification line per distinct building \
component.

Rules:
- Use only work_item codes from the catalogue. If nothing in the catalogue fits a piece of \
the scope, leave it out and mention it in `notes` instead of forcing a poor match.
- Dimensions are in metres. Fill only the dimensions that the work item's unit needs: for \
a volume unit give length, width and height; for an area unit give two of them; for a \
length unit give length; for a count unit give only nos. Use 0 for a dimension that does \
not apply.
- `nos` is the number of identical components.
- Add a separate line with is_deduction true for door and window openings in walls when \
the scope gives their sizes.
- Take every number from the scope. Where the scope does not state a dimension, use a \
typical value and say so in that line's `assumption`; otherwise leave `assumption` empty.
- This is a draft that a person will check, so prefer a clear, reviewable breakdown over a \
clever one."""

OUTPUT_SCHEMA = {
	"type": "object",
	"properties": {
		"lines": {
			"type": "array",
			"items": {
				"type": "object",
				"properties": {
					"component": {"type": "string"},
					"work_item": {"type": "string"},
					"nos": {"type": "number"},
					"length": {"type": "number"},
					"width": {"type": "number"},
					"height": {"type": "number"},
					"is_deduction": {"type": "boolean"},
					"assumption": {"type": "string"},
				},
				"required": ["component", "work_item", "nos", "length", "width", "height", "is_deduction", "assumption"],
				"additionalProperties": False,
			},
		},
		"notes": {"type": "string"},
	},
	"required": ["lines", "notes"],
	"additionalProperties": False,
}


def work_item_catalogue() -> list[dict]:
	"""Work items the AI may choose from: sales items with a submitted, active BOM."""
	boms = frappe.get_all(
		"BOM", filters={"docstatus": 1, "is_active": 1}, fields=["item"], distinct=True, ignore_permissions=True
	)
	codes = [b.item for b in boms]
	if not codes:
		return []
	return frappe.get_all(
		"Item",
		# Work items are things that are sold; a bought material that happens to have a BOM is not one.
		filters={"name": ["in", codes], "disabled": 0, "is_sales_item": 1},
		fields=["name as work_item", "item_name", "stock_uom as unit", "description"],
		ignore_permissions=True,
	)


@frappe.whitelist()
def draft_specification(scope: str):
	"""Return proposed specification lines for a scope of work. Saves nothing."""
	frappe.has_permission("Contract", "write", throw=True)
	scope = (scope or "").strip()
	if not scope:
		frappe.throw(_("Write the Scope of Work first; the AI draft reads it."))

	settings = frappe.get_cached_doc("DSE Settings")
	if not settings.enable_ai:
		frappe.throw(_("AI draft is switched off. Turn it on in DSE Settings and add an API key."))
	api_key = settings.get_password("ai_api_key", raise_exception=False)
	if not api_key:
		frappe.throw(_("No AI API key is set in DSE Settings."))

	catalogue = work_item_catalogue()
	if not catalogue:
		frappe.throw(_("No work item has a submitted BOM yet, so there is nothing for the AI to choose from."))
	for entry in catalogue:
		entry["description"] = frappe.utils.strip_html(entry.get("description") or "")[:200]

	try:
		import anthropic
	except ImportError:
		frappe.throw(_("The anthropic Python package is not installed. Run: bench setup requirements"))

	client = anthropic.Anthropic(api_key=api_key)
	user_message = (
		"<catalogue>\n" + json.dumps(catalogue, indent=1) + "\n</catalogue>\n\n"
		"<scope>\n" + scope + "\n</scope>\n\n"
		"Draft the specification lines for this scope."
	)
	try:
		# `fallbacks="default"` lets the API re-run the request on another model if the
		# first one declines, instead of failing the draft.
		response = client.beta.messages.create(
			model=settings.ai_model or DEFAULT_MODEL,
			max_tokens=16000,
			betas=["server-side-fallback-2026-07-01"],
			fallbacks="default",
			system=SYSTEM_PROMPT,
			messages=[{"role": "user", "content": user_message}],
			output_config={"format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
		)
	except anthropic.AuthenticationError:
		frappe.throw(_("The AI API key in DSE Settings was not accepted."))
	except anthropic.NotFoundError:
		frappe.throw(_("The AI model named in DSE Settings was not found."))
	except anthropic.RateLimitError:
		frappe.throw(_("The AI service is rate limiting requests. Try again in a minute."))
	except anthropic.APIStatusError as e:
		frappe.log_error(title="DSE AI draft failed", message=str(e))
		frappe.throw(_("The AI service returned an error ({0}).").format(e.status_code))
	except anthropic.APIConnectionError:
		frappe.throw(_("Could not reach the AI service. Check the internet connection."))

	if response.stop_reason == "refusal":
		frappe.throw(_("The AI declined to draft this scope."))
	if response.stop_reason == "max_tokens":
		frappe.throw(_("The scope is too long for one draft. Split it into parts and draft each."))

	text = next((block.text for block in response.content if block.type == "text"), None)
	if not text:
		frappe.throw(_("The AI returned no draft."))
	data = json.loads(text)

	known = {entry["work_item"]: entry for entry in catalogue}
	lines, skipped = [], []
	for line in data.get("lines", []):
		if line.get("work_item") not in known:
			skipped.append(line.get("component") or line.get("work_item") or "?")
			continue
		lines.append(
			{
				"component": line["component"],
				"work_item": line["work_item"],
				"uom": known[line["work_item"]]["unit"],
				"nos": max(float(line.get("nos") or 1), 0),
				"length": max(float(line.get("length") or 0), 0),
				"width": max(float(line.get("width") or 0), 0),
				"height": max(float(line.get("height") or 0), 0),
				"is_deduction": 1 if line.get("is_deduction") else 0,
				"remarks": line.get("assumption") or "",
				"ai_suggested": 1,
			}
		)
	return {"lines": lines, "notes": data.get("notes") or "", "skipped": skipped}
