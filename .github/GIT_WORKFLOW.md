# Professional Git Workflow Guide

This document outlines the standard process for contributing to this project.
Following these steps ensures the `main` branch remains stable and all changes
are properly managed.

---

> **⚠️ CRITICAL RULE: PUSH FIRST, THEN OPEN THE PR**
>
> `gh pr create` does **not** reliably push your branch. When a branch has no
> upstream yet, `gh` only offers to push through an **interactive prompt** — which
> an AI agent or CI job (non-interactive) cannot answer — and passing `--head`
> **disables pushing entirely**. So running `gh pr create` on an unpushed branch
> fails (`pull request create failed ... No commits between main and <branch>`),
> forcing the wasteful retry loop: _create → fail → push → create again_.
>
> **Always check tracking first, then act:**
>
> - **New branch (no upstream):** run `git push -u origin HEAD` **first**, then
>   `gh pr create ...`.
> - **Tracked branch** (you see `[origin/...]` in `git branch -vv`): run
>   `git push`, then `gh pr create` only if no PR exists yet.
>
> **Why two steps?** The earlier "never `git push -u`" rule existed only to
> prevent **orphan branches** (a branch pushed with no PR). The robust fix is not
> to avoid pushing — it is to **always open the PR immediately after pushing a new
> branch**, so the branch is never left without review.

## 1. Initial Setup (First Time on a New Machine)

If you are starting on a new computer or don't have the project locally, you
need to clone it from GitHub.

```sh
# Clone the repository from GitHub to your local machine
git clone https://github.com/KirilMT/mockCMMS mockCMMS

# Navigate into the newly created project directory
cd mockCMMS
```

---

## 2. Starting New Work (Creating a Feature Branch)

Before starting any new feature, bugfix, or improvement, always create a new
branch from an up-to-date `main`.

**Step 2.1: Sync Your Local `main` Branch**

Make sure your local `main` branch has the latest changes from the remote
repository.

```sh
# Switch to the main branch
git checkout main

# Pull the latest changes from the remote `main`
git pull origin main
```

**Step 2.2: Create or Claim a GitHub Issue (Issue-First Rule)**

Every task must trace to a GitHub Issue — **before you write any code**:

1. Search [existing issues](https://github.tesla.com/mntc-biw/mockCMMS/issues) for a match.
2. If none exists, create one with a clear title, `enhancement` (or `bug`) + `priority:*` + `component:*` labels, and add it to the [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1) board with **Status → In Progress**.
3. Assign the issue to yourself.

See `AGENTS.md` → "Issue-First Workflow" for the full policy (including when **not** to create an issue).

**Step 2.3: Create Your New Branch**

Create a branch that includes the issue number (e.g., `feat/issue-42-add-user-profiles`,
`fix/issue-17-login-bug`). Other patterns (`feat/42-add-user-profiles`) are acceptable as long
as the issue number is present.

```sh
# Create a new branch and switch to it in one command
# Replace with your branch name (must include the issue number)
git checkout -b feat/issue-42-add-user-profiles
```

---

## 3. During Development (Committing and Pushing)

Now you are on your new branch and can work safely without affecting `main`.

**Step 3.1: The 5-Step Quality Loop (Iterative Process)**
Before you commit, apply this loop to every file you touch:

1. **Check:** Run linters `ruff check src/`.
2. **Format:** Run formatters `black src/`.
3. **Test:** Run `pytest` to ensure no regressions.
4. **Audit:** Self-review logic and complexity.
5. **Commit:** Only when 1-4 pass.

_Tip: `python scripts/validate_code.py --quick` does 1-3 for you while honoring your `.env` settings!_

**Step 3.2: Do Your Work and Commit Changes**

Make your code changes, then commit them with clear, descriptive messages. You
can make as many commits as you need.

```sh
# Stage your changed files for the commit
git add .

# Commit the staged files with a Conventional Commits message
# Include Closes #<N> in the body so the issue auto-closes when the PR merges
git commit -m "feat(scope): add a clear and concise description

Closes #42"
```

**Step 3.3: Keep Your Branch Updated**

To prevent merge conflicts and ensure your feature branch has the latest changes
from `main`, you should sync it regularly. This is especially important before
creating a pull request.

```sh
# Switch to the main branch and pull the latest changes
git checkout main
git pull origin main

# Switch back to your feature branch
git checkout new-feature-name

# Merge the latest main into your feature branch
git merge main

# If there are any conflicts, resolve them now, then commit the merge.
```

**Step 3.4: Verify Tracking Status Before Pushing**

It is **critical** to check whether your branch is already linked to a remote branch.

1. **Check tracking status** (either command works; the first is script-friendly
   for AI agents / CI):

   ```sh
   # Prints the upstream (e.g. origin/feature-branch) or errors with
   # "no upstream configured for branch ..." when the branch is untracked.
   git rev-parse --abbrev-ref --symbolic-full-name @{u}

   # Human-readable alternative — look for the [origin/...] marker.
   git branch -vv
   ```

   **How to interpret the output:**
   - **Tracked (already on the remote):** the upstream prints, or you see the
     remote branch in brackets.
     _Example:_ `* feature-branch  1234567 [origin/feature-branch] Commit message`
   - **Untracked (not on the remote yet):** the command errors with
     "no upstream configured", or you see **NO** `[origin/...]` reference.
     _Example:_ `* feature-branch  1234567 Commit message`

2. **Decision Tree:**

   | Branch Status                     | Action Required                                            |
   | --------------------------------- | ---------------------------------------------------------- |
   | **Untracked** (no `[origin/...]`) | `git push -u origin HEAD` **first**, _then_ `gh pr create` |
   | **Tracked** (has `[origin/...]`)  | `git push`, _then_ `gh pr create` only if no PR exists yet |

**Step 3.5: Push to GitHub**

**Option A: New Branch (Untracked) → Push first, then create the PR**

`gh pr create` will **not** push an unpushed branch non-interactively, so push it
yourself first, then open the PR:

```sh
# 1. Push the new branch and set its upstream to origin.
git push -u origin HEAD

# 2. Open the PR (the branch now exists on the remote).
# ⚠️ Ensure the PR Title strictly follows Conventional Commits! Do NOT use --fill.
gh pr create --base main --head <your-branch-name> --title "feat(scope): your descriptive title" --body "Your detailed PR body"

# Or create as draft if not ready for review
gh pr create --base main --head <your-branch-name> --title "feat(scope): your descriptive title" --body "Your detailed PR body" --draft
```

> 💡 With more than one remote configured, always be explicit:
> `git push -u origin HEAD` (push) and `gh pr create --repo <owner>/<repo> ...`
> (PR target).

**Option B: Existing Branch (Tracked) → Push Updates**

If your branch is already tracked (you see `[origin/...]`):

```sh
# Simply push your new commits
git push
```

---

## 4. Versioning and Documentation

This project follows Semantic Versioning (SemVer). Versioning and changelog
generation are **fully automated** by Google Release Please based on your
Conventional Commit messages — you do not manually bump versions or edit
`CHANGELOG.md` in your feature branches.

**Version Format:** `MAJOR.MINOR.PATCH` (e.g., `1.1.0`)

- **MAJOR (`1.x.x`):** Incremented for incompatible API changes.
- **MINOR (`x.1.x`):** Incremented for new, backward-compatible features.
- **PATCH (`x.x.1`):** Incremented for backward-compatible bug fixes.

### Automated Releases (Google Release Please)

Releases and changelog generation are fully automated by **Google Release Please**:

1. Merge your changes (with Conventional Commits) to `main` via a pull request.
2. The Release Please action runs automatically and opens a **Release PR**.
3. This automated PR contains the updated `CHANGELOG.md` and version bumps for all relevant files (e.g., `pyproject.toml`, `README.md`).
4. Review the Release PR. When you are ready to cut the actual release, simply **merge the Release PR**.
5. Upon merging, the action automatically creates the git tag and the GitHub Release on the repository.

You do **not** need to manually edit `CHANGELOG.md` or version numbers in your feature branches. Release Please assumes control of the versioning based entirely on your commit messages.

### Why a Two-PR Workflow?

It may seem counter-intuitive to merge your code in one PR, and then have to merge a _second_ "Release PR" to actually publish it. But **this is an industry standard** (used by Google, Node.js, and many others) for several reasons:

1. **Batching:** Instead of releasing `1.1.1`, `1.1.2`, and `1.2.0` on the same day every time a developer merges code, Release Please accumulates all features/fixes into a single running "Release PR."
2. **Review:** The Release PR gives the maintainer a chance to read and review the auto-generated `CHANGELOG.md` _before_ the changelog logic is permanently locked into a Git tag or GitHub Release.
3. **Decoupling Deployment:** Developers can safely merge code to `main` instantly, without throwing the entire project into a live production release loop. Maintainers can release whenever they feel the batch of features is ready by merging the bot's PR.

---

## 5. Finishing Your Work (Pull Request)

If you haven't created a Pull Request yet (e.g., you were working on an existing branch), create one now.

**Step 5.1: Create Pull Request via CLI (Recommended)**

```sh
# Ensure the branch is on the remote first (no-op if already pushed).
git push -u origin HEAD

# Create the PR if not already done
# ⚠️ Ensure the PR Title strictly follows Conventional Commits! Do NOT use --fill.
gh pr create --base main --head <your-branch-name> --title "feat(scope): your descriptive title" --body "Your detailed PR body"
```

**Step 5.2: Mark as Ready (If Draft)**

If you created a Draft PR in Step 3.5, mark it as ready for review:

```sh
gh pr ready
```

---

## 6. Code Review & Merging

**Step 6.1: Automated Checks (CI/CD)**

This repository uses **Branch Protection Rules** to ensure quality.

- **Status Checks:** All GitHub Actions (tests, linting) **must pass** before merging.
- **Merge Blocked:** If checks fail, the "Merge" button will be disabled.
- **Fixing Failures:** If checks fail, fix the code locally, commit, and push again. The PR will update and re-run checks automatically.

**Step 6.2: Review Process**

1. **Request Review:** Assign reviewers to your PR.
2. **Address Feedback:** Make changes based on comments.
3. **Approval:** Wait for approval from code owners.

**Step 6.3: Merge**

Once approved and checks pass:

1. Click **"Merge pull request"**.
2. Confirm the merge.

---

## 7. Handling Work-in-Progress (Creating a Draft Pull Request)

If your work is not yet finished but you want to get feedback, or simply want to
see your changes on GitHub, you should create a **Draft Pull Request**. This
signals to others that the work is still in progress.

**Why Use a Draft Pull Request?**

- **Clear Communication:** It makes it obvious that the code is not ready for a
  final review or merging.
- **Early Feedback:** You can ask for feedback on your approach before you are
  too far into the work.
- **Track Your Work:** It provides a clear link between your branch and the
  issue you are working on (e.g., issue #33).

**Step 7.1: How to Create a Draft Pull Request**

1. Follow the same steps as opening a regular pull request (Step 5.1).
2. On the "Open a pull request" screen, instead of clicking the "Create pull
   request" button, click the dropdown arrow next to it.
3. Select **"Create draft pull request"** from the dropdown menu.
4. In the title or description, it's a good practice to add "WIP:" (Work in
   Progress) and link the issue you are working on (e.g., `Fixes #33`).

**Step 7.2: How to Continue Working on a Draft PR**

1. Continue to make commits to your local branch as usual
   (`git commit -m "..."`).
2. When you are ready to update the draft PR on GitHub, simply push your
   changes:
   ```sh
   git push
   ```
3. Your new commits will be automatically added to the draft pull request.

**Step 7.3: Marking the PR as Ready for Review**

Once you have finished your work and the draft PR is ready for a final review,
you can convert it to a regular pull request.

1. Go to the pull request page on GitHub.
2. Click the **"Ready for review"** button.

This will change the status of the PR and notify reviewers that it is ready to
be merged.

---

## 8. Cleaning Up After Merging

After your PR is merged, the final step is to clean up your local and remote
branches.

**Step 8.1: Delete the Remote Branch**

After merging on GitHub, a **"Delete branch"** button will appear. Click it to
delete the remote feature branch. This keeps the repository clean.

**Step 8.2: Update Your Local Repository**

Now, update your local `main` branch with the changes you just merged on
GitHub.

```sh
# Switch back to your local main branch
git checkout main

# Pull the latest changes from the remote (which includes your merged PR)
git pull origin main
```

**Step 8.3: Prune Stale Remote Branches**

Your local repository might still be tracking the remote branch you just
deleted. Run the following command to clean up these stale branches.

```sh
# Fetch the latest remote state and remove any remote-tracking branches that no longer exist
git fetch --prune
```

**Step 8.4: Delete Your Local Branch**

Finally, delete the local feature branch as it is no longer needed.

```sh
# Delete the local branch
git branch -d new-feature-name
```

This completes the workflow. You are now ready to start on the next task by
creating a new branch from your up-to-date `main`.

---

## Commit Message Enforcement & Template

All commits must use the Conventional Commits format. This is enforced by a `commit-msg` hook and a `.gitmessage` template, both set up automatically by the dev setup script (`scripts/setup-dev.ps1` on Windows, `scripts/setup-dev.sh` on Linux/macOS).

### Supported Commit Types

The following commit types are supported for release automation and changelog generation:

- feat, fix, chore, refactor, perf, remove, revert, docs, test, style, build, ci

Use only these types in your commit messages for releases.

### Format Example

```
feat(module): add new feature

Detailed body describing the change.
```

See `.github/CONTRIBUTING.md` for the full commit message structure and release process.

_Updated June 9, 2026_
