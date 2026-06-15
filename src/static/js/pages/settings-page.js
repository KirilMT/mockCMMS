/**
 * Dedicated settings page — manage reference data (dropdown values) per module.
 *
 * Renders one card + table per category inside each module tab, and performs
 * CRUD through the /api/v1/settings API using a shared Add/Edit modal form,
 * toast notifications, and the global delete-confirm dialog.
 */

var API_BASE = "/api/v1/settings";

function csrfToken() {
  var meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function showToast(type, message) {
  if (typeof ToastNotification !== "undefined") {
    ToastNotification.show(message, type);
  } else {
    alert(message);
  }
}

function escapeHtml(text) {
  var div = document.createElement("div");
  div.appendChild(document.createTextNode(text == null ? "" : text));
  return div.innerHTML;
}

function escapeAttr(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function categoryLabel(category, labelMap) {
  if (labelMap && labelMap[category]) {
    return labelMap[category];
  }
  return String(category)
    .replace(/_/g, " ")
    .replace(/\bmo\b/gi, "MO")
    .replace(/\b\w/g, function (c) {
      return c.toUpperCase();
    });
}

function groupByCategory(settings) {
  var grouped = {};
  for (var i = 0; i < settings.length; i++) {
    var cat = settings[i].category;
    if (!grouped[cat]) grouped[cat] = [];
    grouped[cat].push(settings[i]);
  }
  return grouped;
}

function renderRow(s, module) {
  var protectedFlag = !!s.is_protected;
  var html = "<tr>";
  html += "<td>" + escapeHtml(s.display_name);
  if (protectedFlag) {
    html +=
      ' <span class="badge badge-light border ml-1" ' +
      'title="System option: label and order are editable, but it cannot be ' +
      'deleted or disabled."><i class="fas fa-lock"></i> System</span>';
  }
  html += "</td>";
  html += "<td>" + (parseInt(s.sort_order, 10) || 0) + "</td>";
  html +=
    '<td><span class="badge badge-' +
    (s.is_active ? "success" : "secondary") +
    '">' +
    (s.is_active ? "Active" : "Inactive") +
    "</span></td>";
  html += '<td class="text-right">';
  html +=
    '<button type="button" class="btn btn-sm btn-outline-primary mr-1" ' +
    'data-action="edit" data-id="' +
    escapeAttr(s.id) +
    '" data-module="' +
    escapeAttr(module) +
    '" data-category="' +
    escapeAttr(s.category) +
    '" data-value="' +
    escapeAttr(s.value) +
    '" data-display-name="' +
    escapeAttr(s.display_name) +
    '" data-sort-order="' +
    (parseInt(s.sort_order, 10) || 0) +
    '" data-is-active="' +
    (s.is_active ? "true" : "false") +
    '" data-is-protected="' +
    (protectedFlag ? "true" : "false") +
    '"><i class="fas fa-edit"></i></button>';
  if (!protectedFlag) {
    html +=
      '<button type="button" class="btn btn-sm btn-outline-danger" ' +
      'data-action="delete" data-id="' +
      escapeAttr(s.id) +
      '" data-module="' +
      escapeAttr(module) +
      '" data-label="' +
      escapeAttr(s.display_name) +
      '"><i class="fas fa-trash"></i></button>';
  }
  html += "</td></tr>";
  return html;
}

function renderCategoryCard(category, settings, module, labelMap) {
  var label = categoryLabel(category, labelMap);
  var html = '<div class="card mb-3">';
  html +=
    '<div class="card-header bg-white d-flex justify-content-between align-items-center">';
  html += '<h5 class="mb-0">' + escapeHtml(label) + "</h5>";
  html +=
    '<button type="button" class="btn btn-sm btn-primary" data-action="add" ' +
    'data-module="' +
    escapeAttr(module) +
    '" data-category="' +
    escapeAttr(category) +
    '" data-category-label="' +
    escapeAttr(label) +
    '"><i class="fas fa-plus"></i> Add Value</button>';
  html += "</div>";
  html +=
    '<div class="card-body p-0"><table class="table table-sm table-hover mb-0">';
  html +=
    "<thead><tr><th>Display Name</th><th>Order</th>" +
    '<th>Active</th><th class="text-right">Actions</th></tr></thead><tbody>';
  if (!settings.length) {
    html +=
      '<tr><td colspan="4" class="text-muted text-center py-3">' +
      "No options yet — click <strong>Add Value</strong> to create one." +
      "</td></tr>";
  }
  for (var i = 0; i < settings.length; i++) {
    html += renderRow(settings[i], module);
  }
  html += "</tbody></table></div></div>";
  return html;
}

function orderedCategories(grouped, order) {
  var seen = {};
  var result = [];
  for (var i = 0; i < order.length; i++) {
    if (grouped[order[i]] && !seen[order[i]]) {
      result.push(order[i]);
      seen[order[i]] = true;
    }
  }
  var rest = Object.keys(grouped)
    .filter(function (c) {
      return !seen[c];
    })
    .sort();
  return result.concat(rest);
}

function renderModuleHtml(settings, module, order, labelMap) {
  var grouped = groupByCategory(settings);
  // Only render the module's authoritative categories (fixed + current custom
  // select fields). Values whose category is not in this list are orphans left
  // behind by a deleted field and must not surface as a ghost card.
  var cats = [];
  var seen = {};
  (order || []).forEach(function (c) {
    if (c && !seen[c]) {
      cats.push(c);
      seen[c] = true;
    }
  });
  if (!cats.length) {
    return (
      '<div class="alert alert-info mb-0">' +
      "No settings configured for this module yet." +
      "</div>"
    );
  }
  var html = "";
  for (var i = 0; i < cats.length; i++) {
    html += renderCategoryCard(
      cats[i],
      grouped[cats[i]] || [],
      module,
      labelMap,
    );
  }
  return html;
}

function parseCategoryLabels(container) {
  try {
    return JSON.parse(container.getAttribute("data-category-labels") || "{}");
  } catch (e) {
    return {};
  }
}

function loadModule(container) {
  var module = container.getAttribute("data-settings-module");
  var order = (container.getAttribute("data-categories") || "")
    .split(",")
    .filter(Boolean);
  var labelMap = parseCategoryLabels(container);
  return fetch(API_BASE + "?module=" + encodeURIComponent(module))
    .then(function (response) {
      if (!response.ok) throw new Error("Failed to load settings");
      return response.json();
    })
    .then(function (settings) {
      container.innerHTML = renderModuleHtml(settings, module, order, labelMap);
    })
    .catch(function () {
      container.innerHTML =
        '<div class="alert alert-danger mb-0">Error loading settings.</div>';
    });
}

function loadAllModules() {
  var containers = document.querySelectorAll("[data-settings-module]");
  for (var i = 0; i < containers.length; i++) {
    loadModule(containers[i]);
  }
}

function toggleModal(action) {
  if (typeof window.jQuery !== "undefined") {
    window.jQuery("#settingFormModal").modal(action);
  }
}

function _setValue(id, value) {
  var el = document.getElementById(id);
  if (el) el.value = value;
}

function openAddForm(module, category, label) {
  _setValue("settingId", "");
  _setValue("settingModule", module);
  _setValue("settingCategory", category);
  _setValue("settingDisplayName", "");
  _setValue("settingSortOrder", "0");
  var active = document.getElementById("settingIsActive");
  if (active) {
    active.checked = true;
    active.disabled = false;
  }
  var title = document.getElementById("settingFormModalTitle");
  if (title) {
    title.textContent = "Add " + (label || categoryLabel(category)) + " Value";
  }
  toggleModal("show");
}

function openEditForm(data) {
  _setValue("settingId", data.id);
  _setValue("settingModule", data.module);
  _setValue("settingCategory", data.category);
  _setValue("settingDisplayName", data.displayName);
  _setValue("settingSortOrder", String(data.sortOrder));
  var active = document.getElementById("settingIsActive");
  if (active) {
    active.checked = data.isActive;
    // Protected (system) options must stay active; the backend rejects
    // deactivation, so disable the toggle to reflect that in the UI.
    active.disabled = !!data.isProtected;
  }
  var title = document.getElementById("settingFormModalTitle");
  if (title)
    title.textContent = "Edit " + categoryLabel(data.category) + " Value";
  toggleModal("show");
}

function _reloadModule(module) {
  var container = document.querySelector(
    '[data-settings-module="' + module + '"]',
  );
  if (container) loadModule(container);
}

function saveSetting() {
  var id = document.getElementById("settingId").value;
  var module = document.getElementById("settingModule").value;
  var category = document.getElementById("settingCategory").value;
  var displayName = document.getElementById("settingDisplayName").value.trim();
  var sortOrder =
    parseInt(document.getElementById("settingSortOrder").value, 10) || 0;
  var isActive = document.getElementById("settingIsActive").checked;

  if (!displayName) {
    showToast("error", "Display name is required.");
    return Promise.resolve();
  }

  var url = id ? API_BASE + "/" + id : API_BASE;
  var method = id ? "PUT" : "POST";
  var payload = id
    ? { display_name: displayName, sort_order: sortOrder, is_active: isActive }
    : {
        category: category,
        display_name: displayName,
        module: module,
        sort_order: sortOrder,
        is_active: isActive,
      };

  return fetch(url, {
    method: method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken(),
    },
    body: JSON.stringify(payload),
  })
    .then(function (response) {
      if (response.ok) {
        toggleModal("hide");
        _reloadModule(module);
        showToast("success", id ? "Setting updated." : "Setting created.");
        return;
      }
      return response.json().then(function (err) {
        showToast("error", err.error || "Failed to save setting.");
      });
    })
    .catch(function () {
      showToast("error", "Network error saving setting.");
    });
}

function deleteSetting(id, module, label) {
  var message =
    'Deactivate the value "' +
    label +
    '"? It will be hidden from new selections; existing records keep it, and ' +
    "you can re-enable it later from Edit.";
  showDeleteConfirm(null, message, function () {
    fetch(API_BASE + "/" + id, {
      method: "DELETE",
      headers: { "X-CSRFToken": csrfToken() },
    })
      .then(function (response) {
        if (response.ok) {
          _reloadModule(module);
          showToast("info", "Setting deactivated.");
          return;
        }
        return response.json().then(function (err) {
          showToast("error", err.error || "Failed to delete setting.");
        });
      })
      .catch(function () {
        showToast("error", "Network error deleting setting.");
      });
  });
}

function handleAction(event) {
  var button = event.target.closest("[data-action]");
  if (!button) return;
  var action = button.getAttribute("data-action");
  if (action === "add") {
    openAddForm(
      button.getAttribute("data-module"),
      button.getAttribute("data-category"),
      button.getAttribute("data-category-label"),
    );
  } else if (action === "edit") {
    openEditForm({
      id: button.getAttribute("data-id"),
      module: button.getAttribute("data-module"),
      category: button.getAttribute("data-category"),
      value: button.getAttribute("data-value"),
      displayName: button.getAttribute("data-display-name"),
      sortOrder: parseInt(button.getAttribute("data-sort-order"), 10) || 0,
      isActive: button.getAttribute("data-is-active") === "true",
      isProtected: button.getAttribute("data-is-protected") === "true",
    });
  } else if (action === "delete") {
    deleteSetting(
      button.getAttribute("data-id"),
      button.getAttribute("data-module"),
      button.getAttribute("data-label"),
    );
  }
}

function initSettingsPage() {
  if (!document.getElementById("settings-tabContent")) return;
  loadAllModules();
  document.addEventListener("click", handleAction);
  var saveBtn = document.getElementById("settingFormSave");
  if (saveBtn) saveBtn.addEventListener("click", saveSetting);
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", initSettingsPage);
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    csrfToken: csrfToken,
    showToast: showToast,
    escapeHtml: escapeHtml,
    escapeAttr: escapeAttr,
    categoryLabel: categoryLabel,
    groupByCategory: groupByCategory,
    orderedCategories: orderedCategories,
    renderRow: renderRow,
    renderCategoryCard: renderCategoryCard,
    renderModuleHtml: renderModuleHtml,
    parseCategoryLabels: parseCategoryLabels,
    loadModule: loadModule,
    loadAllModules: loadAllModules,
    openAddForm: openAddForm,
    openEditForm: openEditForm,
    saveSetting: saveSetting,
    deleteSetting: deleteSetting,
    handleAction: handleAction,
    initSettingsPage: initSettingsPage,
  };
}
