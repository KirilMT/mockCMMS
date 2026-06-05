// Self-contained GitHub App installation-token generator.
//
// Replaces actions/create-github-app-token, which lives on GitHub.com and
// cannot be resolved on this GitHub Enterprise Server (its mere presence in a
// workflow — even in a skipped step — fails job setup at "Prepare all required
// actions"). This uses ONLY Node built-ins (crypto + https), so it needs no
// external action and no npm packages: it mints an RS256 App JWT, resolves the
// installation for this repository, and exchanges the JWT for an installation
// access token — exactly what the action does internally.
//
// Required environment:
//   GH_API_URL       e.g. https://github.example.com/api/v3 (github.api_url)
//   APP_ID           the GitHub App JWT issuer. On GitHub Enterprise Server the
//                    issuer claim MUST be the App's NUMERIC App ID; a client id
//                    is rejected ("'iss' must be an Integer"). A non-numeric
//                    value (e.g. a github.com client id) is sent as-is so the
//                    script also works on GitHub.com.
//   APP_PRIVATE_KEY  the GitHub App private key (PEM)
//   REPO             owner/repo (github.repository)
//   GITHUB_OUTPUT    file the runner reads step outputs from
//
// On success it masks the token and exports it as the step output `token`.

import crypto from "node:crypto";
import fs from "node:fs";
import https from "node:https";
import { URL } from "node:url";

function fail(message) {
  console.error(`::error::${message}`);
  process.exit(1);
}

const apiUrl = process.env.GH_API_URL;
const appId = process.env.APP_ID;
const privateKey = process.env.APP_PRIVATE_KEY;
const repo = process.env.REPO;
const outFile = process.env.GITHUB_OUTPUT;

if (!apiUrl || !appId || !privateKey || !repo || !outFile) {
  fail(
    "Missing required env (GH_API_URL, APP_ID, APP_PRIVATE_KEY, REPO, " +
      "GITHUB_OUTPUT).",
  );
}

// GitHub Enterprise Server requires an integer issuer; a purely numeric App ID
// is emitted as a JSON number. Any other value (e.g. a github.com client id) is
// kept as a string so the same script works on GitHub.com too.
const issuer = /^\d+$/.test(appId.trim()) ? Number(appId.trim()) : appId;

const [owner, name] = repo.split("/");
if (!owner || !name) {
  fail(`REPO must be in 'owner/repo' form, got '${repo}'.`);
}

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
    fail("Could not resolve a GitHub App installation for this repository.");
  }

  const tokenResponse = await request(
    "POST",
    `${apiUrl}/app/installations/${installation.id}/access_tokens`,
    jwt,
    {},
  );
  const token = tokenResponse.token;
  if (!token) {
    fail("Installation access-token response did not include a token.");
  }

  // Mask before the value can appear anywhere in logs, then export it.
  console.log(`::add-mask::${token}`);
  fs.appendFileSync(outFile, `token=${token}\n`);
  console.log("Generated GitHub App installation token.");
}

main().catch((error) => fail(error.message));
