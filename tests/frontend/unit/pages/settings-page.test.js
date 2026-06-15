/**
 * Tests for pages/settings-page.js — the dedicated settings page: rendering,
 * fetch-based CRUD, modal form, toasts, and delete confirmation.
 */

const MODULE_PATH = "../../../../src/static/js/pages/settings-page";

let S;

function jsonResponse(body, ok = true, status = 200) {
  return Promise.resolve({
    ok: ok,
    status: status,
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
    return jsonResponse(r.body, r.ok !== false, r.status || 200);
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
    '<meta name="csrf-token" content="tok123">' +
    '<div id="settings-tabContent">' +
    '<div class="settings-module" data-settings-module="assets" ' +
    'data-categories="asset_type,cost_center,asset_status"></div>' +
    '<div class="settings-module" data-settings-module="users"></div>' +
    "</div>" +
    '<div id="settingFormModal">' +
    '<h5 id="settingFormModalTitle"></h5>' +
    '<input id="settingId"><input id="settingModule"><input id="settingCategory">' +
    '<input id="settingDisplayName">' +
    '<input id="settingSortOrder">' +
    '<input type="checkbox" id="settingIsActive">' +
    '<button id="settingFormSave"></button>' +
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
  S = require(MODULE_PATH);
});

afterEach(() => {
  jest.restoreAllMocks();
  delete global.ToastNotification;
  delete global.showDeleteConfirm;
  delete global.fetch;
});

const SAMPLE = [
  {
    id: 1,
    category: "asset_type",
    value: "robot",
    display_name: "Robot",
    sort_order: 0,
    is_active: true,
    module: "assets",
  },
  {
    id: 2,
    category: "asset_type",
    value: "line",
    display_name: "Line",
    sort_order: 1,
    is_active: false,
    module: "assets",
  },
  {
    id: 3,
    category: "cost_center",
    value: "paint",
    display_name: "Paint",
    sort_order: 0,
    is_active: true,
    module: "assets",
  },
];

describe("helpers", () => {
  test("csrfToken reads the meta tag and falls back to empty string", () => {
    expect(S.csrfToken()).toBe("tok123");
    document.querySelector('meta[name="csrf-token"]').remove();
    expect(S.csrfToken()).toBe("");
  });

  test("escapeHtml escapes markup and handles null", () => {
    expect(S.escapeHtml("<b>x</b>")).toBe("&lt;b&gt;x&lt;/b&gt;");
    expect(S.escapeHtml(null)).toBe("");
  });

  test("escapeAttr escapes quotes and handles null", () => {
    expect(S.escapeAttr("a\"b'c&d")).toBe("a&quot;b&#39;c&amp;d");
    expect(S.escapeAttr(null)).toBe("");
  });

  test("categoryLabel humanises keys and expands mo", () => {
    expect(S.categoryLabel("asset_type")).toBe("Asset Type");
    expect(S.categoryLabel("mo_status")).toBe("MO Status");
  });

  test("categoryLabel prefers a friendly label from the label map", () => {
    expect(
      S.categoryLabel("assets__region", { assets__region: "Service Region" }),
    ).toBe("Service Region");
  });

  test("parseCategoryLabels reads JSON and falls back to {} on bad data", () => {
    const good = document.createElement("div");
    good.setAttribute("data-category-labels", '{"assets__region":"Region"}');
    expect(S.parseCategoryLabels(good)).toEqual({ assets__region: "Region" });

    const bad = document.createElement("div");
    bad.setAttribute("data-category-labels", "{not valid json");
    expect(S.parseCategoryLabels(bad)).toEqual({});
  });

  test("groupByCategory groups rows by their category", () => {
    const grouped = S.groupByCategory(SAMPLE);
    expect(Object.keys(grouped).sort()).toEqual(["asset_type", "cost_center"]);
    expect(grouped.asset_type).toHaveLength(2);
  });

  test("showToast falls back to alert when ToastNotification is absent", () => {
    delete global.ToastNotification;
    S.showToast("info", "hi");
    expect(window.alert).toHaveBeenCalledWith("hi");
  });
});

describe("rendering", () => {
  test("renderRow shows active and inactive badges with data attributes", () => {
    const active = S.renderRow(SAMPLE[0], "assets");
    expect(active).toContain("badge-success");
    // No standalone Value column: display name, order, active, actions only.
    expect((active.match(/<td/g) || []).length).toBe(4);
    expect(active).toContain('data-action="edit"');
    expect(active).toContain('data-id="1"');
    expect(active).toContain('data-is-active="true"');
    const inactive = S.renderRow(SAMPLE[1], "assets");
    expect(inactive).toContain("badge-secondary");
    expect(inactive).toContain('data-is-active="false"');
  });

  test("renderCategoryCard escapes the heading and adds an Add button", () => {
    const html = S.renderCategoryCard("<x>", SAMPLE.slice(0, 1), "assets");
    expect(html).toContain("&lt;X&gt;");
    expect(html).toContain('data-action="add"');
    expect(html).toContain('data-category="<x>"');
  });

  test("renderModuleHtml omits categories not in the authoritative order list", () => {
    // cost_center has values in SAMPLE but is not an authoritative category here,
    // so it must not render — it would be an orphan from a deleted field.
    const html = S.renderModuleHtml(SAMPLE, "assets", ["asset_type"]);
    expect(html).toContain("Asset Type");
    expect(html).not.toContain("Cost Center");
  });

  test("renderModuleHtml shows the empty state when no categories are authoritative", () => {
    expect(S.renderModuleHtml(SAMPLE, "assets")).toContain(
      "No settings configured",
    );
  });

  test("renderModuleHtml honours the explicit category order", () => {
    const rows = [
      { ...SAMPLE[2] },
      {
        id: 4,
        category: "asset_status",
        value: "operational",
        display_name: "Operational",
        sort_order: 0,
        is_active: true,
        module: "assets",
      },
      { ...SAMPLE[0] },
    ];
    const order = ["asset_type", "cost_center", "asset_status"];
    const html = S.renderModuleHtml(rows, "assets", order);
    expect(html.indexOf("Asset Type")).toBeLessThan(
      html.indexOf("Cost Center"),
    );
    expect(html.indexOf("Cost Center")).toBeLessThan(
      html.indexOf("Asset Status"),
    );
  });

  test("orderedCategories appends unlisted categories alphabetically", () => {
    const grouped = { zeta: [], asset_type: [], alpha: [] };
    expect(S.orderedCategories(grouped, ["asset_type"])).toEqual([
      "asset_type",
      "alpha",
      "zeta",
    ]);
  });

  test("renderModuleHtml shows an empty state when there are no settings", () => {
    expect(S.renderModuleHtml([], "assets")).toContain(
      "No settings configured",
    );
  });

  test("renderRow flags protected rows and hides their delete button", () => {
    const html = S.renderRow(
      {
        id: 9,
        category: "report_type",
        value: "shift_report",
        display_name: "Shift Production Report",
        sort_order: 0,
        is_active: true,
        module: "reporting",
        is_protected: true,
      },
      "reporting",
    );
    expect(html).toContain("System");
    expect(html).toContain('data-is-protected="true"');
    expect(html).not.toContain('data-action="delete"');
  });

  test("renderRow keeps the delete button for unprotected rows", () => {
    const html = S.renderRow(SAMPLE[0], "assets");
    expect(html).toContain('data-action="delete"');
    expect(html).toContain('data-is-protected="false"');
    expect(html).not.toContain("System");
  });
});

describe("loadModule", () => {
  test("fetches and renders the module's settings", async () => {
    queueFetch([{ body: SAMPLE }]);
    const container = document.querySelector('[data-settings-module="assets"]');
    await S.loadModule(container);
    expect(global.fetch).toHaveBeenCalledWith("/api/v1/settings?module=assets");
    expect(container.innerHTML).toContain("Asset Type");
  });

  test("renders an error state when the request fails", async () => {
    queueFetch([{ ok: false, status: 500, body: {} }]);
    const container = document.querySelector('[data-settings-module="assets"]');
    await S.loadModule(container);
    expect(container.innerHTML).toContain("Error loading settings");
  });

  test("loadAllModules loads every module container", async () => {
    queueFetch([{ body: [] }]);
    S.loadAllModules();
    await flush();
    expect(global.fetch).toHaveBeenCalledTimes(2);
  });
});

describe("modal form", () => {
  test("openAddForm resets fields and shows the modal", () => {
    S.openAddForm("assets", "asset_type");
    expect(document.getElementById("settingModule").value).toBe("assets");
    expect(document.getElementById("settingCategory").value).toBe("asset_type");
    expect(document.getElementById("settingDisplayName").value).toBe("");
    expect(
      document.getElementById("settingFormModalTitle").textContent,
    ).toContain("Add Asset Type");
    expect(window.jQuery).toHaveBeenCalledWith("#settingFormModal");
  });

  test("openEditForm prefills fields", () => {
    S.openEditForm({
      id: 5,
      module: "assets",
      category: "asset_type",
      value: "robot",
      displayName: "Robot",
      sortOrder: 2,
      isActive: false,
    });
    expect(document.getElementById("settingId").value).toBe("5");
    expect(document.getElementById("settingDisplayName").value).toBe("Robot");
    expect(document.getElementById("settingIsActive").checked).toBe(false);
    expect(
      document.getElementById("settingFormModalTitle").textContent,
    ).toContain("Edit");
  });

  test("openEditForm disables the active toggle for protected options", () => {
    S.openEditForm({
      id: 9,
      module: "reporting",
      category: "report_type",
      value: "shift_report",
      displayName: "Shift Production Report",
      sortOrder: 0,
      isActive: true,
      isProtected: true,
    });
    expect(document.getElementById("settingIsActive").disabled).toBe(true);
  });

  test("openAddForm re-enables the active toggle after a protected edit", () => {
    document.getElementById("settingIsActive").disabled = true;
    S.openAddForm("assets", "asset_type");
    expect(document.getElementById("settingIsActive").disabled).toBe(false);
  });

  test("openAddForm does not throw when jQuery is unavailable", () => {
    delete window.jQuery;
    expect(() => S.openAddForm("assets", "asset_type")).not.toThrow();
  });

  test("openAddForm tolerates a missing field element", () => {
    document.getElementById("settingId").remove();
    expect(() => S.openAddForm("assets", "asset_type")).not.toThrow();
  });
});

describe("saveSetting", () => {
  function fillForm(over) {
    document.getElementById("settingId").value = over.id || "";
    document.getElementById("settingModule").value = "assets";
    document.getElementById("settingCategory").value = "asset_type";
    document.getElementById("settingDisplayName").value =
      "displayName" in over ? over.displayName : "Robot";
    document.getElementById("settingSortOrder").value = over.sortOrder || "0";
    document.getElementById("settingIsActive").checked = true;
  }

  test("POSTs a new setting (no internal key) and reloads on success", async () => {
    fillForm({});
    queueFetch([{ body: {} }, { body: [] }]);
    await S.saveSetting();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/settings");
    expect(call[1].method).toBe("POST");
    const body = JSON.parse(call[1].body);
    expect(body).toMatchObject({
      category: "asset_type",
      display_name: "Robot",
      module: "assets",
    });
    expect(body).not.toHaveProperty("value");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Setting created.",
      "success",
    );
  });

  test("PUTs an existing setting on edit", async () => {
    fillForm({ id: "7" });
    queueFetch([{ body: {} }, { body: [] }]);
    await S.saveSetting();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/settings/7");
    expect(call[1].method).toBe("PUT");
    const body = JSON.parse(call[1].body);
    expect(body).not.toHaveProperty("value");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Setting updated.",
      "success",
    );
  });

  test("validates the display name without calling the API", async () => {
    fillForm({ displayName: "" });
    await S.saveSetting();
    expect(global.fetch).not.toHaveBeenCalled();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Display name is required.",
      "error",
    );
  });

  test("surfaces a server error message", async () => {
    fillForm({});
    queueFetch([{ ok: false, status: 409, body: { error: "duplicate" } }]);
    await S.saveSetting();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "duplicate",
      "error",
    );
  });

  test("surfaces a network error", async () => {
    fillForm({});
    queueFetch([new Error("network")]);
    await S.saveSetting();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error saving setting.",
      "error",
    );
  });
});

describe("deleteSetting", () => {
  test("deactivates after confirmation and reloads", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    S.deleteSetting(3, "assets", "Paint");
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/settings/3");
    expect(call[1].method).toBe("DELETE");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Setting deactivated.",
      "info",
    );
  });

  test("surfaces a server error on delete", async () => {
    queueFetch([{ ok: false, status: 500, body: { error: "nope" } }]);
    S.deleteSetting(3, "assets", "Paint");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith("nope", "error");
  });

  test("surfaces a network error on delete", async () => {
    queueFetch([new Error("network")]);
    S.deleteSetting(3, "assets", "Paint");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error deleting setting.",
      "error",
    );
  });
});

describe("handleAction delegation", () => {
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
    expect(() => S.handleAction({ target: div })).not.toThrow();
    expect(window.jQuery).not.toHaveBeenCalled();
  });

  test("routes add clicks to openAddForm", () => {
    const b = buttonWith({
      "data-action": "add",
      "data-module": "assets",
      "data-category": "asset_type",
    });
    S.handleAction({ target: b });
    expect(document.getElementById("settingCategory").value).toBe("asset_type");
  });

  test("routes edit clicks to openEditForm", () => {
    const b = buttonWith({
      "data-action": "edit",
      "data-id": "9",
      "data-module": "assets",
      "data-category": "asset_type",
      "data-value": "robot",
      "data-display-name": "Robot",
      "data-sort-order": "3",
      "data-is-active": "true",
    });
    S.handleAction({ target: b });
    expect(document.getElementById("settingId").value).toBe("9");
    expect(document.getElementById("settingIsActive").checked).toBe(true);
  });

  test("routes delete clicks to deleteSetting", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    const b = buttonWith({
      "data-action": "delete",
      "data-id": "3",
      "data-module": "assets",
      "data-label": "Paint",
    });
    S.handleAction({ target: b });
    await flush();
    expect(global.showDeleteConfirm).toHaveBeenCalled();
    expect(global.fetch.mock.calls[0][1].method).toBe("DELETE");
  });
});

describe("initSettingsPage", () => {
  test("loads modules and wires the save button", async () => {
    queueFetch([{ body: [] }]);
    S.initSettingsPage();
    await flush();
    expect(global.fetch).toHaveBeenCalledTimes(2);
    document.getElementById("settingDisplayName").value = "";
    document.getElementById("settingFormSave").click();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Display name is required.",
      "error",
    );
  });

  test("is a no-op when the settings container is absent", () => {
    document.getElementById("settings-tabContent").remove();
    global.fetch = jest.fn();
    expect(() => S.initSettingsPage()).not.toThrow();
    expect(global.fetch).not.toHaveBeenCalled();
  });
});
