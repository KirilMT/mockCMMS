/**
 * Organization tab of the settings page — manage entity-backed reference data
 * (Roles, Teams, Satellite Points) directly against their own tables, which are
 * the source of truth (not the Setting model).
 *
 * Renders one card + table per entity and performs CRUD through each entity's
 * REST endpoint using a shared Add/Edit modal, toast notifications, and the
 * global delete-confirm dialog. Deletes are blocked server-side while the record
 * is still referenced by a user (a 409 surfaces as a toast).
 *
 * Wrapped in an IIFE so its helpers never collide with settings-page.js, which
 * defines similarly named globals and a document-level click handler.
 */

(function () {
  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function showToast(type, message) {
    if (typeof ToastNotification !== "undefined") {
      ToastNotification.show(message, type);
    } else if (typeof alert !== "undefined") {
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

  // Context for the currently open Add/Edit modal, so Save knows where to POST
  // or PUT and which entity card to refresh afterwards.
  var current = {
    container: null,
    endpoint: "",
    hasDescription: false,
    id: "",
  };

  function entityMeta(container) {
    return {
      key: container.getAttribute("data-entity-key"),
      label: container.getAttribute("data-entity-label"),
      endpoint: container.getAttribute("data-entity-endpoint"),
      hasDescription:
        container.getAttribute("data-entity-has-description") === "true",
    };
  }

  function renderRow(item, meta) {
    var html = "<tr>";
    html += "<td>" + escapeHtml(item.name) + "</td>";
    if (meta.hasDescription) {
      html += "<td>" + escapeHtml(item.description || "") + "</td>";
    }
    html += '<td class="text-right">';
    html +=
      '<button type="button" class="btn btn-sm btn-outline-primary mr-1" ' +
      'data-org-action="edit" data-id="' +
      escapeAttr(item.id) +
      '" data-name="' +
      escapeAttr(item.name) +
      '" data-description="' +
      escapeAttr(item.description || "") +
      '"><i class="fas fa-edit"></i></button>';
    html +=
      '<button type="button" class="btn btn-sm btn-outline-danger" ' +
      'data-org-action="delete" data-id="' +
      escapeAttr(item.id) +
      '" data-name="' +
      escapeAttr(item.name) +
      '"><i class="fas fa-trash"></i></button>';
    html += "</td></tr>";
    return html;
  }

  function renderCard(items, meta) {
    var colspan = meta.hasDescription ? 3 : 2;
    var html = '<div class="card mb-3">';
    html +=
      '<div class="card-header bg-white d-flex justify-content-between ' +
      'align-items-center">';
    html += '<h5 class="mb-0">' + escapeHtml(meta.label) + "</h5>";
    html +=
      '<button type="button" class="btn btn-sm btn-primary" ' +
      'data-org-action="add"><i class="fas fa-plus"></i> Add</button>';
    html += "</div>";
    html +=
      '<div class="card-body p-0"><table class="table table-sm table-hover ' +
      'mb-0"><thead><tr><th>Name</th>';
    if (meta.hasDescription) {
      html += "<th>Description</th>";
    }
    html += '<th class="text-right">Actions</th></tr></thead><tbody>';
    if (!items.length) {
      html +=
        '<tr><td colspan="' +
        colspan +
        '" class="text-muted text-center py-3">' +
        "No records yet — click <strong>Add</strong> to create one." +
        "</td></tr>";
    }
    for (var i = 0; i < items.length; i++) {
      html += renderRow(items[i], meta);
    }
    html += "</tbody></table></div></div>";
    return html;
  }

  function loadEntity(container) {
    var meta = entityMeta(container);
    return fetch(meta.endpoint)
      .then(function (response) {
        if (!response.ok) throw new Error("Failed to load " + meta.label);
        return response.json();
      })
      .then(function (items) {
        container.innerHTML = renderCard(items || [], meta);
      })
      .catch(function () {
        container.innerHTML =
          '<div class="alert alert-danger mb-0">Error loading ' +
          escapeHtml(meta.label) +
          ".</div>";
      });
  }

  function loadAllEntities() {
    var containers = document.querySelectorAll("[data-entity-key]");
    for (var i = 0; i < containers.length; i++) {
      loadEntity(containers[i]);
    }
  }

  function toggleModal(action) {
    if (typeof window.jQuery !== "undefined") {
      window.jQuery("#orgEntityModal").modal(action);
    }
  }

  function _setValue(id, value) {
    var el = document.getElementById(id);
    if (el) el.value = value;
  }

  function _applyDescriptionVisibility(hasDescription) {
    var group = document.getElementById("orgEntityDescriptionGroup");
    if (group) group.style.display = hasDescription ? "" : "none";
  }

  function openAddForm(container) {
    var meta = entityMeta(container);
    current = {
      container: container,
      endpoint: meta.endpoint,
      hasDescription: meta.hasDescription,
      id: "",
    };
    _setValue("orgEntityId", "");
    _setValue("orgEntityName", "");
    _setValue("orgEntityDescription", "");
    _applyDescriptionVisibility(meta.hasDescription);
    var title = document.getElementById("orgEntityModalTitle");
    if (title) title.textContent = "Add " + singular(meta.label);
    toggleModal("show");
  }

  function openEditForm(container, data) {
    var meta = entityMeta(container);
    current = {
      container: container,
      endpoint: meta.endpoint,
      hasDescription: meta.hasDescription,
      id: data.id,
    };
    _setValue("orgEntityId", data.id);
    _setValue("orgEntityName", data.name);
    _setValue("orgEntityDescription", data.description || "");
    _applyDescriptionVisibility(meta.hasDescription);
    var title = document.getElementById("orgEntityModalTitle");
    if (title) title.textContent = "Edit " + singular(meta.label);
    toggleModal("show");
  }

  function singular(label) {
    if (!label) return "Record";
    return label.replace(/s$/, "");
  }

  function saveEntity() {
    var name = (document.getElementById("orgEntityName") || {}).value || "";
    name = name.trim();
    if (!name) {
      showToast("error", "Name is required.");
      return Promise.resolve();
    }

    var payload = { name: name };
    if (current.hasDescription) {
      var desc =
        (document.getElementById("orgEntityDescription") || {}).value || "";
      payload.description = desc.trim();
    }

    var url = current.id
      ? current.endpoint + "/" + current.id
      : current.endpoint;
    var method = current.id ? "PUT" : "POST";
    var wasEdit = !!current.id;
    var container = current.container;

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
          if (container) loadEntity(container);
          showToast("success", wasEdit ? "Record updated." : "Record created.");
          return;
        }
        return response.json().then(function (err) {
          showToast("error", err.error || "Failed to save record.");
        });
      })
      .catch(function () {
        showToast("error", "Network error saving record.");
      });
  }

  function deleteEntity(container, id, name) {
    var meta = entityMeta(container);
    var message =
      'Delete "' +
      name +
      '"? This permanently removes it. Records still assigned to it cannot be ' +
      "deleted.";
    showDeleteConfirm(null, message, function () {
      fetch(meta.endpoint + "/" + id, {
        method: "DELETE",
        headers: { "X-CSRFToken": csrfToken() },
      })
        .then(function (response) {
          if (response.ok) {
            loadEntity(container);
            showToast("info", "Record deleted.");
            return;
          }
          return response.json().then(function (err) {
            showToast("error", err.error || "Failed to delete record.");
          });
        })
        .catch(function () {
          showToast("error", "Network error deleting record.");
        });
    });
  }

  function handleAction(event) {
    var button = event.target.closest("[data-org-action]");
    if (!button) return;
    var container = button.closest("[data-entity-key]");
    if (!container) return;
    var action = button.getAttribute("data-org-action");
    if (action === "add") {
      openAddForm(container);
    } else if (action === "edit") {
      openEditForm(container, {
        id: button.getAttribute("data-id"),
        name: button.getAttribute("data-name"),
        description: button.getAttribute("data-description"),
      });
    } else if (action === "delete") {
      deleteEntity(
        container,
        button.getAttribute("data-id"),
        button.getAttribute("data-name"),
      );
    }
  }

  function initOrgSettings() {
    if (!document.querySelector("[data-entity-key]")) return;
    loadAllEntities();
    document.addEventListener("click", handleAction);
    var saveBtn = document.getElementById("orgEntitySave");
    if (saveBtn) saveBtn.addEventListener("click", saveEntity);
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", initOrgSettings);
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      csrfToken: csrfToken,
      showToast: showToast,
      escapeHtml: escapeHtml,
      escapeAttr: escapeAttr,
      entityMeta: entityMeta,
      renderRow: renderRow,
      renderCard: renderCard,
      loadEntity: loadEntity,
      loadAllEntities: loadAllEntities,
      openAddForm: openAddForm,
      openEditForm: openEditForm,
      singular: singular,
      saveEntity: saveEntity,
      deleteEntity: deleteEntity,
      handleAction: handleAction,
      initOrgSettings: initOrgSettings,
    };
  }
})();
