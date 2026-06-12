/**
 * Generic (custom-field-driven) report detail page.
 *
 * Toggles between the read-only view and the inline edit form. The custom
 * fields inside the edit form are revealed by the shared
 * custom-fields-conditional.js engine via a hidden report_type input.
 */

(function () {
  function show(el) {
    if (el) el.style.display = "";
  }

  function hide(el) {
    if (el) el.style.display = "none";
  }

  function initGenericReportDetail() {
    var editBtn = document.getElementById("editReportBtn");
    var cancelBtn = document.getElementById("cancelEditBtn");
    var readView = document.getElementById("reportReadView");
    var editView = document.getElementById("reportEditView");

    if (!editBtn || !editView || !readView) return;

    editBtn.addEventListener("click", function () {
      hide(readView);
      show(editView);
      hide(editBtn);
    });

    if (cancelBtn) {
      cancelBtn.addEventListener("click", function () {
        hide(editView);
        show(readView);
        show(editBtn);
      });
    }
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", initGenericReportDetail);
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { initGenericReportDetail: initGenericReportDetail };
  }
})();
