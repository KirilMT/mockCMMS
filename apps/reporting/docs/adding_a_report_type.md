# Adding a New Report Type (Code-Driven)

Report types in mockCMMS are **code-driven**, not configurable from the UI. Each
type has its own aggregation, detail view, inline editing, and export — because
real reports differ too much to be expressed by a single generic, form-driven
template. (See the architecture decision that retired UI-defined report types.)

This guide is the **copy-this pattern**: follow the steps, using the existing
`shift_report` and `weekend_report` types as your reference implementation.

> Keep the two stable concerns separate:
>
> - **Custom Fields** (Settings → Fields) let admins add extra _columns/values_
>   to an existing module (including reporting). Use these for small, bounded
>   additions — never to define a whole new report type.
> - **Managed Enums** (Settings) let admins _relabel_ protected dropdown options.
>   Relabelling is fine; adding a new functional report type is a code change.

---

## The single source of truth

`apps/reporting/src/routes/reporting.py` defines:

```python
CODED_REPORT_TYPES = frozenset({"shift_report", "weekend_report"})
```

`generate_report` rejects any `report_type` not in this set. Adding a new type
means adding it here **and** wiring up the pieces below.

---

## Checklist

Use `<new_type>` as the machine value (e.g. `monthly_summary`).

### 1. Register the managed enum option (protected)

`src/services/db_seeding.py` → `_DEFAULT_SETTINGS`, the `report_type` block:

```python
{
    "category": "report_type",
    "module": "reporting",
    "protected": True,
    "values": [
        ("shift_report", "Shift Production Report"),
        ("weekend_report", "Weekend Task Report"),
        ("<new_type>", "My New Report"),   # <-- add
    ],
},
```

This makes the type appear in the Generate Report dropdown with a relabel-able
display name. (If the new form needs its own shift/option enum, add a new
category here too — see `shift_name` / `weekend_shift`.)

### 2. Allow the type in code

`apps/reporting/src/routes/reporting.py`:

```python
CODED_REPORT_TYPES = frozenset({"shift_report", "weekend_report", "<new_type>"})
```

### 3. Add the generate branch

In `generate_report` (`reporting.py`), add an `elif` next to the shift/weekend
branches. Validate required inputs, call your aggregator, build `title`,
`parameters`, and `data` (always include `data["report_type"] = "<new_type>"`):

```python
elif report_type == "<new_type>":
    period = request.form.get("period")
    if not period:
        flash("Period is required.", "danger")
        return redirect(url_for("reporting.index"))
    title = f"My New Report - {period}"
    parameters = {"period": period}
    aggregator = da_service.DataAggregator()
    data = aggregator.get_aggregated_<new_type>_data(period)
    data["report_type"] = "<new_type>"
```

### 4. Add the aggregator method

`apps/reporting/src/services/data_aggregator.py` — add
`get_aggregated_<new_type>_data(...)` mirroring `get_aggregated_shift_data` /
`get_aggregated_weekend_data`. Return a `dict` (the report `data`), and put
display metadata under `data["report_info"]` (`date`, `team_name`, …).

### 5. Add the detail template + route branch

- Create `apps/reporting/src/templates/<new_type>_report_detail.html`
  (copy `shift_report_detail.html`; reuse `report-detail.css` for the shared
  look — header, metadata row, sections).
- In `report_detail` (`reporting.py`), pick the template:

```python
template_name = "shift_report_detail.html"
if report.report_type == "weekend_report":
    template_name = "weekend_report_detail.html"
elif report.report_type == "<new_type>":
    template_name = "<new_type>_report_detail.html"
```

If your report shows live MO/asset-derived sections, add a dynamic-refresh
branch in `report_detail` like the shift/weekend ones.

### 6. Inline editing (optional)

If sections are editable, extend `update_report_data` (`reporting.py`) with the
new section keys, and add the matching JS interactions in the detail template /
`static/js`.

### 7. Export (text + markdown)

`apps/reporting/src/services/report_generator.py`:

- Add `_generate_<new_type>_report_text(self, f, data, title)` and
  `_generate_<new_type>_report_markdown(self, f, data, title)`.
- Wire them into the dispatchers `_generate_text_report` and
  `_generate_markdown_report` (the `rtype == ...` checks). The generic
  fallback remains only for legacy data.

### 8. Generate form UI

`apps/reporting/src/templates/reporting.html` (modal) and
`report_generate.html`:

- Add a `<div id="<new_type>_params" style="display:none">…</div>` block with
  your inputs.
- Extend the toggle JS (`applyReportTypeToggle` in `reporting.html`,
  `toggleParameters` in `report_generate.html`) to show your block for
  `<new_type>`. Inputs in hidden blocks are auto-disabled so a hidden
  `required` field never blocks submit.

### 9. Tests (required)

Mirror the shift/weekend tests in
`apps/reporting/tests/backend/functional/test_reporting_routes.py`:

- generate creates the record with the expected `data`/`parameters`
- detail renders the new template
- export (markdown + txt) contains the expected content
- unknown types are still rejected

Add the type to `tests/backend/unit/test_db_seeding_unit.py` enum assertions if
you seeded a new managed enum.

---

## Reference implementations

| Concern     | Shift                                           | Weekend                                       |
| ----------- | ----------------------------------------------- | --------------------------------------------- |
| Generate    | `reporting.py` `generate_report` (shift branch) | `generate_report` (weekend branch)            |
| Aggregation | `data_aggregator.get_aggregated_shift_data`     | `data_aggregator.get_aggregated_weekend_data` |
| Detail      | `templates/shift_report_detail.html`            | `templates/weekend_report_detail.html`        |
| Inline edit | `reporting.py` `update_report_data`             | `reporting.py` `update_report_data`           |
| Export      | `report_generator._generate_shift_report_*`     | `report_generator._generate_weekend_report_*` |
| Form params | `reporting.html` `#shift_params`                | `reporting.html` `#weekend_params`            |
