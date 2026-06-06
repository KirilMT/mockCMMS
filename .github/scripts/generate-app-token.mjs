// Self-contained, BEST-EFFORT GitHub App installation-token generator.
//
// Replaces actions/create-github-app-token, which lives on GitHub.com and
// cannot be resolved on this GitHub Enterprise Server (its mere presence in a
// workflow — even in a skipped step — fails job setup at "Prepare all required
// actions"). This uses ONLY Node built-ins (crypto + https), so it needs no
// external action and no npm packages: it mints an RS256 App JWT, resolves the
// installation for this repository, and exchanges the JWT for an installation
// access token — exactly what the action does internally.
//
// BULLETPROOF CONTRACT: the App token is an OPTIONAL enhancement (it lets the
// release PR trigger CI and be bot-authored). It must NEVER break the release.
// Therefore this script ALWAYS exits 0: on any problem (misconfiguration, a
// non-numeric App ID, an API/network error, ...) it prints a loud ::warning::
// and exits WITHOUT setting the `token` output, so the workflow's
// `steps.app-token.outputs.token || secrets.GITHUB_TOKEN` falls back to
// GITHUB_TOKEN and the release proceeds.
//
// Required environment:
//   GH_API_URL       e.g. https://github.example.com/api/v3 (github.api_url)
//   APP_ID           the GitHub App JWT issuer. On GitHub Enterprise Server the
//                    issuer claim MUST be the App's NUMERIC App ID (a client id
//                    such as "Iv1.…" is rejected: "'iss' must be an Integer").
//                    The numeric App ID is on the App's settings page
//                    (Developer settings -> GitHub Apps -> App ID). A
//                    non-numeric value is accepted only on GitHub.com.
//   APP_PRIVATE_KEY  the GitHub App private key (PEM)
//   REPO             owner/repo (github.repository)
//   GITHUB_OUTPUT    file the runner reads step outputs from
//
// On success it masks the token and exports it as the step output `token`.

import crypto from "node:crypto";
import fs from "node:fs";
import https from "node:https";
import { URL } from "node:url";

// Print a warning and exit SUCCESSFULLY without a token. The caller falls back
// to GITHUB_TOKEN, so the release is never blocked by this optional step.
function fallback(message) {
  console.log(`::warning::App token skipped: ${message}`);
  console.log("Falling back to GITHUB_TOKEN.");
  process.exit(0);
}

const apiUrl = process.env.GH_API_URL;
const appId = (process.env.APP_ID || "").trim();
const privateKey = process.env.APP_PRIVATE_KEY;
const repo = process.env.REPO;
const outFile = process.env.GITHUB_OUTPUT;

if (!apiUrl || !appId || !privateKey || !repo || !outFile) {
  fallback(
    "missing required env (GH_API_URL, APP_ID, APP_PRIVATE_KEY, REPO, " +
      "GITHUB_OUTPUT).",
  );
}

const [owner, name] = repo.split("/");
if (!owner || !name) {
  fallback(`REPO must be in 'owner/repo' form, got '${repo}'.`);
}

let apiHost;
try {
  apiHost = new URL(apiUrl).hostname;
} catch {
  fallback(`GH_API_URL is not a valid URL: '${apiUrl}'.`);
}
const isGitHubDotCom = /(^|\.)api\.github\.com$/i.test(apiHost);
const isNumericId = /^\d+$/.test(appId);

// On GitHub Enterprise Server the JWT issuer MUST be the numeric App ID. Catch a
// client id (or any non-numeric value) up front with an actionable message
// instead of letting the API return a cryptic 401. A numeric id is emitted as a
// JSON number; a client id is allowed only on GitHub.com (kept as a string).
if (!isNumericId && !isGitHubDotCom) {
  fallback(
    `RELEASE_PLEASE_APP_ID must be the App's NUMERIC App ID on GitHub ` +
      `Enterprise Server, but got "${appId}", which looks like a client id. ` +
      `Use the numeric App ID from the App's settings page (Developer ` +
      `settings -> GitHub Apps -> App ID).`,
  );
}
const issuer = isNumericId ? Number(appId) : appId;

const base64url = (input) =>
  Buffer.from(input)
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

function buildJwt() {
  const now = Math.floor(Date.now() / 1000);
  const header = base64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  // Backdate 60s for clock skew; 9-minute lifetime (GitHub's max is 10).
  const payload = base64url(
    JSON.stringify({ iat: now - 60, exp: now + 540, iss: issuer }),
  );
  const signingInput = `${header}.${payload}`;
  const signature = crypto
    .createSign("RSA-SHA256")
    .update(signingInput)
    .sign(privateKey)
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
  return `${signingInput}.${signature}`;
}

function request(method, urlStr, token, body) {
  return new Promise((resolve, reject) => {
    const url = new URL(urlStr);
    const payload = body ? JSON.stringify(body) : null;
    const headers = {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "mockcmms-release-please",
      "X-GitHub-Api-Version": "2022-11-28",
    };
    if (payload) {
      headers["Content-Type"] = "application/json";
      headers["Content-Length"] = Buffer.byteLength(payload);
    }
    const req = https.request(
      {
        method,
        hostname: url.hostname,
        port: url.port || 443,
        path: url.pathname + url.search,
        headers,
      },
      (res) => {
        let chunks = "";
        res.on("data", (chunk) => {
          chunks += chunk;
        });
        res.on("end", () => {
          const status = res.statusCode || 0;
          if (status < 200 || status >= 300) {
            reject(new Error(`${method} ${url.pathname} -> ${status}: ${chunks}`));
            return;
          }
          try {
            resolve(chunks ? JSON.parse(chunks) : {});
          } catch (e) {
            reject(new Error(`Invalid JSON from ${url.pathname}: ${e.message}`));
          }
        });
      },
    );
    req.on("error", reject);
    if (payload) {
      req.write(payload);
    }
    req.end();
  });
}

async function main() {
  const jwt = buildJwt();

  const installation = await request(
    "GET",
    `${apiUrl}/repos/${owner}/${name}/installation`,
    jwt,
  );
  if (!installation.id) {
    fallback("could not resolve a GitHub App installation for this repository.");
  }

  const tokenResponse = await request(
    "POST",
    `${apiUrl}/app/installations/${installation.id}/access_tokens`,
    jwt,
    {},
  );
  const token = tokenResponse.token;
  if (!token) {
    fallback("installation access-token response did not include a token.");
  }

  // Mask before the value can appear anywhere in logs, then export it.
  console.log(`::add-mask::${token}`);
  fs.appendFileSync(outFile, `token=${token}\n`);
  console.log("Generated GitHub App installation token.");
}

main().catch((error) => fallback(error.message));
