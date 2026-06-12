/**
 * Settings page — manage form field definitions per module.
 */

var FIELDS_API_BASE = "/api/v1/field-definitions";

var FIELD_TYPE_LABELS = {
  text: "Text",
  textarea: "Textarea",
  number: "Number",
  date: "Date",
  select: "Dropdown",
  reference: "Linked",
  checkbox: "Checkbox",
};

function fieldsCsrfToken() {
  var meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function fieldsShowToast(type, message) {
  if (typeof ToastNotification !== "undefined") {
    ToastNotification.show(message, type);
  } else {
    alert(message);
  }
}

function fieldsEscapeHtml(text) {
  var div = document.createElement("div");
  div.appendChild(document.createTextNode(text == null ? "" : text));
  return div.innerHTML;
}

function fieldsEscapeAttr(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fieldTypeLabel(fieldType) {
  return FIELD_TYPE_LABELS[fieldType] || fieldType;
}

function conditionLabel(fieldDef, labelByKey) {
  if (!fieldDef.depends_on) return "";
  var parentLabel =
    (labelByKey && labelByKey[fieldDef.depends_on]) || fieldDef.depends_on;
  var value =
    fieldDef.depends_on_value == null ? "" : String(fieldDef.depends_on_value);
  return parentLabel + " = " + value;
}

function renderFieldRow(fieldDef, module, labelByKey) {
  var html = "<tr>";
  html += "<td>" + fieldsEscapeHtml(fieldDef.label) + "</td>";
  html +=
    "<td>" + fieldsEscapeHtml(fieldTypeLabel(fieldDef.field_type)) + "</td>";
  html += "<td>" + (parseInt(fieldDef.sort_order, 10) || 0) + "</td>";
  html +=
    "<td>" +
    (fieldDef.is_required
      ? '<span class="badge badge-info">Yes</span>'
      : '<span class="text-muted">No</span>') +
    "</td>";
  html +=
    '<td><span class="badge badge-' +
    (fieldDef.is_active ? "success" : "secondary") +
    '">' +
    (fieldDef.is_active ? "Active" : "Inactive") +
    "</span></td>";
  var condition = conditionLabel(fieldDef, labelByKey);
  html +=
    "<td>" +
    (condition
      ? '<span class="badge badge-light border">' +
        fieldsEscapeHtml(condition) +
        "</span>"
      : '<span class="text-muted">Always</span>') +
    "</td>";
  html += '<td class="text-right">';
  html +=
    '<button type="button" class="btn btn-sm btn-outline-primary mr-1" ' +
    'data-field-action="edit" data-id="' +
    fieldsEscapeAttr(fieldDef.id) +
    '" data-module="' +
    fieldsEscapeAttr(module) +
    '" data-label="' +
    fieldsEscapeAttr(fieldDef.label) +
    '" data-field-type="' +
    fieldsEscapeAttr(fieldDef.field_type) +
    '" data-setting-category="' +
    fieldsEscapeAttr(fieldDef.setting_category || "") +
    '" data-depends-on="' +
    fieldsEscapeAttr(fieldDef.depends_on || "") +
    '" data-depends-on-value="' +
    fieldsEscapeAttr(
      fieldDef.depends_on_value == null ? "" : fieldDef.depends_on_value,
    ) +
    '" data-sort-order="' +
    (parseInt(fieldDef.sort_order, 10) || 0) +
    '" data-is-required="' +
    (fieldDef.is_required ? "true" : "false") +
    '" data-is-active="' +
    (fieldDef.is_active ? "true" : "false") +
    '"><i class="fas fa-edit"></i></button>';
  html +=
    '<button type="button" class="btn btn-sm btn-outline-danger" ' +
    'data-field-action="delete" data-id="' +
    fieldsEscapeAttr(fieldDef.id) +
    '" data-module="' +
    fieldsEscapeAttr(module) +
    '" data-label="' +
    fieldsEscapeAttr(fieldDef.label) +
    '"><i class="fas fa-trash"></i></button>';
  html += "</td></tr>";
  return html;
}

function renderFieldsModuleHtml(fields, module) {
  var html = '<div class="card mb-3">';
  html +=
    '<div class="card-header bg-white d-flex justify-content-between align-items-center">';
  html += '<h5 class="mb-0">Form Fields</h5>';
  html +=
    '<button type="button" class="btn btn-sm btn-primary" data-field-action="add" ' +
    'data-module="' +
    fieldsEscapeAttr(module) +
    '"><i class="fas fa-plus"></i> Add Field</button>';
  html += "</div>";
  html += '<div class="card-body p-0">';
  if (!fields.length) {
    html +=
      '<div class="alert alert-info m-3 mb-0">No fields configured for this module yet.</div>';
  } else {
    html += '<table class="table table-sm table-hover mb-0">';
    html +=
      "<thead><tr><th>Label</th><th>Type</th>" +
      "<th>Order</th><th>Required</th><th>Active</th><th>Show Only When</th>" +
      '<th class="text-right">Actions</th></tr></thead><tbody>';
    var labelByKey = {};
    for (var k = 0; k < fields.length; k++) {
      labelByKey[fields[k].field_key] = fields[k].label;
    }
    for (var i = 0; i < fields.length; i++) {
      html += renderFieldRow(fields[i], module, labelByKey);
    }
    html += "</tbody></table>";
  }
  html += "</div></div>";
  return html;
}

function loadFieldsModule(container) {
  var module = container.getAttribute("data-fields-module");
  return fetch(FIELDS_API_BASE + "?module=" + encodeURIComponent(module))
    .then(function (response) {
      if (!response.ok) throw new Error("Failed to load fields");
      return response.json();
    })
    .then(function (fields) {
      container.innerHTML = renderFieldsModuleHtml(fields, module);
    })
    .catch(function () {
      container.innerHTML =
        '<div class="alert alert-danger mb-0">Error loading field definitions.</div>';
    });
}

function loadAllFieldsModules() {
  var containers = document.querySelectorAll("[data-fields-module]");
  for (var i = 0; i < containers.length; i++) {
    loadFieldsModule(containers[i]);
  }
}

function toggleFieldModal(action) {
  if (typeof window.jQuery !== "undefined") {
    window.jQuery("#fieldFormModal").modal(action);
  }
}

function _setFieldValue(id, value) {
  var el = document.getElementById(id);
  if (el) el.value = value;
}

function syncSettingCategoryVisibility() {
  var typeEl = document.getElementById("fieldType");
  if (!typeEl) return;
  var hint = document.getElementById("fieldSelectHint");
  if (hint) hint.style.display = typeEl.value === "select" ? "" : "none";
  var refGroup = document.getElementById("fieldReferenceGroup");
  if (refGroup)
    refGroup.style.display = typeEl.value === "reference" ? "" : "none";
}

// Metadata about each candidate parent field, keyed by field_key. Lets the
// condition value control mirror the parent's real options (so the stored
// depends_on_value is the machine value the form actually submits, not a label).
var _dependsParentMeta = {};
var _dependsModule = "";

function _dependsValueTextHtml(value) {
  return (
    '<input type="text" class="form-control" id="fieldDependsOnValue" ' +
    'placeholder="equals this value..." maxlength="255" value="' +
    fieldsEscapeAttr(value) +
    '" />'
  );
}

function _dependsValueSelectHtml(options, currentValue) {
  var html = '<select class="form-control" id="fieldDependsOnValue">';
  html += '<option value="">Select a value...</option>';
  for (var i = 0; i < options.length; i++) {
    var opt = options[i];
    var selected =
      String(opt.value) === String(currentValue) ? " selected" : "";
    html +=
      '<option value="' +
      fieldsEscapeAttr(opt.value) +
      '"' +
      selected +
      ">" +
      fieldsEscapeHtml(opt.display_name) +
      "</option>";
  }
  html += "</select>";
  return html;
}

function syncDependsOnValue(currentValue) {
  var dependsOn = document.getElementById("fieldDependsOn");
  var wrap = document.getElementById("fieldDependsOnValueWrap");
  if (!dependsOn || !wrap) return Promise.resolve();
  if (!dependsOn.value) {
    wrap.style.display = "none";
    wrap.innerHTML = _dependsValueTextHtml("");
    return Promise.resolve();
  }
  wrap.style.display = "";
  var meta = _dependsParentMeta[dependsOn.value] || {};
  if (meta.field_type === "checkbox") {
    wrap.innerHTML = _dependsValueSelectHtml(
      [
        { value: "true", display_name: "Yes (checked)" },
        { value: "false", display_name: "No (unchecked)" },
      ],
      currentValue,
    );
    return Promise.resolve();
  }
  if (meta.field_type === "select" && meta.setting_category) {
    return fetch(
      "/api/v1/settings?module=" +
        encodeURIComponent(_dependsModule) +
        "&category=" +
        encodeURIComponent(meta.setting_category) +
        "&active_only=true",
    )
      .then(function (response) {
        if (!response.ok) throw new Error("Failed to load options");
        return response.json();
      })
      .then(function (options) {
        wrap.innerHTML = _dependsValueSelectHtml(options || [], currentValue);
      })
      .catch(function () {
        wrap.innerHTML = _dependsValueTextHtml(currentValue);
      });
  }
  // Free-form parents (text, number, date, reference): keep a text input.
  wrap.innerHTML = _dependsValueTextHtml(currentValue);
  return Promise.resolve();
}

function populateDependsOnOptions(module, excludeId) {
  var select = document.getElementById("fieldDependsOn");
  if (!select) return Promise.resolve();
  _dependsModule = module;
  _dependsParentMeta = {};
  return fetch(FIELDS_API_BASE + "?module=" + encodeURIComponent(module))
    .then(function (response) {
      if (!response.ok) throw new Error("Failed to load fields");
      return response.json();
    })
    .then(function (fields) {
      var html = '<option value="">Always show</option>';
      for (var i = 0; i < fields.length; i++) {
        var field = fields[i];
        _dependsParentMeta[field.field_key] = {
          field_type: field.field_type,
          setting_category: field.setting_category || "",
        };
        if (excludeId && String(field.id) === String(excludeId)) continue;
        html +=
          '<option value="' +
          fieldsEscapeAttr(field.field_key) +
          '">' +
          fieldsEscapeHtml(field.label) +
          "</option>";
      }
      select.innerHTML = html;
    })
    .catch(function () {
      select.innerHTML = '<option value="">Always show</option>';
    });
}

function openAddFieldForm(module) {
  _setFieldValue("fieldId", "");
  _setFieldValue("fieldModule", module);
  _setFieldValue("fieldLabel", "");
  _setFieldValue("fieldType", "text");
  _setFieldValue("fieldReferenceTarget", "");
  _setFieldValue("fieldSortOrder", "0");
  var required = document.getElementById("fieldIsRequired");
  if (required) required.checked = false;
  var active = document.getElementById("fieldIsActive");
  if (active) active.checked = true;
  var title = document.getElementById("fieldFormModalTitle");
  if (title) title.textContent = "Add Field";
  syncSettingCategoryVisibility();
  populateDependsOnOptions(module, null).then(function () {
    _setFieldValue("fieldDependsOn", "");
    syncDependsOnValue("");
  });
  toggleFieldModal("show");
}

function openEditFieldForm(data) {
  _setFieldValue("fieldId", data.id);
  _setFieldValue("fieldModule", data.module);
  _setFieldValue("fieldLabel", data.label);
  _setFieldValue("fieldType", data.fieldType);
  _setFieldValue(
    "fieldReferenceTarget",
    data.fieldType === "reference" ? data.settingCategory || "" : "",
  );
  _setFieldValue("fieldSortOrder", String(data.sortOrder));
  var required = document.getElementById("fieldIsRequired");
  if (required) required.checked = data.isRequired;
  var active = document.getElementById("fieldIsActive");
  if (active) active.checked = data.isActive;
  var title = document.getElementById("fieldFormModalTitle");
  if (title) title.textContent = "Edit Field";
  syncSettingCategoryVisibility();
  populateDependsOnOptions(data.module, data.id).then(function () {
    _setFieldValue("fieldDependsOn", data.dependsOn || "");
    syncDependsOnValue(data.dependsOnValue || "");
  });
  toggleFieldModal("show");
}

function _reloadFieldsModule(module) {
  var container = document.querySelector(
    '[data-fields-module="' + module + '"]',
  );
  if (container) loadFieldsModule(container);
}

function refreshModuleDropdownCategories(module) {
  // A custom select field auto-creates/removes its own dropdown category. Pull
  // the fresh category list and re-render the module's Dropdown Options pane so
  // the change is reflected immediately, without a full page reload.
  var container = document.querySelector(
    '[data-settings-module="' + module + '"]',
  );
  if (!container) return Promise.resolve();
  return fetch(
    "/api/v1/settings/categories?module=" + encodeURIComponent(module),
  )
    .then(function (response) {
      if (!response.ok) throw new Error("Failed to load categories");
      return response.json();
    })
    .then(function (data) {
      container.setAttribute(
        "data-categories",
        (data.categories || []).join(","),
      );
      container.setAttribute(
        "data-category-labels",
        JSON.stringify(data.labels || {}),
      );
      // ``loadModule`` is defined by the sibling settings-page.js script and
      // re-renders the Dropdown Options pane from the refreshed attributes.
      if (typeof window.loadModule === "function") {
        window.loadModule(container);
      }
    })
    .catch(function () {
      // Non-fatal: the Dropdown Options pane still refreshes on next page load.
    });
}

function saveFieldDefinition() {
  var id = document.getElementById("fieldId").value;
  var module = document.getElementById("fieldModule").value;
  var label = document.getElementById("fieldLabel").value.trim();
  var fieldType = document.getElementById("fieldType").value;
  var sortOrder =
    parseInt(document.getElementById("fieldSortOrder").value, 10) || 0;
  var isRequired = document.getElementById("fieldIsRequired").checked;
  var isActive = document.getElementById("fieldIsActive").checked;
  var referenceTarget = "";
  var refEl = document.getElementById("fieldReferenceTarget");
  if (refEl) referenceTarget = refEl.value;
  var dependsOn = "";
  var dependsOnEl = document.getElementById("fieldDependsOn");
  if (dependsOnEl) dependsOn = dependsOnEl.value;
  var dependsOnValue = "";
  var dependsOnValueEl = document.getElementById("fieldDependsOnValue");
  if (dependsOnValueEl) dependsOnValue = dependsOnValueEl.value.trim();

  if (!label) {
    fieldsShowToast("error", "Label is required.");
    return Promise.resolve();
  }

  if (fieldType === "reference" && !referenceTarget) {
    fieldsShowToast("error", "Choose what this field links to.");
    return Promise.resolve();
  }

  if (dependsOn && !dependsOnValue) {
    fieldsShowToast("error", "Enter the value this condition must match.");
    return Promise.resolve();
  }

  var url = id ? FIELDS_API_BASE + "/" + id : FIELDS_API_BASE;
  var method = id ? "PUT" : "POST";
  var payload = {
    label: label,
    field_type: fieldType,
    sort_order: sortOrder,
    is_required: isRequired,
    is_active: isActive,
    depends_on: dependsOn,
    depends_on_value: dependsOn ? dependsOnValue : "",
  };
  if (fieldType === "reference") {
    payload.setting_category = referenceTarget;
  }
  if (!id) {
    payload.module = module;
  }

  return fetch(url, {
    method: method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": fieldsCsrfToken(),
    },
    body: JSON.stringify(payload),
  })
    .then(function (response) {
      if (response.ok) {
        toggleFieldModal("hide");
        _reloadFieldsModule(module);
        refreshModuleDropdownCategories(module);
        fieldsShowToast("success", id ? "Field updated." : "Field created.");
        return;
      }
      return response.json().then(function (err) {
        fieldsShowToast("error", err.error || "Failed to save field.");
      });
    })
    .catch(function () {
      fieldsShowToast("error", "Network error saving field.");
    });
}

function deleteFieldDefinition(id, module, label) {
  var message =
    'Delete the field "' +
    label +
    '"? Existing records keep their stored values.';
  showDeleteConfirm(null, message, function () {
    fetch(FIELDS_API_BASE + "/" + id, {
      method: "DELETE",
      headers: { "X-CSRFToken": fieldsCsrfToken() },
    })
      .then(function (response) {
        if (response.ok) {
          _reloadFieldsModule(module);
          refreshModuleDropdownCategories(module);
          fieldsShowToast("info", "Field deleted.");
          return;
        }
        return response.json().then(function (err) {
          fieldsShowToast("error", err.error || "Failed to delete field.");
        });
      })
      .catch(function () {
        fieldsShowToast("error", "Network error deleting field.");
      });
  });
}

function handleFieldAction(event) {
  var button = event.target.closest("[data-field-action]");
  if (!button) return;
  var action = button.getAttribute("data-field-action");
  if (action === "add") {
    openAddFieldForm(button.getAttribute("data-module"));
  } else if (action === "edit") {
    openEditFieldForm({
      id: button.getAttribute("data-id"),
      module: button.getAttribute("data-module"),
      label: button.getAttribute("data-label"),
      fieldType: button.getAttribute("data-field-type"),
      settingCategory: button.getAttribute("data-setting-category") || "",
      dependsOn: button.getAttribute("data-depends-on") || "",
      dependsOnValue: button.getAttribute("data-depends-on-value") || "",
      sortOrder: parseInt(button.getAttribute("data-sort-order"), 10) || 0,
      isRequired: button.getAttribute("data-is-required") === "true",
      isActive: button.getAttribute("data-is-active") === "true",
    });
  } else if (action === "delete") {
    deleteFieldDefinition(
      button.getAttribute("data-id"),
      button.getAttribute("data-module"),
      button.getAttribute("data-label"),
    );
  }
}

function initSettingsFieldsPage() {
  if (!document.querySelector("[data-fields-module]")) return;
  loadAllFieldsModules();
  document.addEventListener("click", handleFieldAction);
  var saveBtn = document.getElementById("fieldFormSave");
  if (saveBtn) saveBtn.addEventListener("click", saveFieldDefinition);
  var typeEl = document.getElementById("fieldType");
  if (typeEl) typeEl.addEventListener("change", syncSettingCategoryVisibility);
  var dependsOnEl = document.getElementById("fieldDependsOn");
  if (dependsOnEl)
    dependsOnEl.addEventListener("change", function () {
      syncDependsOnValue("");
    });
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", initSettingsFieldsPage);
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    fieldsCsrfToken: fieldsCsrfToken,
    fieldsShowToast: fieldsShowToast,
    fieldsEscapeHtml: fieldsEscapeHtml,
    fieldsEscapeAttr: fieldsEscapeAttr,
    fieldTypeLabel: fieldTypeLabel,
    conditionLabel: conditionLabel,
    renderFieldRow: renderFieldRow,
    renderFieldsModuleHtml: renderFieldsModuleHtml,
    loadFieldsModule: loadFieldsModule,
    loadAllFieldsModules: loadAllFieldsModules,
    refreshModuleDropdownCategories: refreshModuleDropdownCategories,
    openAddFieldForm: openAddFieldForm,
    openEditFieldForm: openEditFieldForm,
    saveFieldDefinition: saveFieldDefinition,
    deleteFieldDefinition: deleteFieldDefinition,
    handleFieldAction: handleFieldAction,
    syncSettingCategoryVisibility: syncSettingCategoryVisibility,
    syncDependsOnValue: syncDependsOnValue,
    populateDependsOnOptions: populateDependsOnOptions,
    initSettingsFieldsPage: initSettingsFieldsPage,
  };
}
