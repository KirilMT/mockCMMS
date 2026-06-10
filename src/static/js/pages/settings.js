/**
 * Settings management — CRUD for module dropdown/reference data.
 * Loaded alongside the settings_modal.html component on list pages.
 */

/* exported initSettingsModal */

var _settingsModule = "";
var _actionsBound = false;
var _modalBound = false;

function _csrfToken() {
  var meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function categoryLabel(category) {
  return category
    .replace(/_/g, " ")
    .replace(/\bmo\b/gi, "MO")
    .replace(/\b\w/g, function (c) {
      return c.toUpperCase();
    });
}

function escapeHtml(text) {
  var div = document.createElement("div");
  div.appendChild(document.createTextNode(text));
  return div.innerHTML;
}

function escapeAttr(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function groupSettingsByCategory(settings) {
  var grouped = {};
  for (var i = 0; i < settings.length; i++) {
    var cat = settings[i].category;
    if (!grouped[cat]) grouped[cat] = [];
    grouped[cat].push(settings[i]);
  }
  return grouped;
}

function renderCategoryHtml(category, settings) {
  var html =
    '<div class="card mb-3"><div class="card-header d-flex justify-content-between align-items-center">';
  html += "<h6 class='mb-0'>" + escapeHtml(categoryLabel(category)) + "</h6>";
  html +=
    '<button type="button" class="btn btn-sm btn-outline-primary" data-action="add" data-category="' +
    escapeAttr(category) +
    '">';
  html += '<i class="fas fa-plus"></i> Add</button></div>';
  html += '<div class="card-body p-0"><table class="table table-sm mb-0">';
  html +=
    "<thead><tr><th>Value</th><th>Display Name</th><th>Order</th><th>Active</th><th>Actions</th></tr></thead><tbody>";

  for (var i = 0; i < settings.length; i++) {
    var s = settings[i];
    html += "<tr data-setting-id='" + s.id + "'>";
    html += "<td>" + escapeHtml(s.value) + "</td>";
    html += "<td>" + escapeHtml(s.display_name) + "</td>";
    html += "<td>" + s.sort_order + "</td>";
    html +=
      '<td><span class="badge badge-' +
      (s.is_active ? "success" : "secondary") +
      '">' +
      (s.is_active ? "Active" : "Inactive") +
      "</span></td>";
    html += "<td>";
    html +=
      '<button type="button" class="btn btn-xs btn-outline-info mr-1" data-action="edit" data-id="' +
      s.id +
      '" data-display-name="' +
      escapeAttr(s.display_name) +
      '" data-sort-order="' +
      s.sort_order +
      '" data-is-active="' +
      s.is_active +
      '"><i class="fas fa-edit"></i></button>';
    html +=
      '<button type="button" class="btn btn-xs btn-outline-danger" data-action="delete" data-id="' +
      s.id +
      '"><i class="fas fa-trash"></i></button>';
    html += "</td></tr>";
  }

  html += "</tbody></table></div></div>";
  return html;
}

function renderSettingsHtml(settings) {
  var grouped = groupSettingsByCategory(settings);
  var html = "";
  var cats = Object.keys(grouped).sort();
  for (var j = 0; j < cats.length; j++) {
    html += renderCategoryHtml(cats[j], grouped[cats[j]]);
  }
  if (!html) {
    html = '<p class="text-muted text-center">No settings configured.</p>';
  }
  return html;
}

function _bindSettingsActions() {
  if (_actionsBound) return;
  var container = document.getElementById("settings-categories-container");
  if (!container) return;

  container.addEventListener("click", function (event) {
    var button = event.target.closest("[data-action]");
    if (!button || !container.contains(button)) return;

    var action = button.getAttribute("data-action");
    if (action === "add") {
      showAddSettingForm(button.getAttribute("data-category"));
    } else if (action === "edit") {
      editSetting(
        parseInt(button.getAttribute("data-id"), 10),
        button.getAttribute("data-display-name"),
        parseInt(button.getAttribute("data-sort-order"), 10),
      );
    } else if (action === "delete") {
      deleteSetting(parseInt(button.getAttribute("data-id"), 10));
    }
  });
  _actionsBound = true;
}

function loadSettings() {
  var url = "/api/v1/settings?module=" + encodeURIComponent(_settingsModule);
  var xhr = new XMLHttpRequest();
  xhr.open("GET", url);
  xhr.onload = function () {
    if (xhr.status === 200) {
      var settings = JSON.parse(xhr.responseText);
      var container = document.getElementById("settings-categories-container");
      if (!container) return;
      container.innerHTML = renderSettingsHtml(settings);
    }
  };
  xhr.onerror = function () {
    alert("Network error loading settings");
  };
  xhr.send();
}

function showAddSettingForm(category) {
  var value = prompt("Enter value (internal key):");
  if (!value) return;
  var displayName = prompt("Enter display name:");
  if (!displayName) return;
  var sortOrder = prompt("Sort order (number):", "0");

  var xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/v1/settings");
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.setRequestHeader("X-CSRFToken", _csrfToken());
  xhr.onload = function () {
    if (xhr.status === 201) {
      loadSettings();
    } else {
      var err = JSON.parse(xhr.responseText);
      alert("Error: " + (err.error || "Failed to create setting"));
    }
  };
  xhr.onerror = function () {
    alert("Network error creating setting");
  };
  xhr.send(
    JSON.stringify({
      category: category,
      value: value,
      display_name: displayName,
      module: _settingsModule,
      sort_order: parseInt(sortOrder, 10) || 0,
    }),
  );
}

function editSetting(id, displayName, sortOrder) {
  var newDisplayName = prompt("Display name:", displayName);
  if (newDisplayName === null) return;
  var newSortOrder = prompt("Sort order:", String(sortOrder));
  if (newSortOrder === null) return;
  var newActive = confirm("Active? (OK = Active, Cancel = Inactive)");

  var xhr = new XMLHttpRequest();
  xhr.open("PUT", "/api/v1/settings/" + id);
  xhr.setRequestHeader("Content-Type", "application/json");
  xhr.setRequestHeader("X-CSRFToken", _csrfToken());
  xhr.onload = function () {
    if (xhr.status === 200) {
      loadSettings();
    } else {
      alert("Error updating setting");
    }
  };
  xhr.onerror = function () {
    alert("Network error updating setting");
  };
  xhr.send(
    JSON.stringify({
      display_name: newDisplayName,
      sort_order: parseInt(newSortOrder, 10) || 0,
      is_active: newActive,
    }),
  );
}

function deleteSetting(id) {
  if (!confirm("Delete this setting value?")) return;

  var xhr = new XMLHttpRequest();
  xhr.open("DELETE", "/api/v1/settings/" + id);
  xhr.setRequestHeader("X-CSRFToken", _csrfToken());
  xhr.onload = function () {
    if (xhr.status === 200) {
      loadSettings();
    } else {
      alert("Error deleting setting");
    }
  };
  xhr.onerror = function () {
    alert("Network error deleting setting");
  };
  xhr.send();
}

function initSettingsModal(moduleName) {
  _settingsModule = moduleName;
  var modal = document.getElementById("settingsModal");
  if (!modal) return;

  _bindSettingsActions();
  if (!_modalBound) {
    // Bootstrap 4 dispatches modal lifecycle events as jQuery custom events,
    // which native addEventListener cannot observe. Bind via jQuery when it is
    // present, and fall back to a native listener otherwise.
    if (typeof window.jQuery !== "undefined") {
      window.jQuery(modal).on("show.bs.modal", loadSettings);
    } else {
      modal.addEventListener("show.bs.modal", loadSettings);
    }
    _modalBound = true;
  }
}

function _autoInitSettingsModal() {
  var modal = document.getElementById("settingsModal");
  if (!modal) return;
  var moduleName = modal.getAttribute("data-settings-module");
  if (moduleName) {
    initSettingsModal(moduleName);
  }
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", _autoInitSettingsModal);
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    initSettingsModal: initSettingsModal,
    loadSettings: loadSettings,
    showAddSettingForm: showAddSettingForm,
    editSetting: editSetting,
    deleteSetting: deleteSetting,
    categoryLabel: categoryLabel,
    escapeHtml: escapeHtml,
    escapeAttr: escapeAttr,
    groupSettingsByCategory: groupSettingsByCategory,
    renderCategoryHtml: renderCategoryHtml,
    renderSettingsHtml: renderSettingsHtml,
  };
}
