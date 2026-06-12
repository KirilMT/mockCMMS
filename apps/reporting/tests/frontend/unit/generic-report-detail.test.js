/**
 * Unit tests for generic-report-detail.js — toggling the read/edit views of a
 * custom (form-driven) report's detail page.
 */

const {
  initGenericReportDetail,
} = require("../../../src/static/js/pages/generic-report-detail");

function setupDom() {
  document.body.innerHTML =
    '<button id="editReportBtn"></button>' +
    '<div id="reportReadView"></div>' +
    '<div id="reportEditView" style="display: none"></div>' +
    '<button id="cancelEditBtn"></button>';
}

describe("generic report detail", () => {
  beforeEach(setupDom);

  test("Edit reveals the edit view and hides the read view", () => {
    initGenericReportDetail();
    document.getElementById("editReportBtn").click();
    expect(document.getElementById("reportEditView").style.display).toBe("");
    expect(document.getElementById("reportReadView").style.display).toBe(
      "none",
    );
    expect(document.getElementById("editReportBtn").style.display).toBe("none");
  });

  test("Cancel restores the read view", () => {
    initGenericReportDetail();
    document.getElementById("editReportBtn").click();
    document.getElementById("cancelEditBtn").click();
    expect(document.getElementById("reportEditView").style.display).toBe(
      "none",
    );
    expect(document.getElementById("reportReadView").style.display).toBe("");
    expect(document.getElementById("editReportBtn").style.display).toBe("");
  });

  test("is a no-op when the page elements are absent", () => {
    document.body.innerHTML = "";
    expect(() => initGenericReportDetail()).not.toThrow();
  });
});
