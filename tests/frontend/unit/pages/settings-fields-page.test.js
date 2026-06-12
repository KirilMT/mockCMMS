/**
 * Tests for pages/settings-fields-page.js — field definition CRUD on settings page.
 */

const MODULE_PATH = "../../../../src/static/js/pages/settings-fields-page";

let F;

function jsonResponse(body, ok = true) {
  return Promise.resolve({
    ok: ok,
    status: ok ? 200 : 400,
    json: function () {
      return Promise.resolve(body);
    },
  });
}

function queueFetch(responses) {
  let i = 0;
  global.fetch = jest.fn(function () {
    const r = responses[Math.min(i, responses.length - 1)];
    i += 1;
    if (r instanceof Error) return Promise.reject(r);
    return jsonResponse(r.body, r.ok !== false);
  });
}

function flush() {
  return new Promise(function (resolve) {
    setTimeout(resolve, 0);
  });
}

beforeEach(() => {
  jest.resetModules();
  document.body.innerHTML =
    '<meta name="csrf-token" content="tok456">' +
    '<div class="settings-fields-module" data-fields-module="assets" ' +
    'data-categories="asset_type,cost_center"></div>' +
    '<div id="fieldFormModal">' +
    '<h5 id="fieldFormModalTitle"></h5>' +
    '<input id="fieldId"><input id="fieldModule">' +
    '<input id="fieldLabel"><select id="fieldType">' +
    '<option value="text">Text</option><option value="select">Dropdown</option>' +
    '<option value="reference">Linked record</option>' +
    "</select>" +
    '<div id="fieldSelectHint" style="display: none"></div>' +
    '<div id="fieldReferenceGroup" style="display: none">' +
    '<select id="fieldReferenceTarget">' +
    '<option value="">Select a record source...</option>' +
    '<option value="assets">Asset</option>' +
    '<option value="teams">Team</option>' +
    "</select></div>" +
    '<select id="fieldDependsOn"><option value="">Always show</option></select>' +
    '<div id="fieldDependsOnValueWrap" style="display: none">' +
    '<input id="fieldDependsOnValue"></div>' +
    '<input id="fieldSortOrder"><input type="checkbox" id="fieldIsRequired">' +
    '<input type="checkbox" id="fieldIsActive">' +
    '<button id="fieldFormSave"></button>' +
    "</div>";

  global.ToastNotification = { show: jest.fn() };
  global.showDeleteConfirm = jest.fn(function (form, msg, cb) {
    cb();
  });
  window.jQuery = jest.fn(function () {
    return { modal: jest.fn() };
  });
  jest.spyOn(window, "alert").mockImplementation(() => {});
  queueFetch([{ body: [] }]);
  F = require(MODULE_PATH);
});

afterEach(() => {
  jest.restoreAllMocks();
  delete global.ToastNotification;
  delete global.showDeleteConfirm;
  delete global.fetch;
});

const SAMPLE_FIELD = {
  id: 1,
  module: "assets",
  field_key: "asset_code",
  label: "Asset Code",
  field_type: "text",
  setting_category: null,
  sort_order: 0,
  is_required: true,
  is_active: true,
};

describe("helpers", () => {
  test("fieldTypeLabel humanises known types", () => {
    expect(F.fieldTypeLabel("select")).toBe("Dropdown");
    expect(F.fieldTypeLabel("reference")).toBe("Linked");
    expect(F.fieldTypeLabel("unknown")).toBe("unknown");
  });

  test("fieldsShowToast falls back to alert", () => {
    delete global.ToastNotification;
    F.fieldsShowToast("info", "hi");
    expect(window.alert).toHaveBeenCalledWith("hi");
  });

  test("conditionLabel formats the dependency using the parent label", () => {
    expect(
      F.conditionLabel(
        { depends_on: "order_type", depends_on_value: "PM" },
        { order_type: "Order Type" },
      ),
    ).toBe("Order Type = PM");
  });

  test("conditionLabel falls back to the key and returns empty when unset", () => {
    expect(
      F.conditionLabel(
        { depends_on: "order_type", depends_on_value: "PM" },
        {},
      ),
    ).toBe("order_type = PM");
    expect(F.conditionLabel({ depends_on: "" }, {})).toBe("");
  });
});

describe("rendering", () => {
  test("renderFieldRow includes data attributes", () => {
    const html = F.renderFieldRow(SAMPLE_FIELD, "assets");
    expect(html).toContain('data-field-action="edit"');
    expect(html).toContain("Asset Code");
    expect(html).toContain("badge-info");
  });

  test("renderFieldsModuleHtml shows empty state", () => {
    expect(F.renderFieldsModuleHtml([], "assets")).toContain(
      "No fields configured",
    );
  });

  test("renderFieldsModuleHtml renders table rows", () => {
    const html = F.renderFieldsModuleHtml([SAMPLE_FIELD], "assets");
    expect(html).toContain("Form Fields");
    expect(html).toContain("Asset Code");
    expect(html).not.toContain(">Key<");
  });

  test("renderFieldRow shows the dependency condition and the Always fallback", () => {
    const conditional = F.renderFieldRow(
      { ...SAMPLE_FIELD, depends_on: "order_type", depends_on_value: "PM" },
      "assets",
      { order_type: "Order Type", asset_code: "Asset Code" },
    );
    expect(conditional).toContain("Order Type = PM");
    const always = F.renderFieldRow(SAMPLE_FIELD, "assets", {});
    expect(always).toContain("Always");
  });

  test("renderFieldsModuleHtml shows the Show Only When column header", () => {
    const html = F.renderFieldsModuleHtml([SAMPLE_FIELD], "assets");
    expect(html).toContain("Show Only When");
  });

  test("renderFieldRow renders the inactive/optional branches", () => {
    const html = F.renderFieldRow(
      { ...SAMPLE_FIELD, is_required: false, is_active: false },
      "assets",
    );
    expect(html).toContain("badge-secondary");
    expect(html).toContain("Inactive");
    expect(html).toContain('data-is-required="false"');
    expect(html).toContain('data-is-active="false"');
    expect(html).toContain('<span class="text-muted">No</span>');
  });
});

describe("loadFieldsModule", () => {
  test("fetches and renders fields for a module", async () => {
    queueFetch([{ body: [SAMPLE_FIELD] }]);
    const container = document.querySelector('[data-fields-module="assets"]');
    await F.loadFieldsModule(container);
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/v1/field-definitions?module=assets",
    );
    expect(container.innerHTML).toContain("Asset Code");
  });

  test("shows error state on failure", async () => {
    queueFetch([{ ok: false, body: {} }]);
    const container = document.querySelector('[data-fields-module="assets"]');
    await F.loadFieldsModule(container);
    expect(container.innerHTML).toContain("Error loading");
  });
});

describe("modal form", () => {
  test("openAddFieldForm resets the form", () => {
    F.openAddFieldForm("assets");
    expect(document.getElementById("fieldModule").value).toBe("assets");
    expect(
      document.getElementById("fieldFormModalTitle").textContent,
    ).toContain("Add");
  });

  test("syncSettingCategoryVisibility toggles the select hint", () => {
    document.getElementById("fieldType").value = "text";
    F.syncSettingCategoryVisibility();
    expect(document.getElementById("fieldSelectHint").style.display).toBe(
      "none",
    );
    document.getElementById("fieldType").value = "select";
    F.syncSettingCategoryVisibility();
    expect(document.getElementById("fieldSelectHint").style.display).toBe("");
  });

  test("syncSettingCategoryVisibility toggles the reference target group", () => {
    document.getElementById("fieldType").value = "text";
    F.syncSettingCategoryVisibility();
    expect(document.getElementById("fieldReferenceGroup").style.display).toBe(
      "none",
    );
    document.getElementById("fieldType").value = "reference";
    F.syncSettingCategoryVisibility();
    expect(document.getElementById("fieldReferenceGroup").style.display).toBe(
      "",
    );
  });

  test("syncDependsOnValue hides the wrap and shows a text input for free-form parents", async () => {
    const dependsOn = document.getElementById("fieldDependsOn");
    dependsOn.innerHTML =
      '<option value="">Always show</option><option value="parent">Parent</option>';
    dependsOn.value = "";
    await F.syncDependsOnValue("");
    expect(
      document.getElementById("fieldDependsOnValueWrap").style.display,
    ).toBe("none");
    dependsOn.value = "parent";
    await F.syncDependsOnValue("");
    expect(
      document.getElementById("fieldDependsOnValueWrap").style.display,
    ).toBe("");
    const valueEl = document.getElementById("fieldDependsOnValue");
    expect(valueEl.tagName).toBe("INPUT");
  });

  test("syncDependsOnValue renders a value dropdown from a select parent's options", async () => {
    queueFetch([
      {
        body: [
          {
            id: 5,
            field_key: "report_type",
            label: "Report Type",
            field_type: "select",
            setting_category: "report_type",
          },
        ],
      },
    ]);
    await F.populateDependsOnOptions("reporting", null);
    const dependsOn = document.getElementById("fieldDependsOn");
    dependsOn.value = "report_type";
    queueFetch([
      {
        body: [
          { value: "shift_report", display_name: "Shift Report" },
          { value: "testreporttype", display_name: "TestReportType" },
        ],
      },
    ]);
    await F.syncDependsOnValue("testreporttype");
    const valueEl = document.getElementById("fieldDependsOnValue");
    expect(valueEl.tagName).toBe("SELECT");
    expect(valueEl.value).toBe("testreporttype");
    const optionValues = Array.from(valueEl.options).map((o) => o.value);
    expect(optionValues).toEqual(["", "shift_report", "testreporttype"]);
  });

  test("populateDependsOnOptions lists sibling fields and excludes self", async () => {
    queueFetch([
      {
        body: [
          { id: 1, field_key: "alpha", label: "Alpha" },
          { id: 2, field_key: "beta", label: "Beta" },
        ],
      },
    ]);
    await F.populateDependsOnOptions("assets", 2);
    const options = Array.from(
      document.getElementById("fieldDependsOn").options,
    ).map((o) => o.value);
    expect(options).toEqual(["", "alpha"]);
  });

  test("openEditFieldForm prefills the reference target for linked fields", () => {
    F.openEditFieldForm({
      id: 12,
      module: "maintenance_orders",
      label: "Asset",
      fieldType: "reference",
      settingCategory: "assets",
      sortOrder: 0,
      isRequired: true,
      isActive: true,
    });
    expect(document.getElementById("fieldReferenceTarget").value).toBe(
      "assets",
    );
  });

  test("openEditFieldForm prefills the form from the field data", () => {
    F.openEditFieldForm({
      id: 7,
      module: "assets",
      label: "Serial Number",
      fieldType: "select",
      sortOrder: 3,
      isRequired: true,
      isActive: false,
    });
    expect(document.getElementById("fieldId").value).toBe("7");
    expect(document.getElementById("fieldLabel").value).toBe("Serial Number");
    expect(document.getElementById("fieldType").value).toBe("select");
    expect(document.getElementById("fieldSortOrder").value).toBe("3");
    expect(document.getElementById("fieldIsRequired").checked).toBe(true);
    expect(document.getElementById("fieldIsActive").checked).toBe(false);
    expect(
      document.getElementById("fieldFormModalTitle").textContent,
    ).toContain("Edit");
  });
});

describe("saveFieldDefinition", () => {
  function fillForm(over) {
    document.getElementById("fieldId").value = over.id || "";
    document.getElementById("fieldModule").value = "assets";
    document.getElementById("fieldLabel").value =
      "label" in over ? over.label : "Serial Number";
    document.getElementById("fieldType").value = over.fieldType || "text";
    document.getElementById("fieldSortOrder").value = "0";
    document.getElementById("fieldIsRequired").checked = false;
    document.getElementById("fieldIsActive").checked = true;
  }

  test("POSTs a new field without field_key", async () => {
    fillForm({});
    queueFetch([{ body: {} }, { body: [] }]);
    await F.saveFieldDefinition();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/field-definitions");
    expect(call[1].method).toBe("POST");
    const body = JSON.parse(call[1].body);
    expect(body.module).toBe("assets");
    expect(body).not.toHaveProperty("field_key");
  });

  test("POSTs a select field without a category (auto-created server-side)", async () => {
    fillForm({ fieldType: "select" });
    queueFetch([{ body: {} }, { body: [] }]);
    await F.saveFieldDefinition();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[1].method).toBe("POST");
    const body = JSON.parse(call[1].body);
    expect(body.field_type).toBe("select");
    expect(body).not.toHaveProperty("setting_category");
  });

  test("POSTs a reference field with its link target", async () => {
    fillForm({ fieldType: "reference" });
    document.getElementById("fieldReferenceTarget").value = "teams";
    queueFetch([{ body: {} }, { body: [] }]);
    await F.saveFieldDefinition();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[1].method).toBe("POST");
    const body = JSON.parse(call[1].body);
    expect(body.field_type).toBe("reference");
    expect(body.setting_category).toBe("teams");
  });

  test("blocks a reference field with no link target", async () => {
    fillForm({ fieldType: "reference" });
    document.getElementById("fieldReferenceTarget").value = "";
    await F.saveFieldDefinition();
    await flush();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test("POSTs a conditional field with its dependency", async () => {
    fillForm({});
    const dependsOn = document.getElementById("fieldDependsOn");
    dependsOn.innerHTML =
      '<option value="">Always show</option><option value="parent">Parent</option>';
    dependsOn.value = "parent";
    document.getElementById("fieldDependsOnValue").value = "true";
    queueFetch([{ body: {} }, { body: [] }]);
    await F.saveFieldDefinition();
    await flush();
    const body = JSON.parse(global.fetch.mock.calls[0][1].body);
    expect(body.depends_on).toBe("parent");
    expect(body.depends_on_value).toBe("true");
  });

  test("blocks a conditional field with no condition value", async () => {
    fillForm({});
    const dependsOn = document.getElementById("fieldDependsOn");
    dependsOn.innerHTML =
      '<option value="">Always show</option><option value="parent">Parent</option>';
    dependsOn.value = "parent";
    document.getElementById("fieldDependsOnValue").value = "";
    await F.saveFieldDefinition();
    await flush();
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test("PUTs an existing field on edit and toasts success", async () => {
    fillForm({ id: "9" });
    queueFetch([{ body: {} }, { body: [] }]);
    await F.saveFieldDefinition();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/field-definitions/9");
    expect(call[1].method).toBe("PUT");
    const body = JSON.parse(call[1].body);
    expect(body).not.toHaveProperty("module");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Field updated.",
      "success",
    );
  });

  test("surfaces a server error message", async () => {
    fillForm({});
    queueFetch([{ ok: false, body: { error: "duplicate field" } }]);
    await F.saveFieldDefinition();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "duplicate field",
      "error",
    );
  });

  test("surfaces a network error when saving", async () => {
    fillForm({});
    queueFetch([new Error("network")]);
    await F.saveFieldDefinition();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error saving field.",
      "error",
    );
  });
});

describe("deleteFieldDefinition", () => {
  test("deletes after confirmation and reloads", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    F.deleteFieldDefinition(4, "assets", "Serial Number");
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/field-definitions/4");
    expect(call[1].method).toBe("DELETE");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Field deleted.",
      "info",
    );
  });

  test("surfaces a server error on delete", async () => {
    queueFetch([{ ok: false, body: { error: "in use" } }]);
    F.deleteFieldDefinition(4, "assets", "Serial Number");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "in use",
      "error",
    );
  });

  test("surfaces a network error on delete", async () => {
    queueFetch([new Error("network")]);
    F.deleteFieldDefinition(4, "assets", "Serial Number");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error deleting field.",
      "error",
    );
  });
});

describe("handleFieldAction", () => {
  function buttonWith(attrs) {
    const b = document.createElement("button");
    Object.keys(attrs).forEach(function (k) {
      b.setAttribute(k, attrs[k]);
    });
    document.body.appendChild(b);
    return b;
  }

  test("ignores clicks that are not on an action element", () => {
    const div = document.createElement("div");
    document.body.appendChild(div);
    expect(() => F.handleFieldAction({ target: div })).not.toThrow();
  });

  test("routes add clicks to openAddFieldForm", () => {
    const button = buttonWith({
      "data-field-action": "add",
      "data-module": "assets",
    });
    F.handleFieldAction({ target: button });
    expect(document.getElementById("fieldModule").value).toBe("assets");
  });

  test("routes edit clicks to openEditFieldForm", () => {
    const button = buttonWith({
      "data-field-action": "edit",
      "data-id": "11",
      "data-module": "assets",
      "data-label": "Serial Number",
      "data-field-type": "text",
      "data-sort-order": "2",
      "data-is-required": "true",
      "data-is-active": "false",
    });
    F.handleFieldAction({ target: button });
    expect(document.getElementById("fieldId").value).toBe("11");
    expect(document.getElementById("fieldSortOrder").value).toBe("2");
    expect(document.getElementById("fieldIsRequired").checked).toBe(true);
    expect(document.getElementById("fieldIsActive").checked).toBe(false);
  });

  test("routes delete clicks to deleteFieldDefinition", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    const button = buttonWith({
      "data-field-action": "delete",
      "data-id": "11",
      "data-module": "assets",
      "data-label": "Serial Number",
    });
    F.handleFieldAction({ target: button });
    await flush();
    expect(global.showDeleteConfirm).toHaveBeenCalled();
    expect(global.fetch.mock.calls[0][1].method).toBe("DELETE");
  });
});

describe("refreshModuleDropdownCategories", () => {
  beforeEach(() => {
    document.body.innerHTML +=
      '<div class="settings-module" data-settings-module="assets" ' +
      'data-categories="asset_type"></div>';
  });

  test("updates the dropdown pane attributes and re-renders it", async () => {
    global.loadModule = jest.fn();
    queueFetch([
      {
        body: {
          categories: ["asset_type", "assets__zone"],
          labels: { assets__zone: "Zone" },
        },
      },
    ]);
    await F.refreshModuleDropdownCategories("assets");
    const container = document.querySelector('[data-settings-module="assets"]');
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/v1/settings/categories?module=assets",
    );
    expect(container.getAttribute("data-categories")).toBe(
      "asset_type,assets__zone",
    );
    expect(JSON.parse(container.getAttribute("data-category-labels"))).toEqual({
      assets__zone: "Zone",
    });
    expect(global.loadModule).toHaveBeenCalledWith(container);
    delete global.loadModule;
  });

  test("is a no-op when the module's dropdown pane is absent", async () => {
    const before = global.fetch.mock.calls.length;
    await F.refreshModuleDropdownCategories("nonexistent");
    expect(global.fetch.mock.calls.length).toBe(before);
  });

  test("swallows fetch errors without throwing", async () => {
    queueFetch([{ ok: false, body: {} }]);
    await expect(
      F.refreshModuleDropdownCategories("assets"),
    ).resolves.toBeUndefined();
  });
});

describe("initSettingsFieldsPage", () => {
  test("loads modules and wires save button", async () => {
    queueFetch([{ body: [] }]);
    F.initSettingsFieldsPage();
    await flush();
    expect(global.fetch).toHaveBeenCalled();
    document.getElementById("fieldLabel").value = "";
    document.getElementById("fieldFormSave").click();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Label is required.",
      "error",
    );
  });
});
