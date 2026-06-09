#!/usr/bin/env node
/**
 * Sync mockCMMS Roadmap project fields from issue labels.
 *
 * Requires a token with org Project (v2) write access — typically a GitHub App
 * installation token (see sync-project-fields.yml). GITHUB_TOKEN alone cannot
 * write org-owned projects.
 *
 * Environment:
 *   PROJECT_TOKEN   Bearer token (App installation token)
 *   GRAPHQL_URL     e.g. https://github.example.com/api/graphql
 *   ISSUE_NUMBER    Issue to sync (required)
 *   REPO            owner/repo (default: mntc-biw/mockCMMS)
 *   PROJECT_ORG     org login (default: mntc-biw)
 *   PROJECT_NUMBER  project number (default: 1)
 *   DRY_RUN         set to "1" to log actions without mutating
 */

import https from "node:https";
import { createRequire } from "node:module";
import { URL } from "node:url";

const require = createRequire(import.meta.url);
const {
  PROJECT_ORG: DEFAULT_ORG,
  PROJECT_NUMBER: DEFAULT_NUMBER,
  REPO_OWNER,
  REPO_NAME,
  SYNCED_FIELDS,
  mapLabelsToFieldValues,
  indexSingleSelectFields,
  diffFieldUpdates,
} = require("./sync-project-fields-lib.js");

const graphqlUrl = process.env.GRAPHQL_URL || process.env.GITHUB_GRAPHQL_URL;
const token = process.env.PROJECT_TOKEN;
const issueNumber = Number(process.env.ISSUE_NUMBER || "");
const dryRun = process.env.DRY_RUN === "1";
const repo = process.env.REPO || `${REPO_OWNER}/${REPO_NAME}`;
const [owner, name] = repo.split("/");
const projectOrg = process.env.PROJECT_ORG || DEFAULT_ORG;
const projectNumber = Number(process.env.PROJECT_NUMBER || DEFAULT_NUMBER);

function fail(message) {
  console.error(`::error::${message}`);
  process.exit(1);
}

if (!graphqlUrl) {
  fail("GRAPHQL_URL (or GITHUB_GRAPHQL_URL) is required.");
}
if (!token) {
  fail(
    "PROJECT_TOKEN is required (GitHub App installation token with project write).",
  );
}
if (!Number.isInteger(issueNumber) || issueNumber <= 0) {
  fail("ISSUE_NUMBER must be a positive integer.");
}
if (!owner || !name) {
  fail(`REPO must be owner/repo, got '${repo}'.`);
}

/**
 * @param {string} query
 * @param {Record<string, unknown>} [variables]
 */
function gqlRequest(query, variables) {
  const body = JSON.stringify({ query, variables });
  const url = new URL(graphqlUrl);
  return new Promise((resolve, reject) => {
    const req = https.request(
      {
        hostname: url.hostname,
        port: url.port || 443,
        path: url.pathname + url.search,
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(body),
          "User-Agent": "mockcmms-sync-project-fields",
          "X-GitHub-Api-Version": "2022-11-28",
        },
      },
      (res) => {
        let buf = "";
        res.on("data", (chunk) => {
          buf += chunk;
        });
        res.on("end", () => {
          if ((res.statusCode || 0) < 200 || (res.statusCode || 0) >= 300) {
            reject(new Error(`GraphQL HTTP ${res.statusCode}: ${buf}`));
            return;
          }
          try {
            resolve(JSON.parse(buf));
          } catch (error) {
            reject(new Error(`Invalid GraphQL JSON: ${error.message}`));
          }
        });
      },
    );
    req.on("error", reject);
    req.write(body);
    req.end();
  });
}

const ISSUE_QUERY = `
  query(
    $owner: String!
    $name: String!
    $issueNumber: Int!
    $org: String!
    $projectNumber: Int!
  ) {
    repository(owner: $owner, name: $name) {
      issue(number: $issueNumber) {
        id
        labels(first: 30) { nodes { name } }
        projectItems(first: 20) {
          nodes {
            id
            fieldValues(first: 20) {
              nodes {
                ... on ProjectV2ItemFieldSingleSelectValue {
                  name
                  field { ... on ProjectV2SingleSelectField { name } }
                }
              }
            }
            project { ... on ProjectV2 { id number title } }
          }
        }
      }
    }
    organization(login: $org) {
      projectV2(number: $projectNumber) {
        id
        fields(first: 40) {
          nodes {
            ... on ProjectV2SingleSelectField {
              id
              name
              options { id name }
            }
          }
        }
      }
    }
  }
`;

const ADD_ITEM = `
  mutation($projectId: ID!, $contentId: ID!) {
    addProjectV2ItemById(input: { projectId: $projectId, contentId: $contentId }) {
      item { id }
    }
  }
`;

const SET_FIELD = `
  mutation($projectId: ID!, $itemId: ID!, $fieldId: ID!, $optionId: String!) {
    updateProjectV2ItemFieldValue(
      input: {
        projectId: $projectId
        itemId: $itemId
        fieldId: $fieldId
        value: { singleSelectOptionId: $optionId }
      }
    ) {
      projectV2Item { id }
    }
  }
`;

const CLEAR_FIELD = `
  mutation($projectId: ID!, $itemId: ID!, $fieldId: ID!) {
    clearProjectV2ItemFieldValue(
      input: { projectId: $projectId, itemId: $itemId, fieldId: $fieldId }
    ) {
      projectV2Item { id }
    }
  }
`;

async function main() {
  const response = await gqlRequest(ISSUE_QUERY, {
    owner,
    name,
    issueNumber,
    org: projectOrg,
    projectNumber,
  });

  if (response.errors) {
    fail(`GraphQL errors: ${JSON.stringify(response.errors)}`);
  }

  const issue = response.data?.repository?.issue;
  if (!issue) {
    fail(`Issue #${issueNumber} not found in ${repo}.`);
  }

  const project = response.data?.organization?.projectV2;
  if (!project?.id) {
    fail(`Project ${projectOrg}#${projectNumber} not found or not accessible.`);
  }

  const labels = (issue.labels?.nodes || []).map((node) => node.name);
  const desired = mapLabelsToFieldValues(labels);
  const fieldIndex = indexSingleSelectFields(project.fields?.nodes || []);

  for (const fieldName of SYNCED_FIELDS) {
    if (!fieldIndex[fieldName]) {
      fail(`Project is missing single-select field '${fieldName}'.`);
    }
  }

  let item = (issue.projectItems?.nodes || []).find(
    (node) => node.project?.number === projectNumber,
  );

  if (!item) {
    console.log(
      `Issue #${issueNumber} is not on project ${projectNumber}; adding it.`,
    );
    if (dryRun) {
      console.log(`DRY_RUN: would add issue #${issueNumber} to the project.`);
      return;
    }
    const addResponse = await gqlRequest(ADD_ITEM, {
      projectId: project.id,
      contentId: issue.id,
    });
    if (addResponse.errors) {
      fail(
        `addProjectV2ItemById failed: ${JSON.stringify(addResponse.errors)}`,
      );
    }
    const newItemId = addResponse.data?.addProjectV2ItemById?.item?.id;
    if (!newItemId) {
      fail("addProjectV2ItemById returned no item id.");
    }
    item = { id: newItemId, fieldValues: { nodes: [] } };
  }

  /** @type {Record<string, string>} */
  const current = {};
  for (const fv of item.fieldValues?.nodes || []) {
    if (fv?.field?.name && fv.name) {
      current[fv.field.name] = fv.name;
    }
  }

  const updates = diffFieldUpdates(desired, current);
  if (updates.length === 0) {
    console.log(`Issue #${issueNumber}: project fields already in sync.`);
    return;
  }

  for (const update of updates) {
    const meta = fieldIndex[update.fieldName];
    if (update.action === "set") {
      const optionId = meta.options.get(update.optionName || "");
      if (!optionId) {
        fail(
          `Project field '${update.fieldName}' has no option '${update.optionName}'.`,
        );
      }
      console.log(
        `Issue #${issueNumber}: set ${update.fieldName} = ${update.optionName}`,
      );
      if (dryRun) {
        continue;
      }
      const setResponse = await gqlRequest(SET_FIELD, {
        projectId: project.id,
        itemId: item.id,
        fieldId: meta.fieldId,
        optionId,
      });
      if (setResponse.errors) {
        fail(`set field failed: ${JSON.stringify(setResponse.errors)}`);
      }
    } else {
      console.log(`Issue #${issueNumber}: clear ${update.fieldName}`);
      if (dryRun) {
        continue;
      }
      const clearResponse = await gqlRequest(CLEAR_FIELD, {
        projectId: project.id,
        itemId: item.id,
        fieldId: meta.fieldId,
      });
      if (clearResponse.errors) {
        fail(`clear field failed: ${JSON.stringify(clearResponse.errors)}`);
      }
    }
  }

  console.log(`Issue #${issueNumber}: synced ${updates.length} field(s).`);
}

main().catch((error) => fail(error.message));
