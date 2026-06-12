/**
 * Tests for custom-fields-conditional.js — conditional ("Show only when")
 * visibility for custom fields.
 */

const MODULE_PATH = "../../../src/static/js/custom-fields-conditional";

let C;

beforeEach(() => {
  jest.resetModules();
  document.body.innerHTML = "";
  C = require(MODULE_PATH);
});

function buildDom(controlHtml, expected) {
  document.body.innerHTML =
    controlHtml +
    '<div class="form-group" data-depends-on="order_type" ' +
    'data-depends-value="' +
    expected +
    '" style="display: none">' +
    '<input type="text" name="cf_extra" />' +
    "</div>";
}

describe("controlValue", () => {
  test("returns checkbox state as true/false strings", () => {
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = true;
    expect(C.controlValue(box)).toBe("true");
    box.checked = false;
    expect(C.controlValue(box)).toBe("false");
  });

  test("returns the raw value for other inputs", () => {
    const input = document.createElement("input");
    input.value = "PM";
    expect(C.controlValue(input)).toBe("PM");
  });

  test("returns empty string for a missing control", () => {
    expect(C.controlValue(null)).toBe("");
  });
});

describe("findControl", () => {
  test("prefers a custom field (cf_) over a system field", () => {
    document.body.innerHTML =
      '<input name="status" value="sys" />' +
      '<input name="cf_status" value="custom" />';
    expect(C.findControl("status").value).toBe("custom");
  });

  test("falls back to a system field name", () => {
    document.body.innerHTML = '<input name="order_type" value="PM" />';
    expect(C.findControl("order_type").value).toBe("PM");
  });
});

describe("initConditionalFields", () => {
  test("shows and enables the field when the controller matches", () => {
    buildDom(
      '<select name="order_type"><option value="PM" selected>PM</option></select>',
      "PM",
    );
    C.initConditionalFields(document);
    const group = document.querySelector("[data-depends-on]");
    expect(group.style.display).toBe("");
    expect(group.querySelector("input").disabled).toBe(false);
  });

  test("hides and disables the field when the controller does not match", () => {
    buildDom(
      '<select name="order_type"><option value="Reactive" selected>Reactive</option></select>',
      "PM",
    );
    C.initConditionalFields(document);
    const group = document.querySelector("[data-depends-on]");
    expect(group.style.display).toBe("none");
    expect(group.querySelector("input").disabled).toBe(true);
  });

  test("reacts live when the controlling field changes", () => {
    buildDom(
      '<select name="order_type"><option value="Reactive">Reactive</option><option value="PM">PM</option></select>',
      "PM",
    );
    C.initConditionalFields(document);
    const control = document.querySelector('[name="order_type"]');
    const group = document.querySelector("[data-depends-on]");
    expect(group.style.display).toBe("none");

    control.value = "PM";
    control.dispatchEvent(new Event("change"));
    expect(group.style.display).toBe("");
    expect(group.querySelector("input").disabled).toBe(false);
  });

  test("disables the input when no controlling field is present", () => {
    document.body.innerHTML =
      '<div class="form-group" data-depends-on="ghost" data-depends-value="x">' +
      '<input type="text" name="cf_extra" /></div>';
    C.initConditionalFields(document);
    const group = document.querySelector("[data-depends-on]");
    expect(group.querySelector("input").disabled).toBe(true);
  });

  test("collapses the enclosing column when the field is hidden", () => {
    document.body.innerHTML =
      '<select name="report_type"><option value="other" selected>Other</option></select>' +
      '<div class="custom-fields-section"><h5>Additional Information</h5>' +
      '<div class="row"><div class="col-md-6">' +
      '<div class="form-group" data-depends-on="report_type" data-depends-value="custom" style="display: none">' +
      '<input type="text" name="cf_extra" /></div></div></div></div>';
    C.initConditionalFields(document);
    expect(document.querySelector(".col-md-6").style.display).toBe("none");
  });
});

describe("section heading visibility", () => {
  function buildSection(controlValue) {
    document.body.innerHTML =
      '<select name="report_type"><option value="other">Other</option>' +
      '<option value="custom">Custom</option></select>' +
      '<div class="custom-fields-section"><h5>Additional Information</h5>' +
      '<div class="row"><div class="col-md-6">' +
      '<div class="form-group" data-depends-on="report_type" data-depends-value="custom" style="display: none">' +
      '<input type="text" name="cf_extra" /></div></div></div></div>';
    document.querySelector('[name="report_type"]').value = controlValue;
  }

  test("hides the section when none of its fields are visible", () => {
    buildSection("other");
    C.initConditionalFields(document);
    expect(document.querySelector(".custom-fields-section").style.display).toBe(
      "none",
    );
  });

  test("shows the section once a field becomes visible", () => {
    buildSection("other");
    C.initConditionalFields(document);
    const control = document.querySelector('[name="report_type"]');
    control.value = "custom";
    control.dispatchEvent(new Event("change"));
    expect(document.querySelector(".custom-fields-section").style.display).toBe(
      "",
    );
  });

  test("keeps a section with an unconditional field always visible", () => {
    document.body.innerHTML =
      '<div class="custom-fields-section"><h5>Additional Information</h5>' +
      '<div class="row"><div class="col-md-6">' +
      '<div class="form-group"><input type="text" name="cf_always" /></div>' +
      "</div></div></div>";
    C.initConditionalFields(document);
    expect(document.querySelector(".custom-fields-section").style.display).toBe(
      "",
    );
  });
});
