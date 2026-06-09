/**
 * @jest-environment node
 */

const {
  issueTypeFromLabels,
  componentFromLabels,
  priorityFromLabels,
  mapLabelsToFieldValues,
  indexSingleSelectFields,
  diffFieldUpdates,
  FIELD_ISSUE_TYPE,
  FIELD_COMPONENT,
  FIELD_PRIORITY,
} = require("../../../../.github/scripts/sync-project-fields-lib.js");

describe("sync-project-fields-lib", () => {
  describe("issueTypeFromLabels", () => {
    test("roadmap wins over enhancement", () => {
      expect(issueTypeFromLabels(["enhancement", "roadmap"])).toBe("Roadmap");
    });

    test("bug when no roadmap", () => {
      expect(issueTypeFromLabels(["bug", "priority: high"])).toBe("Bug");
    });

    test("enhancement when no higher-priority type", () => {
      expect(issueTypeFromLabels(["enhancement"])).toBe("Enhancement");
    });

    test("returns null when no type labels", () => {
      expect(issueTypeFromLabels(["priority: high"])).toBeNull();
    });
  });

  describe("componentFromLabels", () => {
    test("maps infrastructure", () => {
      expect(componentFromLabels(["component: infrastructure"])).toBe(
        "Infrastructure",
      );
    });

    test("maps core", () => {
      expect(componentFromLabels(["component: core"])).toBe("Core");
    });
  });

  describe("priorityFromLabels", () => {
    test("maps priority slug", () => {
      expect(priorityFromLabels(["priority: critical"])).toBe("Critical");
    });
  });

  describe("mapLabelsToFieldValues", () => {
    test("maps full label set for infra issue", () => {
      expect(
        mapLabelsToFieldValues([
          "enhancement",
          "priority: high",
          "component: infrastructure",
        ]),
      ).toEqual({
        [FIELD_ISSUE_TYPE]: "Enhancement",
        [FIELD_COMPONENT]: "Infrastructure",
        [FIELD_PRIORITY]: "High",
      });
    });
  });

  describe("indexSingleSelectFields", () => {
    test("indexes option ids by name", () => {
      const index = indexSingleSelectFields([
        {
          id: "field-1",
          name: "Component",
          options: [
            { id: "opt-core", name: "Core" },
            { id: "opt-infra", name: "Infrastructure" },
          ],
        },
      ]);
      expect(index.Component.fieldId).toBe("field-1");
      expect(index.Component.options.get("Infrastructure")).toBe("opt-infra");
    });
  });

  describe("diffFieldUpdates", () => {
    test("skips fields already matching", () => {
      const updates = diffFieldUpdates(
        {
          [FIELD_COMPONENT]: "Infrastructure",
          [FIELD_ISSUE_TYPE]: "Enhancement",
          [FIELD_PRIORITY]: "High",
        },
        {
          [FIELD_COMPONENT]: "Infrastructure",
          [FIELD_ISSUE_TYPE]: "Enhancement",
          [FIELD_PRIORITY]: "High",
        },
      );
      expect(updates).toHaveLength(0);
    });

    test("requests clear when label removed", () => {
      const updates = diffFieldUpdates(
        {
          [FIELD_COMPONENT]: "Core",
          [FIELD_ISSUE_TYPE]: null,
          [FIELD_PRIORITY]: null,
        },
        {
          [FIELD_COMPONENT]: "Core",
          [FIELD_ISSUE_TYPE]: "Enhancement",
          [FIELD_PRIORITY]: "High",
        },
      );
      expect(updates).toEqual([
        { fieldName: FIELD_ISSUE_TYPE, action: "clear" },
        { fieldName: FIELD_PRIORITY, action: "clear" },
      ]);
    });

    test("requests set when value changes", () => {
      const updates = diffFieldUpdates(
        {
          [FIELD_COMPONENT]: "Infrastructure",
          [FIELD_ISSUE_TYPE]: "Enhancement",
          [FIELD_PRIORITY]: "High",
        },
        {
          [FIELD_COMPONENT]: "Core",
          [FIELD_ISSUE_TYPE]: "Enhancement",
          [FIELD_PRIORITY]: "High",
        },
      );
      expect(updates).toEqual([
        {
          fieldName: FIELD_COMPONENT,
          action: "set",
          optionName: "Infrastructure",
        },
      ]);
    });
  });
});
