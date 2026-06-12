// custom-fields-conditional.js
// Drives conditional ("Show only when") visibility for custom fields rendered by
// the custom_field_input macro. A conditional field's wrapper carries
// data-depends-on (the controlling field's key) and data-depends-value (the
// value that reveals it). The controlling field may be a system input
// (name="<key>") or another custom field (name="cf_<key>"). When hidden, the
// inner input is disabled so it neither submits a value nor blocks required
// validation.

(function () {
  function findControl(key) {
    return (
      document.querySelector('[name="cf_' + key + '"]') ||
      document.querySelector('[name="' + key + '"]')
    );
  }

  function controlValue(control) {
    if (!control) return "";
    if (control.type === "checkbox") {
      return control.checked ? "true" : "false";
    }
    return control.value;
  }

  function applyGroup(group) {
    var key = group.getAttribute("data-depends-on");
    var expected = group.getAttribute("data-depends-value");
    var control = findControl(key);
    // Without a controlling field the conditional field stays hidden and inert.
    var matches = control ? controlValue(control) === expected : false;
    group.style.display = matches ? "" : "none";
    var input = group.querySelector("input, select, textarea");
    if (input) input.disabled = !matches;
    // Collapse the enclosing grid column so a hidden field leaves no gap.
    var col = group.closest ? group.closest(".col-md-6") : null;
    if (col) col.style.display = matches ? "" : "none";
    return control;
  }

  function refreshSections(scope) {
    // A section heading (e.g. "Additional Information") must only show when at
    // least one of its fields is currently visible.
    var sections = scope.querySelectorAll(".custom-fields-section");
    for (var i = 0; i < sections.length; i++) {
      var groups = sections[i].querySelectorAll(".form-group");
      var anyVisible = false;
      for (var j = 0; j < groups.length; j++) {
        if (groups[j].style.display !== "none") {
          anyVisible = true;
          break;
        }
      }
      sections[i].style.display = anyVisible ? "" : "none";
    }
  }

  function initConditionalFields(root) {
    var scope = root || document;
    var groups = scope.querySelectorAll("[data-depends-on]");
    var controls = [];
    for (var i = 0; i < groups.length; i++) {
      var control = applyGroup(groups[i]);
      if (control && controls.indexOf(control) === -1) controls.push(control);
    }

    function onChange() {
      for (var g = 0; g < groups.length; g++) applyGroup(groups[g]);
      refreshSections(scope);
    }

    for (var c = 0; c < controls.length; c++) {
      controls[c].addEventListener("change", onChange);
      controls[c].addEventListener("input", onChange);
    }
    refreshSections(scope);
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", function () {
      initConditionalFields(document);
    });
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      initConditionalFields: initConditionalFields,
      findControl: findControl,
      controlValue: controlValue,
      refreshSections: refreshSections,
    };
  }
})();
