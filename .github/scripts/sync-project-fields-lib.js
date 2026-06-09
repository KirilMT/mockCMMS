/**
 * Label → mockCMMS Roadmap project field mapping.
 *
 * Issue labels are the source of truth; project single-select fields
 * (Issue type, Component, Priority) are a display/sort layer on board #1.
 */

/** @typedef {Record<string, string | null>} FieldValueMap */

const PROJECT_ORG = "mntc-biw";
const PROJECT_NUMBER = 1;
const REPO_OWNER = "mntc-biw";
const REPO_NAME = "mockCMMS";

const FIELD_ISSUE_TYPE = "Issue type";
const FIELD_COMPONENT = "Component";
const FIELD_PRIORITY = "Priority";

const SYNCED_FIELDS = [FIELD_ISSUE_TYPE, FIELD_COMPONENT, FIELD_PRIORITY];

/** Map `component: <slug>` suffix to board option name. */
const COMPONENT_SLUG_TO_BOARD = {
  core: "Core",
  infrastructure: "Infrastructure",
  reporting: "Reporting",
  planning: "Planning",
  monitoring: "Monitoring",
  troubleshooting: "Troubleshooting",
  analytics: "Analytics",
};

/** Map `priority: <slug>` suffix to board option name. */
const PRIORITY_SLUG_TO_BOARD = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

/**
 * Derive the Issue type board value from label names.
 *
 * @param {string[]} labels
 * @returns {string | null}
 */
function issueTypeFromLabels(labels) {
  const names = new Set(labels.map((label) => label.toLowerCase()));
  if (names.has("roadmap")) {
    return "Roadmap";
  }
  if (names.has("bug")) {
    return "Bug";
  }
  if (names.has("documentation")) {
    return "Documentation";
  }
  if (names.has("question")) {
    return "Question";
  }
  if (names.has("enhancement")) {
    return "Enhancement";
  }
  return null;
}

/**
 * Derive the Component board value from label names.
 *
 * @param {string[]} labels
 * @returns {string | null}
 */
function componentFromLabels(labels) {
  for (const label of labels) {
    const lower = label.toLowerCase();
    if (!lower.startsWith("component:")) {
      continue;
    }
    const slug = lower.slice("component:".length).trim();
    if (Object.prototype.hasOwnProperty.call(COMPONENT_SLUG_TO_BOARD, slug)) {
      return COMPONENT_SLUG_TO_BOARD[slug];
    }
  }
  return null;
}

/**
 * Derive the Priority board value from label names.
 *
 * @param {string[]} labels
 * @returns {string | null}
 */
function priorityFromLabels(labels) {
  for (const label of labels) {
    const lower = label.toLowerCase();
    if (!lower.startsWith("priority:")) {
      continue;
    }
    const slug = lower.slice("priority:".length).trim();
    if (Object.prototype.hasOwnProperty.call(PRIORITY_SLUG_TO_BOARD, slug)) {
      return PRIORITY_SLUG_TO_BOARD[slug];
    }
  }
  return null;
}

/**
 * Map issue labels to the three synced project field display values.
 *
 * @param {string[]} labels
 * @returns {FieldValueMap}
 */
function mapLabelsToFieldValues(labels) {
  return {
    [FIELD_ISSUE_TYPE]: issueTypeFromLabels(labels),
    [FIELD_COMPONENT]: componentFromLabels(labels),
    [FIELD_PRIORITY]: priorityFromLabels(labels),
  };
}

/**
 * Build a field-name → { fieldId, options: Map<optionName, optionId> } index
 * from a ProjectV2 fields query.
 *
 * @param {Array<{ id?: string, name?: string, options?: Array<{ id: string, name: string }> }>} fieldNodes
 * @returns {Record<string, { fieldId: string, options: Map<string, string> }>}
 */
function indexSingleSelectFields(fieldNodes) {
  /** @type {Record<string, { fieldId: string, options: Map<string, string> }>} */
  const index = {};
  for (const field of fieldNodes || []) {
    if (!field || !field.id || !field.name || !field.options) {
      continue;
    }
    const options = new Map();
    for (const option of field.options) {
      if (option && option.name && option.id) {
        options.set(option.name, option.id);
      }
    }
    index[field.name] = { fieldId: field.id, options };
  }
  return index;
}

/**
 * Resolve desired field updates: only fields that differ from current values.
 *
 * @param {FieldValueMap} desired
 * @param {Record<string, string>} current field name → current option name
 * @returns {Array<{ fieldName: string, action: 'set' | 'clear', optionName?: string }>}
 */
function diffFieldUpdates(desired, current) {
  /** @type {Array<{ fieldName: string, action: 'set' | 'clear', optionName?: string }>} */
  const updates = [];
  for (const fieldName of SYNCED_FIELDS) {
    const want = desired[fieldName] ?? null;
    const have = current[fieldName] || null;
    if (want === have) {
      continue;
    }
    if (want) {
      updates.push({ fieldName, action: "set", optionName: want });
    } else if (have) {
      updates.push({ fieldName, action: "clear" });
    }
  }
  return updates;
}

module.exports = {
  PROJECT_ORG,
  PROJECT_NUMBER,
  REPO_OWNER,
  REPO_NAME,
  FIELD_ISSUE_TYPE,
  FIELD_COMPONENT,
  FIELD_PRIORITY,
  SYNCED_FIELDS,
  COMPONENT_SLUG_TO_BOARD,
  PRIORITY_SLUG_TO_BOARD,
  issueTypeFromLabels,
  componentFromLabels,
  priorityFromLabels,
  mapLabelsToFieldValues,
  indexSingleSelectFields,
  diffFieldUpdates,
};
