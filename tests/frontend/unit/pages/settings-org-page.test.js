/**
 * Tests for pages/settings-org-page.js — the Organization tab of the settings
 * page: entity-backed reference data (Roles, Teams, Satellite Points) with
 * fetch-based CRUD, a shared modal, toasts, and delete confirmation.
 */

const MODULE_PATH = "../../../../src/static/js/pages/settings-org-page";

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

function rolesContainer() {
  return document.querySelector('[data-entity-key="roles"]');
}

function teamsContainer() {
  return document.querySelector('[data-entity-key="teams"]');
}

beforeEach(() => {
  jest.resetModules();
  document.body.innerHTML =
    '<meta name="csrf-token" content="tok123">' +
    '<div id="pane-organization-entities">' +
    '<div class="settings-entity" data-entity-key="roles" ' +
    'data-entity-label="Roles" data-entity-endpoint="/api/v1/roles" ' +
    'data-entity-has-description="true"></div>' +
    '<div class="settings-entity" data-entity-key="teams" ' +
    'data-entity-label="Teams" data-entity-endpoint="/api/v1/teams" ' +
    'data-entity-has-description="false"></div>' +
    "</div>" +
    '<div id="orgEntityModal">' +
    '<h5 id="orgEntityModalTitle"></h5>' +
    '<input id="orgEntityId"><input id="orgEntityEndpoint">' +
    '<div id="orgEntityDescriptionGroup"><input id="orgEntityDescription"></div>' +
    '<input id="orgEntityName">' +
    '<button id="orgEntitySave"></button>' +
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

const ROLES = [
  { id: 1, name: "Admin", description: "Full access" },
  { id: 2, name: "Technician", description: "" },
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

  test("singular trims a trailing s and defaults to Record", () => {
    expect(S.singular("Roles")).toBe("Role");
    expect(S.singular("")).toBe("Record");
  });

  test("entityMeta reads data attributes and the description flag", () => {
    expect(S.entityMeta(rolesContainer())).toEqual({
      key: "roles",
      label: "Roles",
      endpoint: "/api/v1/roles",
      hasDescription: true,
    });
    expect(S.entityMeta(teamsContainer()).hasDescription).toBe(false);
  });

  test("showToast falls back to alert when ToastNotification is absent", () => {
    delete global.ToastNotification;
    S.showToast("info", "hi");
    expect(window.alert).toHaveBeenCalledWith("hi");
  });
});

describe("rendering", () => {
  const meta = { label: "Roles", hasDescription: true };
  const metaNoDesc = { label: "Teams", hasDescription: false };

  test("renderRow includes a description cell when configured", () => {
    const html = S.renderRow(ROLES[0], meta);
    expect((html.match(/<td/g) || []).length).toBe(3);
    expect(html).toContain("Full access");
    expect(html).toContain('data-org-action="edit"');
    expect(html).toContain('data-org-action="delete"');
    expect(html).toContain('data-id="1"');
  });

  test("renderRow omits the description cell when not configured", () => {
    const html = S.renderRow({ id: 3, name: "Red" }, metaNoDesc);
    expect((html.match(/<td/g) || []).length).toBe(2);
  });

  test("renderCard shows a Description column and Add button", () => {
    const html = S.renderCard(ROLES, meta);
    expect(html).toContain("Description");
    expect(html).toContain('data-org-action="add"');
    expect(html).toContain("Admin");
  });

  test("renderCard renders an empty state when there are no items", () => {
    const html = S.renderCard([], metaNoDesc);
    expect(html).toContain("No records yet");
    expect(html).not.toContain("Description");
  });
});

describe("loadEntity", () => {
  test("fetches and renders an entity's records", async () => {
    queueFetch([{ body: ROLES }]);
    const container = rolesContainer();
    await S.loadEntity(container);
    expect(global.fetch).toHaveBeenCalledWith("/api/v1/roles");
    expect(container.innerHTML).toContain("Admin");
  });

  test("renders an error state when the request fails", async () => {
    queueFetch([{ ok: false, status: 500, body: {} }]);
    const container = rolesContainer();
    await S.loadEntity(container);
    expect(container.innerHTML).toContain("Error loading Roles");
  });

  test("loadAllEntities loads every entity container", async () => {
    queueFetch([{ body: [] }]);
    S.loadAllEntities();
    await flush();
    expect(global.fetch).toHaveBeenCalledTimes(2);
  });
});

describe("modal form", () => {
  test("openAddForm resets fields, shows the description group and modal", () => {
    S.openAddForm(rolesContainer());
    expect(document.getElementById("orgEntityId").value).toBe("");
    expect(document.getElementById("orgEntityName").value).toBe("");
    expect(
      document.getElementById("orgEntityDescriptionGroup").style.display,
    ).toBe("");
    expect(
      document.getElementById("orgEntityModalTitle").textContent,
    ).toContain("Add Role");
    expect(window.jQuery).toHaveBeenCalledWith("#orgEntityModal");
  });

  test("openAddForm hides the description group for entities without one", () => {
    S.openAddForm(teamsContainer());
    expect(
      document.getElementById("orgEntityDescriptionGroup").style.display,
    ).toBe("none");
    expect(
      document.getElementById("orgEntityModalTitle").textContent,
    ).toContain("Add Team");
  });

  test("openEditForm prefills fields", () => {
    S.openEditForm(rolesContainer(), {
      id: "5",
      name: "Admin",
      description: "Full access",
    });
    expect(document.getElementById("orgEntityId").value).toBe("5");
    expect(document.getElementById("orgEntityName").value).toBe("Admin");
    expect(document.getElementById("orgEntityDescription").value).toBe(
      "Full access",
    );
    expect(
      document.getElementById("orgEntityModalTitle").textContent,
    ).toContain("Edit Role");
  });

  test("openAddForm does not throw when jQuery is unavailable", () => {
    delete window.jQuery;
    expect(() => S.openAddForm(rolesContainer())).not.toThrow();
  });
});

describe("saveEntity", () => {
  test("POSTs a new record with a description and reloads", async () => {
    S.openAddForm(rolesContainer());
    document.getElementById("orgEntityName").value = "Planner";
    document.getElementById("orgEntityDescription").value = "Plans";
    queueFetch([{ body: {} }, { body: [] }]);
    await S.saveEntity();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/roles");
    expect(call[1].method).toBe("POST");
    expect(JSON.parse(call[1].body)).toEqual({
      name: "Planner",
      description: "Plans",
    });
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Record created.",
      "success",
    );
  });

  test("omits the description for entities without one", async () => {
    S.openAddForm(teamsContainer());
    document.getElementById("orgEntityName").value = "Red";
    queueFetch([{ body: {} }, { body: [] }]);
    await S.saveEntity();
    await flush();
    const body = JSON.parse(global.fetch.mock.calls[0][1].body);
    expect(body).toEqual({ name: "Red" });
  });

  test("PUTs an existing record on edit", async () => {
    S.openEditForm(rolesContainer(), { id: "7", name: "Admin" });
    document.getElementById("orgEntityName").value = "Administrator";
    queueFetch([{ body: {} }, { body: [] }]);
    await S.saveEntity();
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/roles/7");
    expect(call[1].method).toBe("PUT");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Record updated.",
      "success",
    );
  });

  test("validates the name without calling the API", async () => {
    S.openAddForm(rolesContainer());
    document.getElementById("orgEntityName").value = "  ";
    await S.saveEntity();
    expect(global.fetch).not.toHaveBeenCalled();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Name is required.",
      "error",
    );
  });

  test("surfaces a server error message", async () => {
    S.openAddForm(rolesContainer());
    document.getElementById("orgEntityName").value = "Admin";
    queueFetch([{ ok: false, status: 409, body: { error: "exists" } }]);
    await S.saveEntity();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "exists",
      "error",
    );
  });

  test("surfaces a network error", async () => {
    S.openAddForm(rolesContainer());
    document.getElementById("orgEntityName").value = "Admin";
    queueFetch([new Error("network")]);
    await S.saveEntity();
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error saving record.",
      "error",
    );
  });
});

describe("deleteEntity", () => {
  test("deletes after confirmation and reloads", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    S.deleteEntity(rolesContainer(), "2", "Technician");
    await flush();
    const call = global.fetch.mock.calls[0];
    expect(call[0]).toBe("/api/v1/roles/2");
    expect(call[1].method).toBe("DELETE");
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Record deleted.",
      "info",
    );
  });

  test("surfaces an in-use server error", async () => {
    queueFetch([{ ok: false, status: 409, body: { error: "in use" } }]);
    S.deleteEntity(rolesContainer(), "2", "Technician");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "in use",
      "error",
    );
  });

  test("surfaces a network error on delete", async () => {
    queueFetch([new Error("network")]);
    S.deleteEntity(rolesContainer(), "2", "Technician");
    await flush();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Network error deleting record.",
      "error",
    );
  });
});

describe("handleAction delegation", () => {
  function buttonIn(container, attrs) {
    const b = document.createElement("button");
    Object.keys(attrs).forEach(function (k) {
      b.setAttribute(k, attrs[k]);
    });
    container.appendChild(b);
    return b;
  }

  test("ignores clicks that are not on an action element", () => {
    const div = document.createElement("div");
    document.body.appendChild(div);
    expect(() => S.handleAction({ target: div })).not.toThrow();
    expect(window.jQuery).not.toHaveBeenCalled();
  });

  test("ignores action buttons outside an entity container", () => {
    const b = document.createElement("button");
    b.setAttribute("data-org-action", "add");
    document.body.appendChild(b);
    expect(() => S.handleAction({ target: b })).not.toThrow();
  });

  test("routes add clicks to openAddForm", () => {
    const b = buttonIn(rolesContainer(), { "data-org-action": "add" });
    S.handleAction({ target: b });
    expect(
      document.getElementById("orgEntityModalTitle").textContent,
    ).toContain("Add Role");
  });

  test("routes edit clicks to openEditForm", () => {
    const b = buttonIn(rolesContainer(), {
      "data-org-action": "edit",
      "data-id": "9",
      "data-name": "Admin",
      "data-description": "Full access",
    });
    S.handleAction({ target: b });
    expect(document.getElementById("orgEntityId").value).toBe("9");
    expect(document.getElementById("orgEntityName").value).toBe("Admin");
  });

  test("routes delete clicks to deleteEntity", async () => {
    queueFetch([{ body: {} }, { body: [] }]);
    const b = buttonIn(rolesContainer(), {
      "data-org-action": "delete",
      "data-id": "2",
      "data-name": "Technician",
    });
    S.handleAction({ target: b });
    await flush();
    expect(global.showDeleteConfirm).toHaveBeenCalled();
    expect(global.fetch.mock.calls[0][1].method).toBe("DELETE");
  });
});

describe("initOrgSettings", () => {
  test("loads entities and wires the save button", async () => {
    queueFetch([{ body: [] }]);
    S.initOrgSettings();
    await flush();
    expect(global.fetch).toHaveBeenCalledTimes(2);
    S.openAddForm(rolesContainer());
    document.getElementById("orgEntityName").value = "";
    document.getElementById("orgEntitySave").click();
    expect(global.ToastNotification.show).toHaveBeenCalledWith(
      "Name is required.",
      "error",
    );
  });

  test("is a no-op when no entity containers are present", () => {
    document.getElementById("pane-organization-entities").remove();
    global.fetch = jest.fn();
    expect(() => S.initOrgSettings()).not.toThrow();
    expect(global.fetch).not.toHaveBeenCalled();
  });
});
