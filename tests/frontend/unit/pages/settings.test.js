/**
 * Tests for pages/settings.js — helpers, CRUD/XHR flows, and modal binding.
 */

const MODULE_PATH = "../../../../src/static/js/pages/settings";

let S;
let xhrInstances;

function installXhrMock() {
  xhrInstances = [];
  global.XMLHttpRequest = jest.fn(function () {
    const xhr = {
      open: jest.fn(),
      setRequestHeader: jest.fn(),
      send: jest.fn(),
      onload: null,
      onerror: null,
      status: 200,
      responseText: "[]",
    };
    xhrInstances.push(xhr);
    return xhr;
  });
}

function lastXhr() {
  return xhrInstances[xhrInstances.length - 1];
}

function fireLoad(status, responseText) {
  const xhr = lastXhr();
  xhr.status = status;
  if (responseText !== undefined) {
    xhr.responseText = responseText;
  }
  xhr.onload();
}

function fireError() {
  lastXhr().onerror();
}

beforeEach(() => {
  jest.resetModules();
  document.body.innerHTML =
    '<meta name="csrf-token" content="tok123">' +
    '<div id="settingsModal" data-settings-module="assets">' +
    '<div id="settings-categories-container"></div></div>';
  installXhrMock();
  jest.spyOn(window, "prompt").mockReturnValue("x");
  jest.spyOn(window, "confirm").mockReturnValue(true);
  jest.spyOn(window, "alert").mockImplementation(() => {});
  delete window.jQuery;
  S = require(MODULE_PATH);
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe("Settings Page - Helper Functions", () => {
  describe("categoryLabel", () => {
    test("replaces underscores with spaces and title-cases words", () => {
      expect(S.categoryLabel("asset_type")).toBe("Asset Type");
    });

    test("expands mo abbreviation", () => {
      expect(S.categoryLabel("mo_status")).toBe("MO Status");
    });
  });

  describe("escapeAttr", () => {
    test("escapes characters unsafe in HTML attributes", () => {
      expect(S.escapeAttr('Say "hello" & bye')).toBe(
        "Say &quot;hello&quot; &amp; bye",
      );
    });

    test("escapes single quotes", () => {
      expect(S.escapeAttr("it's")).toBe("it&#39;s");
    });
  });

  describe("escapeHtml", () => {
    test("escapes HTML special characters", () => {
      expect(S.escapeHtml("<script>alert('x')</script>")).toBe(
        "&lt;script&gt;alert('x')&lt;/script&gt;",
      );
    });

    test("returns plain text unchanged", () => {
      expect(S.escapeHtml("Robot")).toBe("Robot");
    });
  });

  describe("groupSettingsByCategory", () => {
    test("groups settings by category key", () => {
      const settings = [
        { id: 1, category: "asset_type", value: "robot" },
        { id: 2, category: "cost_center", value: "paint" },
        { id: 3, category: "asset_type", value: "line" },
      ];
      const grouped = S.groupSettingsByCategory(settings);
      expect(Object.keys(grouped)).toEqual(["asset_type", "cost_center"]);
      expect(grouped.asset_type).toHaveLength(2);
      expect(grouped.cost_center).toHaveLength(1);
    });
  });

  describe("renderCategoryHtml", () => {
    test("renders table rows with data-action buttons", () => {
      const html = S.renderCategoryHtml("priority", [
        {
          id: 5,
          value: "High",
          display_name: "High",
          sort_order: 0,
          is_active: true,
        },
      ]);
      expect(html).toContain("Priority");
      expect(html).toContain('data-action="add"');
      expect(html).toContain('data-action="edit"');
      expect(html).toContain('data-action="delete"');
      expect(html).toContain("High");
    });

    test("renders inactive badge for inactive settings", () => {
      const html = S.renderCategoryHtml("priority", [
        {
          id: 6,
          value: "Low",
          display_name: "Low",
          sort_order: 1,
          is_active: false,
        },
      ]);
      expect(html).toContain("Inactive");
      expect(html).toContain("badge-secondary");
    });

    test("escapes HTML in the category heading", () => {
      const html = S.renderCategoryHtml("<img src=x onerror=alert(1)>", [
        {
          id: 9,
          value: "v",
          display_name: "v",
          sort_order: 0,
          is_active: true,
        },
      ]);
      expect(html).toContain("<h6 class='mb-0'>&lt;");
      expect(html).not.toContain("<h6 class='mb-0'><img");
    });

    test("escapes quotes in edit button data-display-name attribute", () => {
      const html = S.renderCategoryHtml("priority", [
        {
          id: 5,
          value: "High",
          display_name: 'High "Priority"',
          sort_order: 0,
          is_active: true,
        },
      ]);
      expect(html).toContain('data-display-name="High &quot;Priority&quot;"');
    });
  });

  describe("renderSettingsHtml", () => {
    test("returns empty-state message when no settings", () => {
      expect(S.renderSettingsHtml([])).toContain("No settings configured");
    });

    test("renders sorted categories", () => {
      const html = S.renderSettingsHtml([
        {
          id: 1,
          category: "priority",
          value: "Low",
          display_name: "Low",
          sort_order: 0,
          is_active: true,
        },
        {
          id: 2,
          category: "asset_type",
          value: "robot",
          display_name: "Robot",
          sort_order: 0,
          is_active: true,
        },
      ]);
      expect(html.indexOf("Asset Type")).toBeLessThan(html.indexOf("Priority"));
    });
  });
});

describe("Settings Page - loadSettings", () => {
  test("requests settings for the current module and renders them", () => {
    S.initSettingsModal("assets");
    S.loadSettings();
    const xhr = lastXhr();
    expect(xhr.open).toHaveBeenCalledWith(
      "GET",
      "/api/v1/settings?module=assets",
    );
    fireLoad(
      200,
      JSON.stringify([
        {
          id: 1,
          category: "asset_type",
          value: "robot",
          display_name: "Robot",
          sort_order: 0,
          is_active: true,
        },
      ]),
    );
    expect(
      document.getElementById("settings-categories-container").innerHTML,
    ).toContain("Asset Type");
  });

  test("does not render when the response is not 200", () => {
    S.loadSettings();
    fireLoad(500, "[]");
    expect(
      document.getElementById("settings-categories-container").innerHTML,
    ).toBe("");
  });

  test("handles a missing container gracefully", () => {
    document.getElementById("settings-categories-container").remove();
    S.loadSettings();
    expect(() => fireLoad(200, "[]")).not.toThrow();
  });

  test("alerts on a network error", () => {
    S.loadSettings();
    fireError();
    expect(window.alert).toHaveBeenCalledWith("Network error loading settings");
  });
});

describe("Settings Page - showAddSettingForm", () => {
  test("posts a new setting and reloads on success", () => {
    window.prompt
      .mockReturnValueOnce("robot")
      .mockReturnValueOnce("Robot")
      .mockReturnValueOnce("3");
    S.initSettingsModal("assets");
    S.showAddSettingForm("asset_type");
    const xhr = lastXhr();
    expect(xhr.open).toHaveBeenCalledWith("POST", "/api/v1/settings");
    expect(xhr.setRequestHeader).toHaveBeenCalledWith("X-CSRFToken", "tok123");
    const body = JSON.parse(xhr.send.mock.calls[0][0]);
    expect(body).toMatchObject({
      category: "asset_type",
      value: "robot",
      display_name: "Robot",
      module: "assets",
      sort_order: 3,
    });
    expect(() => fireLoad(201, "{}")).not.toThrow();
  });

  test("aborts when the value prompt is empty", () => {
    window.prompt.mockReturnValueOnce("");
    S.showAddSettingForm("asset_type");
    expect(xhrInstances).toHaveLength(0);
  });

  test("aborts when the display-name prompt is empty", () => {
    window.prompt.mockReturnValueOnce("robot").mockReturnValueOnce("");
    S.showAddSettingForm("asset_type");
    expect(xhrInstances).toHaveLength(0);
  });

  test("alerts with the server error message on failure", () => {
    window.prompt
      .mockReturnValueOnce("v")
      .mockReturnValueOnce("D")
      .mockReturnValueOnce("0");
    S.showAddSettingForm("c");
    fireLoad(409, JSON.stringify({ error: "duplicate" }));
    expect(window.alert).toHaveBeenCalledWith(
      expect.stringContaining("duplicate"),
    );
  });

  test("alerts on a network error", () => {
    window.prompt
      .mockReturnValueOnce("v")
      .mockReturnValueOnce("D")
      .mockReturnValueOnce("0");
    S.showAddSettingForm("asset_type");
    fireError();
    expect(window.alert).toHaveBeenCalledWith("Network error creating setting");
  });
});

describe("Settings Page - editSetting", () => {
  test("puts the updated setting and reloads on success", () => {
    window.prompt.mockReturnValueOnce("New name").mockReturnValueOnce("5");
    window.confirm.mockReturnValueOnce(true);
    S.editSetting(7, "Old", 1);
    const xhr = lastXhr();
    expect(xhr.open).toHaveBeenCalledWith("PUT", "/api/v1/settings/7");
    const body = JSON.parse(xhr.send.mock.calls[0][0]);
    expect(body).toMatchObject({
      display_name: "New name",
      sort_order: 5,
      is_active: true,
    });
    expect(() => fireLoad(200, "{}")).not.toThrow();
  });

  test("aborts when the display-name prompt is cancelled", () => {
    window.prompt.mockReturnValueOnce(null);
    S.editSetting(7, "Old", 1);
    expect(xhrInstances).toHaveLength(0);
  });

  test("aborts when the sort-order prompt is cancelled", () => {
    window.prompt.mockReturnValueOnce("New").mockReturnValueOnce(null);
    S.editSetting(7, "Old", 1);
    expect(xhrInstances).toHaveLength(0);
  });

  test("alerts on update failure", () => {
    window.prompt.mockReturnValueOnce("New").mockReturnValueOnce("5");
    window.confirm.mockReturnValueOnce(false);
    S.editSetting(7, "Old", 1);
    fireLoad(500, "{}");
    expect(window.alert).toHaveBeenCalledWith("Error updating setting");
  });

  test("alerts on a network error", () => {
    window.prompt.mockReturnValueOnce("New").mockReturnValueOnce("5");
    window.confirm.mockReturnValueOnce(true);
    S.editSetting(7, "Old", 1);
    fireError();
    expect(window.alert).toHaveBeenCalledWith("Network error updating setting");
  });
});

describe("Settings Page - deleteSetting", () => {
  test("deletes the setting and reloads on success", () => {
    window.confirm.mockReturnValueOnce(true);
    S.deleteSetting(9);
    const xhr = lastXhr();
    expect(xhr.open).toHaveBeenCalledWith("DELETE", "/api/v1/settings/9");
    expect(() => fireLoad(200, "{}")).not.toThrow();
  });

  test("does nothing when not confirmed", () => {
    window.confirm.mockReturnValueOnce(false);
    S.deleteSetting(9);
    expect(xhrInstances).toHaveLength(0);
  });

  test("alerts on delete failure", () => {
    window.confirm.mockReturnValueOnce(true);
    S.deleteSetting(9);
    fireLoad(404, "{}");
    expect(window.alert).toHaveBeenCalledWith("Error deleting setting");
  });

  test("alerts on a network error", () => {
    window.confirm.mockReturnValueOnce(true);
    S.deleteSetting(9);
    fireError();
    expect(window.alert).toHaveBeenCalledWith("Network error deleting setting");
  });

  test("sends an empty CSRF token when the meta tag is missing", () => {
    document.querySelector('meta[name="csrf-token"]').remove();
    window.confirm.mockReturnValueOnce(true);
    S.deleteSetting(1);
    expect(lastXhr().setRequestHeader).toHaveBeenCalledWith("X-CSRFToken", "");
  });
});

describe("Settings Page - action delegation", () => {
  function renderContainer() {
    document.getElementById("settings-categories-container").innerHTML =
      S.renderCategoryHtml("priority", [
        {
          id: 5,
          value: "High",
          display_name: "High",
          sort_order: 0,
          is_active: true,
        },
      ]);
  }

  test("delegates add clicks to showAddSettingForm", () => {
    S.initSettingsModal("assets");
    renderContainer();
    document.querySelector('[data-action="add"]').click();
    expect(window.prompt).toHaveBeenCalled();
  });

  test("delegates edit clicks to editSetting", () => {
    S.initSettingsModal("assets");
    renderContainer();
    document.querySelector('[data-action="edit"]').click();
    expect(window.prompt).toHaveBeenCalled();
    expect(lastXhr().open).toHaveBeenCalledWith("PUT", "/api/v1/settings/5");
  });

  test("delegates delete clicks to deleteSetting", () => {
    S.initSettingsModal("assets");
    renderContainer();
    document.querySelector('[data-action="delete"]').click();
    expect(window.confirm).toHaveBeenCalled();
    expect(lastXhr().open).toHaveBeenCalledWith("DELETE", "/api/v1/settings/5");
  });

  test("ignores clicks that are not on an action element", () => {
    S.initSettingsModal("assets");
    renderContainer();
    document.getElementById("settings-categories-container").click();
    expect(window.prompt).not.toHaveBeenCalled();
    expect(window.confirm).not.toHaveBeenCalled();
  });

  test("binding is a no-op when the container is missing", () => {
    document.getElementById("settings-categories-container").remove();
    expect(() => S.initSettingsModal("assets")).not.toThrow();
  });
});

describe("Settings Page - initSettingsModal", () => {
  test("binds via jQuery when jQuery is available", () => {
    const on = jest.fn();
    window.jQuery = jest.fn(() => ({ on: on }));
    S.initSettingsModal("assets");
    expect(window.jQuery).toHaveBeenCalled();
    expect(on).toHaveBeenCalledWith("show.bs.modal", expect.any(Function));
  });

  test("binds natively and loads settings on show when jQuery is absent", () => {
    S.initSettingsModal("assets");
    document
      .getElementById("settingsModal")
      .dispatchEvent(new Event("show.bs.modal"));
    expect(xhrInstances.length).toBeGreaterThan(0);
  });

  test("returns early when the modal is missing", () => {
    document.getElementById("settingsModal").remove();
    expect(() => S.initSettingsModal("assets")).not.toThrow();
  });
});

describe("Settings Page - auto-init", () => {
  test("initialises the modal from data-settings-module on DOMContentLoaded", () => {
    document.dispatchEvent(new Event("DOMContentLoaded"));
    document
      .getElementById("settingsModal")
      .dispatchEvent(new Event("show.bs.modal"));
    expect(xhrInstances.length).toBeGreaterThan(0);
  });

  test("does nothing when the data-settings-module attribute is absent", () => {
    document
      .getElementById("settingsModal")
      .removeAttribute("data-settings-module");
    expect(() =>
      document.dispatchEvent(new Event("DOMContentLoaded")),
    ).not.toThrow();
  });
});
