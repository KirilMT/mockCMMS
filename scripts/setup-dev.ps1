# setup-dev.ps1 - Development Environment Setup
# Calls setup.ps1 for production setup, then adds dev-specific tools

# Ensure we are in the project root
$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Definition
$projectRoot = Split-Path -Parent $scriptPath
Set-Location $projectRoot

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "   mockCMMS Development Setup" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan

# Error counter for final summary
$script:ErrorCount = 0

# ============================================================================
# STEP 1: RUN PRODUCTION SETUP
# ============================================================================
Write-Host "========================================" -ForegroundColor Magenta
Write-Host "   PRODUCTION SETUP" -ForegroundColor Magenta
Write-Host "========================================`n" -ForegroundColor Magenta

$setupScript = Join-Path $scriptPath "setup.ps1"
if (-not (Test-Path $setupScript)) {
    Write-Error "setup.ps1 not found at: $setupScript"
    exit 1
}

Write-Host "Running production setup (setup.ps1)...`n" -ForegroundColor Yellow

# Execute setup.ps1 with CalledFromDev parameter to suppress header/footer
& $setupScript -CalledFromDev
$productionExitCode = $LASTEXITCODE

if ($productionExitCode -ne 0) {
    Write-Error "`nProduction setup failed. Cannot continue with development setup."
    exit $productionExitCode
}

Write-Host "`n" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host "   Production Setup Complete" -ForegroundColor Green
Write-Host "========================================`n" -ForegroundColor Green

# ============================================================================
# STEP 2: DEVELOPMENT TOOLS SETUP
# ============================================================================
Write-Host "========================================" -ForegroundColor Magenta
Write-Host "   DEVELOPMENT TOOLS SETUP" -ForegroundColor Magenta
Write-Host "========================================`n" -ForegroundColor Magenta

function Get-SetupDevCollabVsixReleaseTag {
    <#
    .SYNOPSIS
        Derives the collab VSIX GitHub release tag from the collab-runtime pin in requirements-dev.txt.
    #>
    $reqFile = 'requirements-dev.txt'
    if (-not (Test-Path $reqFile)) {
        throw "requirements-dev.txt not found; cannot derive collab VSIX release tag."
    }
    $match = Select-String -Path $reqFile -Pattern '^\s*collab-runtime==([^\s#]+)' | Select-Object -First 1
    if (-not $match) {
        throw "collab-runtime pin not found in requirements-dev.txt; cannot derive VSIX release tag."
    }
    return "v$($match.Matches[0].Groups[1].Value.Trim())"
}

# Function to refresh environment variables without restart
function Refresh-EnvPath {
    Write-Host "   Refreshing environment variables..." -ForegroundColor Gray
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
}

# Step 1: Check for Node.js (only dev requirement)
Write-Host "[Dev Step 1/6] Checking Node.js..." -ForegroundColor Yellow

# Step 1.1: Check for Node.js
function Check-Node {
    # First, check if npm command works
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        $v = npm --version 2>&1
        if ($v -match "(\d+)\.(\d+)") {
            Write-Host "   Found: " -NoNewline -ForegroundColor White
            Write-Host "npm $v" -NoNewline -ForegroundColor White
            Write-Host " OK" -ForegroundColor Green
            return $true
        }
    }

    # Check if Node.js is installed in common locations
    $nodeLocations = @(
        "${env:ProgramFiles}\nodejs",
        "${env:ProgramFiles(x86)}\nodejs",
        "${env:LOCALAPPDATA}\Programs\nodejs",
        "C:\Program Files\nodejs",
        "C:\Program Files (x86)\nodejs"
    )

    $nodeFound = $false
    foreach ($location in $nodeLocations) {
        if (Test-Path "$location\node.exe") {
            Write-Host "   Found Node.js at: $location" -ForegroundColor Yellow

            # Add to current session PATH if not already there
            if ($env:Path -notlike "*$location*") {
                $env:Path = "$location;$env:Path"
            }

            # Add to system PATH permanently
            try {
                $currentPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
                if ($currentPath -notlike "*$location*") {
                    $newPath = "$location;$currentPath"
                    [System.Environment]::SetEnvironmentVariable("Path", $newPath, "User")
                    Write-Host "   Added to system PATH " -NoNewline -ForegroundColor White
                    Write-Host "OK" -ForegroundColor Green
                }
                else {
                    Write-Host "   Already in system PATH " -NoNewline -ForegroundColor White
                    Write-Host "OK" -ForegroundColor Green
                }
            }
            catch {
                Write-Warning "   Could not add to system PATH (may require admin rights). Added to current session only."
            }

            $nodeFound = $true
            break
        }
    }

    # Re-check if npm works now
    if ($nodeFound) {
        if (Get-Command npm -ErrorAction SilentlyContinue) {
            $v = npm --version 2>&1
            if ($v -match "(\d+)\.(\d+)") {
                Write-Host "   Version: " -NoNewline -ForegroundColor White
                Write-Host "npm $v" -ForegroundColor Green
                return $true
            }
        }
    }

    return $false
}

if (-not (Check-Node)) {
    Write-Warning "   Node.js/npm not found. Attempting automatic installation via winget..."

    if (Get-Command winget -ErrorAction SilentlyContinue) {
        try {
            # Try multiple possible Node.js package IDs
            $nodeIds = @("OpenJS.NodeJS", "OpenJS.NodeJS.LTS")
            $installed = $false

            foreach ($id in $nodeIds) {
                Write-Host "   Trying package ID: $id..." -ForegroundColor Gray

                # Start installation process
                $startTime = Get-Date
                $process = Start-Process -FilePath "winget" -ArgumentList "install -e --id $id --silent --accept-package-agreements --accept-source-agreements" -NoNewWindow -PassThru -Wait
                $duration = (Get-Date) - $startTime

                if ($process.ExitCode -eq 0) {
                    Write-Host "   Node.js installed successfully (took $([int]$duration.TotalSeconds) seconds)" -ForegroundColor Green
                    $installed = $true
                    break
                }
            }

            if ($installed) {
                Refresh-EnvPath

                # Re-check
                if (-not (Check-Node)) {
                    Write-Warning "   Node.js installed but not found in PATH."
                    Write-Host "   Please restart your terminal and run this script again." -ForegroundColor Yellow
                    exit 1
                }
            }
            else {
                Write-Warning "   Automatic installation via winget failed."
                Write-Host ""
                Write-Host "   Please install Node.js manually:" -ForegroundColor Yellow
                Write-Host "   1. Download from: https://nodejs.org/" -ForegroundColor White
                Write-Host "   2. Run installer (npm is included)" -ForegroundColor White
                Write-Host "   3. Restart terminal and run this script again" -ForegroundColor White
                exit 1
            }
        }
        catch {
            Write-Warning "   Automatic installation failed: $_"
            Write-Host "   Please install Node.js manually from https://nodejs.org" -ForegroundColor Yellow
            exit 1
        }
    }
    else {
        Write-Error "   Node.js not found and winget not available."
        Write-Host "   Please install Node.js manually from https://nodejs.org" -ForegroundColor Yellow
        exit 1
    }
}

# Step 2: GitHub CLI (gh) - install AND authenticate.
# gh is a hard dependency for developers and AI agents (PRs, issues, project
# board, CI inspection), so this step is fully automated and self-healing:
#   1. Install robustly  (winget -> direct MSI download fallback).
#   2. Make 'gh' usable in THIS session (no terminal restart required).
#   3. Authenticate every host this repo uses (github.tesla.com + github.com),
#      derived from the git remotes so it adapts automatically.
#      - Non-interactive (AI agent / CI): use a token from env or .env.
#      - Interactive (developer): launch the browser login flow (popup).
#   4. Wire git to use gh credentials via 'gh auth setup-git'.
Write-Host "`n[Dev Step 2/6] Setting up GitHub CLI (gh) - install + auth..." -ForegroundColor Yellow

# Common per-machine and per-user install locations for gh.exe.
$ghKnownPaths = @(
    "C:\Program Files\GitHub CLI\gh.exe",
    "C:\Program Files (x86)\GitHub CLI\gh.exe",
    "$env:LOCALAPPDATA\Programs\GitHub CLI\gh.exe"
)

function Add-DirToPath {
    # Add a directory to the current session PATH and persist it to the user
    # PATH so future shells see it too. Idempotent and non-fatal.
    param([Parameter(Mandatory = $true)][string]$Dir)
    if ([string]::IsNullOrWhiteSpace($Dir)) { return }
    if ($env:Path -notlike "*$Dir*") { $env:Path = "$Dir;$env:Path" }
    try {
        $userPath = [System.Environment]::GetEnvironmentVariable("Path", "User")
        if ($userPath -notlike "*$Dir*") {
            [System.Environment]::SetEnvironmentVariable("Path", "$Dir;$userPath", "User")
        }
    }
    catch {
        Write-Warning "   Could not persist '$Dir' to user PATH (added to current session only)."
    }
}

function Resolve-GhExe {
    # Return a usable path to gh.exe (and fix PATH if found in a known location),
    # or $null when gh is not installed.
    $cmd = Get-Command gh -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in $ghKnownPaths) {
        if (Test-Path $p) {
            Add-DirToPath (Split-Path -Parent $p)
            return $p
        }
    }
    return $null
}

function Install-GitHubCli {
    # Install gh via winget, falling back to a direct MSI download from the
    # official cli/cli GitHub release when winget is missing or fails. Returns
    # the gh path on success, otherwise $null.
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "   Installing via winget (GitHub.cli)..." -ForegroundColor Gray
        $startTime = Get-Date
        $proc = Start-Process -FilePath "winget" -ArgumentList "install -e --id GitHub.cli --silent --accept-package-agreements --accept-source-agreements" -NoNewWindow -PassThru -Wait
        $duration = (Get-Date) - $startTime
        if ($proc.ExitCode -eq 0) {
            Write-Host "   gh installed via winget (took $([int]$duration.TotalSeconds)s)" -ForegroundColor Green
            Refresh-EnvPath
            $gh = Resolve-GhExe
            if ($gh) { return $gh }
        }
        Write-Warning "   winget install unavailable/failed (exit $($proc.ExitCode)); trying direct MSI download..."
    }
    else {
        Write-Warning "   winget not available; trying direct MSI download..."
    }

    try {
        Write-Host "   Fetching latest gh release (MSI) from GitHub..." -ForegroundColor Gray
        $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/cli/cli/releases/latest" `
            -Headers @{ "User-Agent" = "mockCMMS-setup-dev" } -ErrorAction Stop
        $arch = if ([Environment]::Is64BitOperatingSystem) { "amd64" } else { "386" }
        $asset = $rel.assets | Where-Object { $_.name -like "*windows_$arch.msi" } | Select-Object -First 1
        if (-not $asset) { $asset = $rel.assets | Where-Object { $_.name -like "*windows*.msi" } | Select-Object -First 1 }
        if (-not $asset) {
            Write-Warning "   No Windows MSI asset found on latest gh release."
            return $null
        }
        $msi = Join-Path $env:TEMP $asset.name
        Write-Host "   Downloading $($asset.name) ($($rel.tag_name))..." -ForegroundColor Gray
        Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $msi `
            -Headers @{ "User-Agent" = "mockCMMS-setup-dev" } -ErrorAction Stop
        Write-Host "   Installing $($asset.name) (msiexec, silent)..." -ForegroundColor Gray
        $mp = Start-Process -FilePath "msiexec.exe" -ArgumentList "/i `"$msi`" /quiet /norestart" -NoNewWindow -PassThru -Wait
        Remove-Item $msi -Force -ErrorAction SilentlyContinue
        if ($mp.ExitCode -eq 0) {
            Refresh-EnvPath
            return (Resolve-GhExe)
        }
        Write-Warning "   msiexec returned exit code $($mp.ExitCode)."
    }
    catch {
        Write-Warning "   MSI fallback failed: $_"
    }
    return $null
}

function Get-SetupDevGitHubHosts {
    # Derive the set of GitHub hosts this repo talks to from its git remotes
    # (e.g. github.tesla.com from 'origin', github.com from a fork remote), so
    # auth adapts automatically instead of hardcoding a single host. Falls back
    # to github.com when no remotes are configured.
    $list = New-Object System.Collections.Generic.List[string]
    foreach ($line in @(git remote -v 2>$null)) {
        $h = $null
        if ($line -match 'https?://(?:[^@/]+@)?([^/:]+)') { $h = $Matches[1] }
        elseif ($line -match '@([^:/]+):') { $h = $Matches[1] }
        if ($h -and -not $list.Contains($h)) { $list.Add($h) }
    }
    if ($list.Count -eq 0) { $list.Add("github.com") }
    return $list
}

function Get-SetupDevGhToken {
    # Resolve a non-interactive auth token for a host from environment variables
    # first, then the project's .env. github.com uses GH_TOKEN/GITHUB_TOKEN;
    # enterprise hosts use GH_ENTERPRISE_TOKEN/GITHUB_ENTERPRISE_TOKEN (gh's own
    # conventions). Returns $null when none is configured.
    param([Parameter(Mandatory = $true)][string]$GitHubHost)
    $candidates = if ($GitHubHost -ieq "github.com") {
        @("GH_TOKEN", "GITHUB_TOKEN")
    }
    else {
        @("GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
    }
    foreach ($name in $candidates) {
        $val = [System.Environment]::GetEnvironmentVariable($name)
        if ($val -and $val.Trim() -ne "") { return $val.Trim() }
    }
    $envPath = Join-Path $projectRoot ".env"
    if (Test-Path $envPath) {
        foreach ($name in $candidates) {
            $pattern = '^\s*' + [regex]::Escape($name) + '\s*=\s*(.*)$'
            foreach ($line in (Get-Content $envPath)) {
                if ($line -match $pattern) {
                    $v = $Matches[1].Trim().Trim('"').Trim("'")
                    if ($v -ne "") { return $v }
                }
            }
        }
    }
    return $null
}

function Test-SetupDevInteractive {
    # True only when a human is driving the shell. AI agents (CURSOR_AGENT) and
    # CI must never trigger the blocking browser flow, so they are treated as
    # non-interactive and rely on a token instead.
    if ($env:CI -eq "true" -or $env:CI -eq "1") { return $false }
    if ($env:GITHUB_ACTIONS -eq "true") { return $false }
    if ($null -ne $env:CURSOR_AGENT -and $env:CURSOR_AGENT -ne "") { return $false }
    try { return [Environment]::UserInteractive } catch { return $false }
}

function Invoke-SetupDevGhAuth {
    # Ensure gh is authenticated to a single host and that git is wired to use
    # gh credentials. Returns $true when the host ends up authenticated.
    param(
        [Parameter(Mandatory = $true)][string]$GhExe,
        [Parameter(Mandatory = $true)][string]$GitHubHost
    )

    & $GhExe auth status --hostname $GitHubHost 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "   Already authenticated to " -NoNewline -ForegroundColor White
        Write-Host "$GitHubHost" -NoNewline -ForegroundColor Magenta
        Write-Host " OK" -ForegroundColor Green
        & $GhExe auth setup-git --hostname $GitHubHost 2>&1 | Out-Null
        return $true
    }

    # Non-interactive path: token from env/.env (AI agents, CI, headless).
    $token = Get-SetupDevGhToken -GitHubHost $GitHubHost
    if ($token) {
        Write-Host "   Authenticating to $GitHubHost via token (non-interactive)..." -ForegroundColor Gray
        $token | & $GhExe auth login --hostname $GitHubHost --git-protocol https --with-token 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            & $GhExe auth setup-git --hostname $GitHubHost 2>&1 | Out-Null
            Write-Host "   Authenticated to " -NoNewline -ForegroundColor White
            Write-Host "$GitHubHost" -NoNewline -ForegroundColor Magenta
            Write-Host " OK (token)" -ForegroundColor Green
            return $true
        }
        Write-Warning "   Token login failed for $GitHubHost (token invalid or missing scopes)."
    }

    # Interactive path: developer at a real console -> browser login popup.
    if (Test-SetupDevInteractive) {
        Write-Host "   Launching browser login for " -NoNewline -ForegroundColor White
        Write-Host "$GitHubHost" -ForegroundColor Magenta
        Write-Host "   A one-time code will be shown - follow the prompts to finish." -ForegroundColor Gray
        & $GhExe auth login --hostname $GitHubHost --git-protocol https --web --scopes "repo,read:org,workflow,gist,project"
        & $GhExe auth status --hostname $GitHubHost 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            & $GhExe auth setup-git --hostname $GitHubHost 2>&1 | Out-Null
            Write-Host "   Authenticated to " -NoNewline -ForegroundColor White
            Write-Host "$GitHubHost" -NoNewline -ForegroundColor Magenta
            Write-Host " OK" -ForegroundColor Green
            return $true
        }
        Write-Warning "   Interactive login did not complete for $GitHubHost."
        return $false
    }

    # Non-interactive with no token: do NOT hang. Report exactly how to fix it.
    Write-Warning "   Not authenticated to $GitHubHost and running non-interactively."
    Write-Host "   To enable gh for this host, either:" -ForegroundColor Yellow
    Write-Host "     - Run interactively: gh auth login --hostname $GitHubHost --web" -ForegroundColor Gray
    if ($GitHubHost -ieq "github.com") {
        Write-Host "     - Or set GH_TOKEN / GITHUB_TOKEN (env or .env) and re-run setup-dev." -ForegroundColor Gray
    }
    else {
        Write-Host "     - Or set GH_ENTERPRISE_TOKEN (env or .env) and re-run setup-dev." -ForegroundColor Gray
    }
    return $false
}

# --- Orchestration: install, then authenticate every host the repo uses. -----
$ghExe = Resolve-GhExe
if ($ghExe) {
    $ghVerLine = (& $ghExe --version 2>&1 | Select-Object -First 1)
    Write-Host "   Found: " -NoNewline -ForegroundColor White
    Write-Host "$ghVerLine" -NoNewline -ForegroundColor White
    Write-Host " OK" -ForegroundColor Green
}
else {
    Write-Warning "   GitHub CLI not found. Installing automatically..."
    $ghExe = Install-GitHubCli
}

if (-not $ghExe) {
    Write-Host "   GitHub CLI could not be installed automatically." -ForegroundColor Red
    Write-Host "   Install manually from https://cli.github.com then re-run setup-dev." -ForegroundColor Gray
    $script:ErrorCount++
}
else {
    $ghHosts = Get-SetupDevGitHubHosts
    Write-Host "   Hosts to authenticate: $($ghHosts -join ', ')" -ForegroundColor Gray
    foreach ($h in $ghHosts) {
        if (-not (Invoke-SetupDevGhAuth -GhExe $ghExe -GitHubHost $h)) {
            # Non-fatal: gh is installed and usable; auth can be finished later.
            Write-Host "   (gh is installed; $h auth can be completed later.)" -ForegroundColor Yellow
        }
    }
}

# Step 3: Python Development Tools
Write-Host "`n[Dev Step 3/6] Installing Python development tools..." -ForegroundColor Yellow

# Use correct Windows path (venv already exists from setup.ps1)
$pipPath = ".\.venv\Scripts\pip.exe"
$pythonPath = ".\.venv\Scripts\python.exe"
# Normalize path (ensure relative to repo root)
$pipPath = $pipPath.Replace('..\', '.\')
$pythonPath = $pythonPath.Replace('..\', '.\')

# Ensure pythonw.exe exists in the venv (required to avoid console popups on Windows)
$pythonwPath = ".\.venv\Scripts\pythonw.exe"
if (Test-Path $pythonwPath) {
    Write-Host "   Found: pythonw.exe in venv" -ForegroundColor Green
}
elseif (Test-Path $pythonPath) {
    try {
        Copy-Item -Path $pythonPath -Destination $pythonwPath -Force
        Write-Host "   Created: pythonw.exe in venv (copied from python.exe)" -ForegroundColor Green
    }
    catch {
        Write-Host "   Warning: pythonw.exe not found and could not be created in venv." -ForegroundColor Yellow
        Write-Host "            daemon-start will attempt to fallback to a detached python process." -ForegroundColor Yellow
    }
}
else {
    Write-Host "   Warning: venv python not found; cannot ensure pythonw.exe presence." -ForegroundColor Yellow
}

# Verify pip exists (should exist from production setup)
if (-not (Test-Path $pipPath)) {
    Write-Error "   pip not found at $pipPath"
    Write-Error "   Production setup may have failed. Run setup.ps1 manually."
    exit 1
}


# Install or update dev requirements efficiently
if (Test-Path "requirements-dev.txt") {
    # Pre-check: detect if supabase is already present before installing dev requirements
    $preSupabaseFound = $false
    $preSupabaseVersion = ""
    try {
        $showOut = & $pipPath show supabase 2>&1
        if ($LASTEXITCODE -eq 0 -and $showOut) {
            $preSupabaseFound = $true
            foreach ($l in $showOut -split "`n") {
                if ($l -match "^Version:\s*(.*)") { $preSupabaseVersion = $Matches[1].Trim() }
            }
        }
    }
    catch { }

    Write-Host "   Installing pinned dev dependencies (exact versions) from requirements-dev.txt..." -ForegroundColor White
    # Enforce EXACT pins. A plain `pip install -r` installs OR downgrades each
    # package to its pinned version. Never use `--upgrade`/`--upgrade-strategy`
    # here: that can leave an already-installed NEWER version in place, silently
    # violating the pin (this is exactly how the toolchain drifted, e.g.
    # isort 8.0.1 instead of the pinned 5.13.2, and a newer docformatter that
    # corrupted valid code). Never silence output with `> $null 2>&1`: a partial
    # or failed install must be visible AND fatal, not swallowed.
    & $pipPath install -r requirements-dev.txt
    $devInstallExit = $LASTEXITCODE
    if ($devInstallExit -ne 0) {
        Write-Host ""
        Write-Host "   Dev dependency installation " -NoNewline -ForegroundColor White
        Write-Host "FAILED (pip exit code $devInstallExit)" -ForegroundColor Red
        Write-Error "pip install -r requirements-dev.txt failed. Resolve the error above and re-run setup-dev."
        exit 1
    }
    # Post-check: detect if supabase got installed by the requirements install
    $postSupabaseFound = $false
    $postSupabaseVersion = ""
    try {
        $showOut2 = & $pipPath show supabase 2>&1
        if ($LASTEXITCODE -eq 0 -and $showOut2) {
            $postSupabaseFound = $true
            foreach ($l in $showOut2 -split "`n") {
                if ($l -match "^Version:\s*(.*)") { $postSupabaseVersion = $Matches[1].Trim() }
            }
        }
    }
    catch { $postSupabaseFound = $false; $postSupabaseVersion = "" }

    # If requirements install didn't bring in supabase, attempt an explicit install
    if (-not $preSupabaseFound -and -not $postSupabaseFound) {
        Write-Host "   supabase still not present after requirements install; attempting explicit pip install supabase psutil plyer..." -ForegroundColor Yellow
        $installOutput = & $pipPath install supabase psutil plyer 2>&1
        if ($LASTEXITCODE -eq 0) {
            try {
                $showOut3 = & $pipPath show supabase 2>&1
                if ($LASTEXITCODE -eq 0 -and $showOut3) {
                    $postSupabaseFound = $true
                    foreach ($l in $showOut3 -split "`n") {
                        if ($l -match "^Version:\s*(.*)") { $postSupabaseVersion = $Matches[1].Trim() }
                    }
                }
            }
            catch { $postSupabaseFound = $false; $postSupabaseVersion = "" }
            if ($postSupabaseFound) {
                Write-Host ""
                Write-Host "   Installed: " -NoNewline -ForegroundColor White
                Write-Host "supabase $postSupabaseVersion" -NoNewline -ForegroundColor Magenta
                Write-Host " OK" -ForegroundColor Green
                Write-Host "   supabase installed and import OK (version: $postSupabaseVersion)" -ForegroundColor Green
            }
            else {
                Write-Host "   supabase install attempted but pip show still fails. Install output:" -ForegroundColor Yellow
                Write-Host $installOutput -ForegroundColor Gray
            }
        }
        else {
            Write-Host "   Explicit pip install failed. Pip output:" -ForegroundColor Yellow
            Write-Host $installOutput -ForegroundColor Gray
        }
    }
    elseif (-not $preSupabaseFound -and $postSupabaseFound) {
        Write-Host ""
        Write-Host "   Installed: " -NoNewline -ForegroundColor White
        Write-Host "supabase $postSupabaseVersion" -NoNewline -ForegroundColor Magenta
        Write-Host " OK" -ForegroundColor Green
        Write-Host "   supabase installed and import OK (version: $postSupabaseVersion)" -ForegroundColor Green
    }
    # The pinned install above already `exit 1`s on failure, so reaching this
    # point means pip reported success. Now VERIFY the result instead of trusting
    # it — the previous logic only checked that each .exe existed (so a drifted
    # version like isort 8.0.1 passed) and checked $LASTEXITCODE here AFTER the
    # intervening `pip show`/supabase calls had already clobbered it.
    Write-Host ""

    # 1) Confirm every required dev console script is present in the venv.
    $devTools = @{
        'conventional-pre-commit.exe' = 'conventional-pre-commit'
        'pre-commit.exe'              = 'pre-commit'
        'black.exe'                   = 'black'
        'isort.exe'                   = 'isort'
        'docformatter.exe'            = 'docformatter'
        'flake8.exe'                  = 'flake8'
        'ruff.exe'                    = 'ruff'
        'pylint.exe'                  = 'pylint'
        'mypy.exe'                    = 'mypy'
        'pytest.exe'                  = 'pytest'
        'yamllint.exe'                = 'yamllint'
        'bandit.exe'                  = 'bandit'
        'coverage.exe'                = 'coverage'
        'diff-cover.exe'              = 'diff-cover'
        'djlint.exe'                  = 'djlint'
        'collab.exe'                  = 'collab-runtime'
    }
    $missingTools = @()
    foreach ($exe in $devTools.Keys) {
        if (-not (Test-Path ".venv\Scripts\$exe")) { $missingTools += $exe }
    }
    if ($missingTools.Count -gt 0) {
        # Do NOT silently reinstall the latest (bare, unpinned) package as a
        # workaround — that reintroduces drift. A missing tool after a
        # successful pinned install is a real failure: stop and report it.
        Write-Host "   ERROR: required dev tools missing after install: $($missingTools -join ', ')" -ForegroundColor Red
        Write-Error "Dev toolchain incomplete. Re-run: .\.venv\Scripts\pip.exe install -r requirements-dev.txt"
        exit 1
    }

    # 2) Bulletproof pin enforcement: every '==' pin in BOTH requirements files
    #    must match the INSTALLED version EXACTLY. A newer/older drifted version
    #    is a failure, not a pass. This is what makes the pins authoritative and
    #    keeps the local toolchain identical to CI.
    $frozen = @{}
    foreach ($line in (& $pipPath freeze 2>$null)) {
        if ($line -match "^(?<name>[A-Za-z0-9_.\-]+)==(?<ver>.+)$") {
            $frozen[$Matches['name'].ToLower().Replace('_', '-')] = $Matches['ver'].Trim()
        }
    }
    $pinMismatches = @()
    foreach ($reqFile in @('requirements.txt', 'requirements-dev.txt')) {
        if (-not (Test-Path $reqFile)) { continue }
        foreach ($raw in (Get-Content $reqFile)) {
            $entry = ($raw -split '#', 2)[0].Trim()
            if ($entry -eq '' -or $entry.StartsWith('-')) { continue }
            # Allow (and ignore) pip extras, e.g. genbadge[coverage]==1.1.3, so
            # the base name 'genbadge' is matched against pip freeze (which never
            # lists extras). Mirrors the POSIX setup-dev.sh extras handling.
            if ($entry -match "^(?<name>[A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==(?<ver>[^\s;]+)") {
                $pname = $Matches['name'].ToLower().Replace('_', '-')
                $pver = $Matches['ver'].Trim()
                if (-not $frozen.ContainsKey($pname)) {
                    $pinMismatches += "$($Matches['name']): pinned $pver but NOT installed"
                }
                elseif ($frozen[$pname] -ne $pver) {
                    $pinMismatches += "$($Matches['name']): installed $($frozen[$pname]) != pinned $pver"
                }
            }
        }
    }
    if ($pinMismatches.Count -gt 0) {
        Write-Host "   PIN ENFORCEMENT FAILED — installed versions do not match the pins:" -ForegroundColor Red
        foreach ($m in $pinMismatches) { Write-Host "     - $m" -ForegroundColor Red }
        Write-Error "Dependency pins are not satisfied. Re-run: .\.venv\Scripts\pip.exe install -r requirements-dev.txt"
        exit 1
    }

    # 3) Surface (non-fatal) dependency conflicts.
    $pipCheckOut = (& $pipPath check 2>&1) -join "`n"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "   WARNING: pip detected dependency conflicts:" -ForegroundColor Yellow
        Write-Host $pipCheckOut -ForegroundColor Gray
    }

    Write-Host ""
    Write-Host "   Python dev dependencies installed and pin-verified " -NoNewline -ForegroundColor White
    Write-Host "OK" -ForegroundColor Green
}
else {
    Write-Warning "   requirements-dev.txt not found."
    $script:ErrorCount++
}

# Supabase check/installation is handled during the dev requirements install block above.
# The Step 7 summary below will show the final installed status.

# Export final supabase detection variables for use in Step 7 summary
if ($null -eq $supabaseFound) { $supabaseFound = $false }
if ($null -eq $supabaseVersion) { $supabaseVersion = "" }
if ($postSupabaseFound) { $supabaseFound = $true; $supabaseVersion = $postSupabaseVersion }
elseif ($preSupabaseFound) { $supabaseFound = $true; $supabaseVersion = $preSupabaseVersion }

# collab-runtime is a plain external dev dependency: it is pinned in
# requirements-dev.txt and installed by `pip install -r requirements-dev.txt`
# above, with its 'collab.exe' covered by the dev-tools executable check - the
# exact same handling as black/flake8/etc. There is no dedicated collab install
# or verification step. To change the version, edit the pin in requirements-dev.txt.
# VSIX tag is derived from that pin before IDE extension install (see below).

# Step 4: JavaScript Development Tools
Write-Host "`n[Dev Step 4/6] Setting up JavaScript development tools..." -ForegroundColor Yellow

if (-not (Test-Path "package.json")) {
    Write-Host "   Initializing " -NoNewline -ForegroundColor White
    Write-Host "package.json" -NoNewline -ForegroundColor Magenta
    Write-Host "..." -NoNewline -ForegroundColor White
    npm init -y 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host " OK" -ForegroundColor Green
    }
    else {
        Write-Host " FAILED" -ForegroundColor Red
        $script:ErrorCount++
    }
}
else {
    Write-Host "   package.json already exists " -NoNewline -ForegroundColor White
    Write-Host "OK" -ForegroundColor Green
}

# Install ALL devDependencies from package.json (eslint, jest, prettier, playwright, etc.)
$npmCoreMarkers = @(
    "node_modules/eslint",
    "node_modules/prettier",
    "node_modules/jest",
    "node_modules/@playwright/test"
)
$packagesInstalled = ($npmCoreMarkers | Where-Object { Test-Path $_ }).Count -eq $npmCoreMarkers.Count

if ($packagesInstalled) {
    Write-Host "   NPM dev packages already installed " -NoNewline -ForegroundColor White
    Write-Host "OK" -ForegroundColor Green
}
else {
    Write-Host "   Installing npm devDependencies from " -NoNewline -ForegroundColor White
    Write-Host "package.json" -NoNewline -ForegroundColor Magenta
    Write-Host "..." -ForegroundColor White
    Write-Host ""

    $env:npm_config_loglevel = "error"
    $npmInstallOutput = npm install 2>&1
    $npmInstallExit = $LASTEXITCODE
    $npmInstallOutput |
    Where-Object { $_ -notmatch "^npm warn" -and $_ -notmatch "^npm notice" } |
    Out-Null
    $env:npm_config_loglevel = $null

    if ($npmInstallExit -eq 0) {
        Write-Host ""
        Write-Host "   NPM packages installed " -NoNewline -ForegroundColor White
        Write-Host "OK" -ForegroundColor Green
    }
    else {
        Write-Host ""
        Write-Host "   NPM install " -NoNewline -ForegroundColor White
        Write-Host "FAILED" -ForegroundColor Red
        $script:ErrorCount++
    }
}

# Playwright Chromium (matches CI / validate_code.py --project=chromium). Non-fatal: CI runners
# may pre-install browsers; local installs can fail offline or behind proxies.
Write-Host "   Ensuring Playwright Chromium is installed..." -ForegroundColor White
$npxPlaywright = Get-Command npx -ErrorAction SilentlyContinue
if (-not $npxPlaywright) {
    Write-Warning "   npx not found; skipping Playwright browser install. Run later: npx playwright install chromium"
}
else {
    $pwInstallOutput = @(npx playwright install chromium 2>&1)
    $pwInstallExit = $LASTEXITCODE
    $pwInstallFiltered = @($pwInstallOutput | Where-Object { $_ -notmatch "^npm notice" })
    if ($pwInstallExit -eq 0) {
        Write-Host "   Playwright Chromium " -NoNewline -ForegroundColor White
        Write-Host "OK" -ForegroundColor Green
    }
    else {
        Write-Warning "   Playwright Chromium install failed (non-fatal). E2E may fail until you run: npx playwright install chromium"
        if ($pwInstallFiltered.Count -gt 0) {
            Write-Host "   $($pwInstallFiltered -join "`n   ")" -ForegroundColor Gray
        }
    }
}

# ============================================================================
# STEP 5: GIT COMMIT TEMPLATE & HOOKS
# ============================================================================

Write-Host "`n[Dev Step 5/6] Setting up Conventional Commit template and commit-msg hook..." -ForegroundColor Yellow

# Resolve the git hooks directory via git so this is correct in BOTH a normal
# checkout (.git is a directory) and a linked worktree (.git is a gitdir pointer
# file, where "$projectRoot\.git\hooks" does not exist). 'git rev-parse
# --git-path hooks' returns the shared hooks dir in either layout.
$hookDir = & git -C $projectRoot rev-parse --git-path hooks 2>$null | Select-Object -First 1
if ([string]::IsNullOrWhiteSpace($hookDir)) {
    $hookDir = Join-Path $projectRoot ".git\hooks"
}
elseif (-not [System.IO.Path]::IsPathRooted($hookDir)) {
    $hookDir = Join-Path $projectRoot $hookDir
}
if (-not (Test-Path $hookDir)) {
    New-Item -ItemType Directory -Path $hookDir -Force | Out-Null
}

# Detect a linked worktree: all worktrees share one hooks dir (the common dir),
# and 'pre-commit install' bakes the INSTALLING venv's python path into the
# framework hooks. Installing from a worktree would repoint the SHARED hooks at
# that worktree's (ephemeral) venv, breaking every checkout once the worktree is
# deleted. So hooks are owned by the main checkout only; worktrees reuse them.
$gitDirId = & git -C $projectRoot rev-parse --git-dir 2>$null
$gitCommonId = & git -C $projectRoot rev-parse --git-common-dir 2>$null
$isLinkedWorktree = [bool]($gitDirId -and $gitCommonId -and ($gitDirId -ne $gitCommonId))

$templateFile = Join-Path $projectRoot ".gitmessage"

# Set commit template
if (Test-Path $templateFile) {
    git config --local commit.template .gitmessage
    Write-Host "   [OK] .gitmessage set as commit template" -ForegroundColor Green
}
else {
    Write-Host "   [WARN] .gitmessage not found, skipping commit template setup" -ForegroundColor Yellow
}

# Note: Hooks are managed by pre-commit tool in Step 6.

# ============================================================================
# STEP 6: PRE-COMMIT HOOKS SETUP
# ============================================================================
Write-Host ""
Write-Host "========================================" -ForegroundColor Magenta
Write-Host "   PRE-COMMIT HOOKS SETUP" -ForegroundColor Magenta
Write-Host "========================================" -ForegroundColor Magenta
Write-Host ""

Write-Host "[Dev Step 6/6] Setting up pre-commit hooks..." -ForegroundColor Yellow

# Use pre-commit from venv prioritized, then PATH
$preCommitExe = ".\.venv\Scripts\pre-commit.exe"
$hasPreCommit = $false

# Hooks are owned by the main checkout (see $isLinkedWorktree note in Step 5);
# never (re)install them from a worktree.
if (-not $isLinkedWorktree) {
    if (Test-Path $preCommitExe) {
        $hasPreCommit = $true
    }
    elseif (Get-Command pre-commit -ErrorAction SilentlyContinue) {
        $preCommitExe = "pre-commit"
        $hasPreCommit = $true
    }
}

if ($hasPreCommit) {
    Write-Host "   Using: " -NoNewline -ForegroundColor White
    $preCommitVersion = & $preCommitExe --version 2>&1
    Write-Host "$preCommitVersion " -NoNewline -ForegroundColor White
    Write-Host "OK" -ForegroundColor Green

    # Install pre-commit hooks
    Write-Host "   Installing repository hooks (framework mode)..." -ForegroundColor Yellow

    # Include post-rewrite so watcher is started on more git operations
    # (matches previous branch behavior which triggered watcher on rewrite-like ops)
    $hookTypes = @("pre-commit", "post-commit", "post-checkout", "post-merge", "post-rewrite", "pre-push")
    foreach ($type in $hookTypes) {
        Write-Host "     - Installing $type hook..." -ForegroundColor Gray
        & $preCommitExe install --hook-type $type --overwrite 2>&1 | Out-Null
    }

    if ($LASTEXITCODE -eq 0) {
        Write-Host "   Framework hooks installed " -NoNewline -ForegroundColor White
        Write-Host "OK" -ForegroundColor Green
        Write-Host "   Enabled:" -ForegroundColor White
        Write-Host "     - Validations: pre-commit (lint/test), pre-push (full)" -ForegroundColor Gray
        Write-Host "     - Live Locking hooks: post-checkout, post-merge, post-commit" -ForegroundColor Gray

        # Configure repo-local aliases for conflict-safe amend workflow.
        $safeAmendScript = Join-Path $projectRoot "scripts\safe-amend.ps1"
        $safeAmendScript = $safeAmendScript.Replace("/", "\")
        $safeAmendBase = "!pwsh -NoProfile -ExecutionPolicy Bypass -File `"$safeAmendScript`""

        try {
            $err1 = git config --local alias.safe-amend "$safeAmendBase amend" 2>&1
            if ($LASTEXITCODE -ne 0) { throw $err1 }

            $err2 = git config --local alias.safe-amend-cleanup "$safeAmendBase cleanup" 2>&1
            if ($LASTEXITCODE -ne 0) { throw $err2 }

            Write-Host "   Git aliases configured: " -NoNewline -ForegroundColor White
            Write-Host "git safe-amend, git safe-amend-cleanup" -ForegroundColor Magenta
        }
        catch {
            Write-Host "   Git alias setup " -NoNewline -ForegroundColor White
            Write-Host "FAILED" -ForegroundColor Yellow
            Write-Host "   Error: $_" -ForegroundColor Gray
            $script:ErrorCount++
        }

        # Overlay lock hooks on top of the pre-commit framework hooks.
        # The lock hooks are the entry point - they handle lock acquisition and
        # then chain to 'pre-commit run' for validations. This MUST run AFTER
        # 'pre-commit install' so our hooks win (framework hooks are overwritten).
        Write-Host "   Overlaying collab locking hooks..." -ForegroundColor Yellow
        $collabHooksDir = Join-Path $projectRoot "scripts\hooks"
        foreach ($hookName in @("pre-commit", "post-commit", "pre-push")) {
            $srcHook = Join-Path $collabHooksDir $hookName
            $dstHook = Join-Path $hookDir $hookName
            if (Test-Path $srcHook) {
                Copy-Item $srcHook $dstHook -Force
                Write-Host "     - Installed collab $hookName hook (chains to framework)" -ForegroundColor Gray
            }
        }
        Write-Host "   Collab hooks installed " -NoNewline -ForegroundColor White
        Write-Host "OK" -ForegroundColor Green
    }
    else {
        Write-Host ""
        Write-Host "   Pre-commit hook install " -NoNewline -ForegroundColor White
        Write-Host "FAILED" -ForegroundColor Red
        $script:ErrorCount++
    }
}
elseif ($isLinkedWorktree) {
    Write-Host "   Linked worktree detected - git hooks are shared with and managed by" -ForegroundColor Yellow
    Write-Host "   the main checkout; skipping hook installation to avoid repointing the" -ForegroundColor Yellow
    Write-Host "   shared hooks at this worktree's venv." -ForegroundColor Yellow
}
else {
    Write-Host "   Pre-commit not found " -NoNewline -ForegroundColor White
    Write-Host "SKIPPED" -ForegroundColor Yellow
    Write-Host "   (Will be installed via requirements-dev.txt later)" -ForegroundColor Gray
}


# ============================================================================
# STEP 7: SUPABASE REALTIME LOCKING SETUP (REQUIRED)
# ============================================================================
Write-Host ""
Write-Host "========================================" -ForegroundColor Magenta
Write-Host "   SUPABASE LOCKING SETUP (REQUIRED)" -ForegroundColor Magenta
Write-Host "========================================" -ForegroundColor Magenta
Write-Host ""

Write-Host "[Dev Step 7/7] Configure Supabase Realtime for live locks (required)..." -ForegroundColor Yellow

$envFile = Join-Path $projectRoot ".env"

# Show Supabase client status summary so user sees clearly at the start of Step 7
if ($supabaseFound) {
    Write-Host "   Supabase client: " -NoNewline -ForegroundColor White
    Write-Host "supabase $supabaseVersion" -NoNewline -ForegroundColor Magenta
    Write-Host " OK" -ForegroundColor Green
}
else {
    Write-Host "   Supabase client: NOT INSTALLED" -ForegroundColor Yellow
    Write-Host "   To install, run: .\.venv\Scripts\pip.exe install supabase" -ForegroundColor Gray
}

# Supabase locking is required for all developers. Ensure variables are provided.
$supabaseUrl = ""
$anonKey = ""
$serviceKey = ""

function Get-EnvValue($line, $key) {
    # Parse a "KEY=value" line from a .env file. Anchored to the line start
    # (allowing indentation) so commented-out lines ("# KEY=...") and keys that
    # merely share a prefix (SUPABASE_URL vs SUPABASE_URL_EXTRA) never match.
    # Returns the trimmed, unquoted value, or $null when the key is not on this
    # line. Matching is case-insensitive (PowerShell -match default).
    $pattern = '^\s*' + [regex]::Escape($key) + '\s*=\s*(.*)$'
    if ($line -notmatch $pattern) { return $null }
    $value = $Matches[1].Trim()
    # Strip a single pair of surrounding matching quotes (' or ").
    if ($value.Length -ge 2) {
        $first = $value.Substring(0, 1)
        $last = $value.Substring($value.Length - 1, 1)
        if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
            $value = $value.Substring(1, $value.Length - 2)
        }
    }
    return $value
}

function Is-Placeholder($val) {
    if (-not $val) { return $true }
    # Multi-pattern placeholder detection (collab-style). We intentionally do NOT
    # treat "equal to .env.example" as a placeholder: team SUPABASE_URL/ANON_KEY are
    # pre-filled and copied into .env as the correct ready-to-use values.
    $v = $val.Trim()
    if ($v -match '(?i)^your[_-]') { return $true }
    if ($v -match '(?i)your-project') { return $true }
    if ($v -match '(?i)^example') { return $true }
    if ($v -match '(?i)CHANGE_ME') { return $true }
    if ($v -match '(?i)^change_me') { return $true }
    if ($v -match '(?i)^<team-') { return $true }
    if ($v -match '(?i)^replace_me') { return $true }
    if ($v -match '(?i)^TODO') { return $true }
    return $false
}

# Read actual .env if present (values normalized: trimmed + unquoted).
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        $parsedUrl = Get-EnvValue $line "SUPABASE_URL"
        if ($null -ne $parsedUrl) { $supabaseUrl = $parsedUrl }
        $parsedAnon = Get-EnvValue $line "SUPABASE_ANON_KEY"
        if ($null -ne $parsedAnon) { $anonKey = $parsedAnon }
        $parsedService = Get-EnvValue $line "SUPABASE_SERVICE_ROLE_KEY"
        if ($null -ne $parsedService) { $serviceKey = $parsedService }
    }
}

# URL + anon key are pre-filled from .env.example for zero-touch onboarding. We
# only fall back to prompting if they are genuinely missing/placeholder (e.g. a
# customized .env.example). The service-role key is optional (admin tasks only)
# and is never prompted, so setup runs fully unattended for normal developers.
if (Is-Placeholder $supabaseUrl) { $supabaseUrl = (Read-Host "   SUPABASE_URL (e.g. https://your-project.supabase.co) - REQUIRED").Trim() }
else { Write-Host "   SUPABASE_URL: using pre-configured team value " -NoNewline -ForegroundColor White; Write-Host "OK" -ForegroundColor Green }
if (Is-Placeholder $anonKey) { $anonKey = (Read-Host "   SUPABASE_ANON_KEY - REQUIRED").Trim() }
else { Write-Host "   SUPABASE_ANON_KEY: using pre-configured team value " -NoNewline -ForegroundColor White; Write-Host "OK" -ForegroundColor Green }

function Get-SupabaseLockStrictValue {
    param([string]$SupabaseUrl)
    if ([string]::IsNullOrWhiteSpace($SupabaseUrl)) {
        Write-Warning "   Cannot probe Supabase — LOCK_STRICT=0 (fail-open)"
        return "0"
    }
    $healthUrl = "$($SupabaseUrl.TrimEnd('/'))/auth/v1/health"
    try {
        $response = Invoke-WebRequest -Uri $healthUrl -Method Get -TimeoutSec 10 -UseBasicParsing -ErrorAction Stop
        if ($response.StatusCode -in @(200, 204)) {
            Write-Host "   Supabase reachable (HTTP $($response.StatusCode)) — LOCK_STRICT=1 (fail-secure)" -ForegroundColor Green
            return "1"
        }
    }
    catch {
        # fall through to fail-open
    }
    Write-Warning "   Supabase unreachable — LOCK_STRICT=0 (fail-open until *.supabase.co is reachable)"
    return "0"
}

$lockStrict = Get-SupabaseLockStrictValue -SupabaseUrl $supabaseUrl

if (-not $supabaseUrl -or -not $anonKey) {
    Write-Error "SUPABASE_URL and SUPABASE_ANON_KEY are required for live locking. Setup cannot continue."
    exit 1
}

# Persist settings
$newEnv = @()
$foundUse = $false; $foundUrl = $false; $foundAnon = $false; $foundService = $false; $foundLockStrict = $false
if (Test-Path $envFile) {
    foreach ($line in (Get-Content $envFile)) {
        if ($line -match '^\s*USE_SUPABASE\s*=') { $newEnv += "USE_SUPABASE=1"; $foundUse = $true }
        elseif ($line -match '^\s*SUPABASE_URL\s*=') { $newEnv += "SUPABASE_URL=$supabaseUrl"; $foundUrl = $true }
        elseif ($line -match '^\s*SUPABASE_ANON_KEY\s*=') { $newEnv += "SUPABASE_ANON_KEY=$anonKey"; $foundAnon = $true }
        elseif ($line -match '^\s*SUPABASE_SERVICE_ROLE_KEY\s*=') { $newEnv += "SUPABASE_SERVICE_ROLE_KEY=$serviceKey"; $foundService = $true }
        elseif ($line -match '^\s*LOCK_STRICT\s*=') { $newEnv += "LOCK_STRICT=$lockStrict"; $foundLockStrict = $true }
        else { $newEnv += $line }
    }
}
if (-not $foundUse) { $newEnv += "USE_SUPABASE=1" }
if (-not $foundUrl) { $newEnv += "SUPABASE_URL=$supabaseUrl" }
if (-not $foundAnon) { $newEnv += "SUPABASE_ANON_KEY=$anonKey" }
if (-not $foundService) { $newEnv += "SUPABASE_SERVICE_ROLE_KEY=$serviceKey" }
if (-not $foundLockStrict) { $newEnv += "LOCK_STRICT=$lockStrict" }
$newEnv | Out-File -FilePath $envFile -Encoding utf8
Write-Host "   Supabase configuration saved to .env" -ForegroundColor Green

# Auto-start note: the watcher is started automatically by git hooks
# (post-checkout, post-merge, post-commit) and by IDE integrations.
# We no longer register OS-level scheduled tasks here to avoid long-running
# background processes tied to user sessions. If you want to start the
# watcher manually for debugging, run:
#   .\.venv\Scripts\collab.exe daemon-start

# Install Collab Git Hooks (main checkout only - worktrees share these hooks).
if ($isLinkedWorktree) {
    Write-Host "`n   Linked worktree - reusing the main checkout's collab git hooks." -ForegroundColor Yellow
}
else {
    Write-Host "`n   Installing Collab Git Hooks..." -ForegroundColor Yellow
    $hooksDir = $hookDir
    $collabHooks = Join-Path $projectRoot "scripts\hooks"

    foreach ($hook in @("pre-commit", "post-commit", "pre-push", "commit-msg")) {
        $src = Join-Path $collabHooks $hook
        $dst = Join-Path $hooksDir $hook
        if (Test-Path $src) {
            Copy-Item $src $dst -Force
            Write-Host "     - Copied $hook" -ForegroundColor Gray
        }
    }
    Write-Host "   Collab Git Hooks installed " -NoNewline -ForegroundColor White
    Write-Host "OK" -ForegroundColor Green
}


# IDE Auto-Detection & Configuration
# Priority: definitive VS Code/Cursor signals first (env + process tree), then
# JetBrains. TERMINAL_EMULATOR=JetBrains-JediTerm is often missing outside a
# JetBrains terminal but can also leak from user/system env and falsely trigger
# when running from Cursor (e.g. Code Runner) where TERM_PROGRAM is unset.

function Test-SetupDevAncestorProcessMatch {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$NameWildcards
    )
    try {
        $current = Get-CimInstance -ClassName Win32_Process `
            -Filter "ProcessId=$PID" `
            -ErrorAction Stop
        $guard = 0
        while ($null -ne $current -and $guard -lt 20) {
            $procName = $current.Name
            foreach ($pattern in $NameWildcards) {
                if ($procName -like $pattern) {
                    return $true
                }
            }
            $parentPid = [int]$current.ParentProcessId
            if ($parentPid -le 0) {
                break
            }
            $current = Get-CimInstance -ClassName Win32_Process `
                -Filter "ProcessId=$parentPid" `
                -ErrorAction SilentlyContinue
            $guard++
        }
    }
    catch {
        return $false
    }
    return $false
}

function Test-SetupDevCursorHost {
    <#
    .SYNOPSIS
        True when setup is running under Cursor (env or process tree), not plain VS Code.
    #>
    if ($null -ne $env:CURSOR_TRACE_ID -and $env:CURSOR_TRACE_ID -ne "") {
        return $true
    }
    if ($null -ne $env:CURSOR_AGENT -and $env:CURSOR_AGENT -ne "") {
        return $true
    }
    return (Test-SetupDevAncestorProcessMatch -NameWildcards @("Cursor*"))
}

function Test-SetupDevCliPathIsUnderCursorInstall {
    param(
        [Parameter(Mandatory = $true)]
        [string]$CliPath
    )
    if ([string]::IsNullOrWhiteSpace($CliPath)) {
        return $false
    }
    # Windows: ...\AppData\Local\Programs\cursor\... (case-insensitive)
    return $CliPath -match '(?i)[\\/]Programs[\\/]cursor[\\/]'
}

function Get-SetupDevCursorInstallRootFromProcess {
    <#
    .SYNOPSIS
        Directory containing Cursor.exe when an ancestor process is Cursor (for CLI discovery).
    #>
    try {
        $current = Get-CimInstance -ClassName Win32_Process `
            -Filter "ProcessId=$PID" `
            -ErrorAction Stop
        $guard = 0
        while ($null -ne $current -and $guard -lt 25) {
            if ($current.Name -like "Cursor*") {
                $exePath = $current.ExecutablePath
                if (-not [string]::IsNullOrWhiteSpace($exePath)) {
                    return (Split-Path -Parent $exePath)
                }
            }
            $parentPid = [int]$current.ParentProcessId
            if ($parentPid -le 0) {
                break
            }
            $current = Get-CimInstance -ClassName Win32_Process `
                -Filter "ProcessId=$parentPid" `
                -ErrorAction SilentlyContinue
            $guard++
        }
    }
    catch {
        return $null
    }
    return $null
}

function Resolve-SetupDevCursorCliPath {
    <#
    .SYNOPSIS
        Full path to cursor.cmd (or equivalent) without requiring the user PATH shim.
    .NOTES
        Cursor ships launchers under LocalAppData\Programs\cursor\resources\app\bin\ even when
        "Install shell command" was never run (unlike many VS Code installs that add code.cmd to PATH).
    #>
    $fromPath = Get-Command cursor -ErrorAction SilentlyContinue
    if ($fromPath) {
        return $fromPath.Source
    }
    $relCandidates = @(
        "resources\app\bin\cursor.cmd",
        "resources\app\bin\cursor.exe",
        "bin\cursor.cmd"
    )
    foreach ($rootName in @("cursor", "Cursor")) {
        $root = Join-Path $env:LOCALAPPDATA "Programs\$rootName"
        foreach ($rel in $relCandidates) {
            $p = Join-Path $root $rel
            if (Test-Path -LiteralPath $p) {
                return $p
            }
        }
    }
    $procRoot = Get-SetupDevCursorInstallRootFromProcess
    if ($null -ne $procRoot) {
        foreach ($rel in $relCandidates) {
            $p = Join-Path $procRoot $rel
            if (Test-Path -LiteralPath $p) {
                return $p
            }
        }
    }
    return $null
}

function Resolve-SetupDevCursorBundleCodeShimPath {
    <#
    .SYNOPSIS
        Cursor bundles code.cmd next to cursor.cmd; it installs extensions into Cursor, not VS Code.
    #>
    foreach ($rootName in @("cursor", "Cursor")) {
        $shim = Join-Path $env:LOCALAPPDATA "Programs\$rootName\resources\app\bin\code.cmd"
        if (Test-Path -LiteralPath $shim) {
            return $shim
        }
    }
    $fromPath = Get-Command code -ErrorAction SilentlyContinue
    if ($fromPath -and (Test-SetupDevCliPathIsUnderCursorInstall -CliPath $fromPath.Source)) {
        return $fromPath.Source
    }
    return $null
}

function Resolve-SetupDevMicrosoftVsCodeCliPath {
    <#
    .SYNOPSIS
        Full path to Microsoft VS Code's code.cmd when installed in the default per-user location.
    #>
    $official = Join-Path $env:LOCALAPPDATA "Programs\Microsoft VS Code\bin\code.cmd"
    if (Test-Path -LiteralPath $official) {
        return $official
    }
    return $null
}

function Resolve-SetupDevVsCodeInstallCliPath {
    <#
    .SYNOPSIS
        Prefer a code.cmd that is NOT Cursor's bundled shim (installs into real VS Code).
    #>
    $fromPath = Get-Command code -ErrorAction SilentlyContinue
    if ($fromPath) {
        if (-not (Test-SetupDevCliPathIsUnderCursorInstall -CliPath $fromPath.Source)) {
            return $fromPath.Source
        }
    }
    return (Resolve-SetupDevMicrosoftVsCodeCliPath)
}

function Get-SetupDevEditorInstallCli {
    <#
    .SYNOPSIS
        Resolves which executable to use for ` --install-extension` so the collab .vsix lands in
        the editor the developer is actually using (Cursor vs VS Code).
    .NOTES
        - VS Code's installer often puts `code` on PATH; Cursor frequently does not put `cursor` on PATH
          even though cursor.cmd exists under %LocalAppData%\Programs\cursor\resources\app\bin\.
        - We resolve those paths automatically so "Install shell command" is not required.
        - Cursor's bundle also ships code.cmd (under the Cursor install dir); that targets Cursor,
          not Microsoft VS Code  - we use it when the Cursor launcher cannot be found.
    #>
    $inCursor = Test-SetupDevCursorHost
    $cursorCli = Resolve-SetupDevCursorCliPath
    $cursorCodeShim = Resolve-SetupDevCursorBundleCodeShimPath
    $vsCodeCli = Resolve-SetupDevVsCodeInstallCliPath

    if ($inCursor) {
        if ($null -ne $cursorCli) {
            return [PSCustomObject][ordered]@{
                Exe           = $cursorCli
                DisplayLabel  = "Cursor"
                SkipInstall   = $false
                SkipReason    = $null
            }
        }
        if ($null -ne $cursorCodeShim) {
            return [PSCustomObject][ordered]@{
                Exe           = $cursorCodeShim
                DisplayLabel  = "Cursor (code shim)"
                SkipInstall   = $false
                SkipReason    = $null
            }
        }
        if ($null -ne $vsCodeCli) {
            return [PSCustomObject][ordered]@{
                Exe           = $null
                DisplayLabel  = $null
                SkipInstall   = $true
                SkipReason    = "Cursor host detected but Cursor install path could not be found; " `
                    + "refusing Microsoft VS Code's code.cmd so the extension is not installed into the wrong app."
            }
        }
        return [PSCustomObject][ordered]@{
            Exe           = $null
            DisplayLabel  = $null
            SkipInstall   = $true
            SkipReason    = "Could not locate Cursor or VS Code CLI for extension install."
        }
    }

    if ($null -ne $vsCodeCli) {
        return [PSCustomObject][ordered]@{
            Exe           = $vsCodeCli
            DisplayLabel  = "VS Code"
            SkipInstall   = $false
            SkipReason    = $null
        }
    }
    if ($null -ne $cursorCli) {
        return [PSCustomObject][ordered]@{
            Exe           = $cursorCli
            DisplayLabel  = "Cursor"
            SkipInstall   = $false
            SkipReason    = $null
        }
    }
    $anyCode = Get-Command code -ErrorAction SilentlyContinue
    if ($anyCode) {
        return [PSCustomObject][ordered]@{
            Exe           = $anyCode.Source
            DisplayLabel  = "code (PATH)"
            SkipInstall   = $false
            SkipReason    = $null
        }
    }
    return [PSCustomObject][ordered]@{
        Exe           = $null
        DisplayLabel  = $null
        SkipInstall   = $true
        SkipReason    = "Neither Cursor nor VS Code CLI could be resolved; skipping collab extension auto-install."
    }
}

function Get-SetupDevDetectedIde {
    param([string]$RepoRoot)

    # VS Code family: Cursor, VS Code, Antigravity, Windsurf (vscode-like hosting)
    if ($env:TERM_PROGRAM -eq "vscode") {
        return "vscode"
    }
    if ($null -ne $env:VSCODE_PID -and $env:VSCODE_PID -ne "") {
        return "vscode"
    }
    if ($null -ne $env:VSCODE_CWD -and $env:VSCODE_CWD -ne "") {
        return "vscode"
    }
    if ($null -ne $env:VSCODE_IPC_HOOK -and $env:VSCODE_IPC_HOOK -ne "") {
        return "vscode"
    }
    if ($null -ne $env:VSCODE_IPC_HOOK_CLI -and $env:VSCODE_IPC_HOOK_CLI -ne "") {
        return "vscode"
    }
    if ($null -ne $env:VSCODE_CRASH_REPORTER_PROCESS_TYPE -and $env:VSCODE_CRASH_REPORTER_PROCESS_TYPE -ne "") {
        return "vscode"
    }
    if ($null -ne $env:CURSOR_TRACE_ID -and $env:CURSOR_TRACE_ID -ne "") {
        return "vscode"
    }
    if ($null -ne $env:CURSOR_AGENT -and $env:CURSOR_AGENT -ne "") {
        return "vscode"
    }
    if (Test-SetupDevAncestorProcessMatch -NameWildcards @("Cursor*", "Code.exe", "code.exe")) {
        return "vscode"
    }

    # JetBrains integrated terminal (may be absent in external shells)
    if ($env:TERMINAL_EMULATOR -like "*JetBrains*") {
        return "jetbrains"
    }
    if (Test-SetupDevAncestorProcessMatch -NameWildcards @("pycharm*.exe", "idea*.exe", "WebStorm*.exe", "Rider*.exe", "CLion*.exe", "DataGrip*.exe", "PhpStorm*.exe", "GoLand*.exe", "RubyMine*.exe")) {
        return "jetbrains"
    }

    # Directory hints (weaker): .idea may exist while the dev uses Cursor
    if (Test-Path (Join-Path $RepoRoot ".vscode")) {
        return "vscode"
    }
    if (Test-Path (Join-Path $RepoRoot ".cursor")) {
        return "vscode"
    }
    if (Test-Path (Join-Path $RepoRoot ".idea")) {
        return "jetbrains"
    }

    return $null
}

function Invoke-SetupDevCollabLocksVsixInstall {
    <#
    .SYNOPSIS
        Downloads collab-file-locks .vsix from KirilMT/collab GitHub Releases and installs it
        using the editor CLI resolved by Get-SetupDevEditorInstallCli (Cursor vs VS Code paths).
    #>
    # Extension tag is $Script:CollabVsixReleaseTag (see script-level pin above).
    if (-not $Script:CollabVsixReleaseTag) {
        Write-Host "     - Collab VSIX release tag unavailable; skipping auto-install." -ForegroundColor Yellow
        Write-Host "     - Manual: download .vsix from $Script:CollabVsixReleasePage" -ForegroundColor Gray
        return
    }
    $collabReleaseTag = $Script:CollabVsixReleaseTag
    $collabReleasePage = $Script:CollabVsixReleasePage
    $editorCli = Get-SetupDevEditorInstallCli
    if ($editorCli.SkipInstall) {
        Write-Host "     - $($editorCli.SkipReason)" -ForegroundColor Yellow
        Write-Host "     - Manual: download .vsix from" -ForegroundColor Gray
        Write-Host "       $collabReleasePage" -ForegroundColor Gray
        Write-Host "       then: cursor --install-extension <path-to.vsix>   (Cursor)" -ForegroundColor Gray
        Write-Host "       or:  code --install-extension <path-to.vsix>     (VS Code)" -ForegroundColor Gray
        return
    }

    Write-Host "     - Collab extension installer: $($editorCli.DisplayLabel)" -ForegroundColor Gray
    Write-Host "       $($editorCli.Exe)" -ForegroundColor DarkGray
    Write-Host "     - Fetching collab-file-locks .vsix ($collabReleaseTag) from GitHub Releases..." -ForegroundColor Gray
    try {
        $releaseUri = "https://api.github.com/repos/KirilMT/collab/releases/tags/$collabReleaseTag"
        # GitHub API requires a User-Agent header
        $releaseInfo = Invoke-RestMethod -Uri $releaseUri `
            -Headers @{ "User-Agent" = "mockCMMS-setup-dev" } `
            -ErrorAction Stop
        $vsixAsset = $releaseInfo.assets | Where-Object { $_.name -like "*.vsix" } | Select-Object -First 1
        if (-not $vsixAsset) {
            Write-Host "     - No .vsix asset found on release $($releaseInfo.tag_name); skipping." -ForegroundColor Yellow
            return
        }

        $vsixDest = Join-Path $env:TEMP $vsixAsset.name
        Write-Host "     - Downloading $($vsixAsset.name) ($($releaseInfo.tag_name))..." -ForegroundColor Gray
        Invoke-WebRequest -Uri $vsixAsset.browser_download_url `
            -OutFile $vsixDest `
            -Headers @{ "User-Agent" = "mockCMMS-setup-dev" } `
            -ErrorAction Stop
        $installExe = $editorCli.Exe
        $installOutput = & $installExe --install-extension $vsixDest --force 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            Write-Host "     - $installExe --install-extension failed (non-fatal):" -ForegroundColor Yellow
            Write-Host "       $installOutput" -ForegroundColor Gray
        }
        else {
            Write-Host "     - Installed extension " -NoNewline -ForegroundColor White
            Write-Host "OK" -ForegroundColor Green
            Write-Host "       ($($vsixAsset.name) -> $($editorCli.DisplayLabel))" -ForegroundColor Gray
        }
        Remove-Item $vsixDest -Force -ErrorAction SilentlyContinue
    }
    catch {
        Write-Host "     - Could not auto-install extension (non-fatal): $_" -ForegroundColor Yellow
        Write-Host "     - Manual install: $collabReleasePage" -ForegroundColor Gray
    }
}

function Invoke-SetupDevJetBrainsRunConfig {
    <#
    .SYNOPSIS
        Creates (or repairs) the PyCharm/IntelliJ "Collab Lock Watcher" run
        configuration so it launches the installed collab-runtime CLI.
    .NOTES
        This is the JetBrains counterpart to the VS Code .vsix auto-install: it
        keeps the IDE integration in sync with the installed runtime. The watcher
        is launched as a module (`python -m collab watch`) via the project venv,
        so it never depends on an in-repo script path. Historically this config
        pointed at the removed `.collab/pycharm/live_locks_watcher.py`; we
        overwrite any such stale config to keep both IDE platforms aligned.
    #>
    param(
        [Parameter(Mandatory = $true)]
        [string]$RepoRoot
    )

    $runConfigDir = Join-Path $RepoRoot ".idea\runConfigurations"
    if (-not (Test-Path $runConfigDir)) {
        New-Item -Path $runConfigDir -ItemType Directory -Force | Out-Null
    }

    $runConfigPath = Join-Path $runConfigDir "Collab_Lock_Watcher.xml"

    # Single-quoted here-string: $PROJECT_DIR$ must reach the file verbatim
    # (it is an IntelliJ path macro, not a PowerShell variable).
    $runConfigXml = @'
<component name="ProjectRunConfigurationManager">
    <configuration default="false" name="Collab Lock Watcher" type="PythonConfigurationType" factoryName="Python">
        <module name="" />
        <option name="INTERPRETER_OPTIONS" value="" />
        <option name="PARENT_ENVS" value="true" />
        <option name="SDK_HOME" value="$PROJECT_DIR$/.venv/Scripts/python.exe" />
        <option name="WORKING_DIRECTORY" value="$PROJECT_DIR$" />
        <option name="IS_MODULE_SDK" value="false" />
        <option name="ADD_CONTENT_ROOTS" value="true" />
        <option name="ADD_SOURCE_ROOTS" value="true" />
        <option name="SCRIPT_NAME" value="collab" />
        <option name="PARAMETERS" value="watch --interval 5 --timeout 0" />
        <option name="SHOW_COMMAND_LINE" value="false" />
        <option name="EMULATE_TERMINAL" value="true" />
        <option name="MODULE_MODE" value="true" />
        <option name="REDIRECT_INPUT" value="false" />
        <option name="INPUT_FILE" value="" />
        <method v="2" />
    </configuration>
</component>
'@

    try {
        $runConfigXml | Out-File -FilePath $runConfigPath -Encoding utf8
        Write-Host "     - Run Configuration written: " -NoNewline -ForegroundColor Gray
        Write-Host "Collab Lock Watcher" -NoNewline -ForegroundColor Magenta
        Write-Host " (python -m collab watch)" -ForegroundColor Gray
        Write-Host "     - In PyCharm: Run > Run... > 'Collab Lock Watcher'" -ForegroundColor Gray
    }
    catch {
        Write-Host "     - Could not write run configuration (non-fatal): $_" -ForegroundColor Yellow
        Write-Host "     - Manual: create a Python run config running module 'collab'" -ForegroundColor Gray
        Write-Host "       with parameters: watch --interval 5 --timeout 0" -ForegroundColor Gray
    }
}

Write-Host "`n   Detecting IDE environment..." -ForegroundColor Yellow

# Single source of truth: VSIX release tag follows collab-runtime pin in requirements-dev.txt.
try {
    $Script:CollabVsixReleaseTag = Get-SetupDevCollabVsixReleaseTag
    $Script:CollabVsixReleasePage = "https://github.com/KirilMT/collab/releases/tag/$($Script:CollabVsixReleaseTag)"
}
catch {
    Write-Host "     - Could not derive collab VSIX release tag: $_" -ForegroundColor Yellow
    Write-Host "     - VSIX auto-install will be skipped; install manually from GitHub Releases." -ForegroundColor Yellow
    $Script:CollabVsixReleaseTag = $null
    $Script:CollabVsixReleasePage = 'https://github.com/KirilMT/collab/releases'
}

$detectedIDE = Get-SetupDevDetectedIde -RepoRoot $projectRoot

switch ($detectedIDE) {
    "vscode" {
        Write-Host "     - VS Code / Cursor / Antigravity (or compatible host) detected" -ForegroundColor Gray
        Invoke-SetupDevCollabLocksVsixInstall
    }
    "jetbrains" {
        Write-Host "     - PyCharm/IntelliJ detected" -ForegroundColor Gray
        Invoke-SetupDevJetBrainsRunConfig -RepoRoot $projectRoot
    }
    default {
        Write-Host "     - No IDE detected (run manually: collab daemon-start)" -ForegroundColor Gray
    }
}


# ============================================================================
# IDE AI-AGENT ATTRIBUTION HOOKS (collab install-agent-hooks)
# ============================================================================
# Wire the runtime-agnostic AI-agent attribution hooks so AI edits are claimed
# as origin=agent instead of being mis-attributed to the human auto-watcher
# ("Auto-Watch Sync"). The collab CLI writes machine-specific configs using THIS
# repo's .venv interpreter by absolute path (.cursor/hooks.json,
# .claude/settings.json) plus the portable, committed .junie/guidelines.md. The
# command is idempotent and fails-open; this step is intentionally NON-FATAL so a
# failure only warns and never aborts setup.
Write-Host "`n   Wiring AI-agent attribution hooks (collab install-agent-hooks)..." -ForegroundColor Yellow

$skipAgentHooks = $false
if ($null -ne $env:COLLAB_SKIP_AGENT_HOOKS) {
    $skipVal = $env:COLLAB_SKIP_AGENT_HOOKS.Trim().ToLower()
    if ($skipVal -eq "1" -or $skipVal -eq "true" -or $skipVal -eq "yes") {
        $skipAgentHooks = $true
    }
}

if ($skipAgentHooks) {
    Write-Host "     - COLLAB_SKIP_AGENT_HOOKS is set; skipping IDE agent-hook wiring." -ForegroundColor Gray
    Write-Host "       (Git-based file locking is unaffected.)" -ForegroundColor Gray
}
elseif (-not (Test-Path $pythonPath)) {
    Write-Host "     - venv python not found at $pythonPath; skipping agent-hook wiring." -ForegroundColor Yellow
}
else {
    try {
        # Guard: only proceed if collab-runtime is importable AND the subcommand
        # exists, so older runtimes get a clear skip instead of a stack trace.
        & $pythonPath -c "import collab" 2>$null
        $collabImportable = ($LASTEXITCODE -eq 0)

        $subcommandAvailable = $false
        if ($collabImportable) {
            & $pythonPath -m collab install-agent-hooks --help > $null 2>&1
            $subcommandAvailable = ($LASTEXITCODE -eq 0)
        }

        if (-not $collabImportable) {
            Write-Host "     - collab-runtime not importable; skipping agent-hook wiring." -ForegroundColor Yellow
            Write-Host "       (Re-run setup-dev after 'pip install -r requirements-dev.txt'.)" -ForegroundColor Gray
        }
        elseif (-not $subcommandAvailable) {
            Write-Host "     - Installed collab-runtime lacks 'install-agent-hooks'; skipping." -ForegroundColor Yellow
            Write-Host "       (Bump the collab-runtime pin in requirements-dev.txt to a newer release.)" -ForegroundColor Gray
        }
        else {
            # Idempotent and safe to re-run. We deliberately do NOT pass --force
            # (that is only for repairing an unparsable config). Surface the
            # command's own installed/updated/current summary to the developer.
            $agentHookOutput = & $pythonPath -m collab install-agent-hooks 2>&1
            $agentHookExit = $LASTEXITCODE
            foreach ($line in @($agentHookOutput)) {
                Write-Host "     $line" -ForegroundColor Gray
            }
            if ($agentHookExit -eq 0) {
                Write-Host "   AI-agent attribution hooks installed " -NoNewline -ForegroundColor White
                Write-Host "OK" -ForegroundColor Green
                Write-Host "   Reload your IDE window (Cursor: Developer: Reload Window) to activate agent attribution hooks." -ForegroundColor Cyan
            }
            else {
                Write-Host "   AI-agent attribution hook install reported a non-zero exit (non-fatal)." -ForegroundColor Yellow
            }
        }
    }
    catch {
        Write-Host "   AI-agent attribution hook wiring failed (non-fatal): $_" -ForegroundColor Yellow
    }
}


# Final Summary
Write-Host "`n========================================" -ForegroundColor Cyan
if ($script:ErrorCount -eq 0) {
    Write-Host "   Development Setup Complete!" -ForegroundColor Green
    Write-Host "   (Production + Dev Tools)" -ForegroundColor Gray
}
else {
    Write-Host "   Setup completed with $($script:ErrorCount) warning(s)" -ForegroundColor Yellow
}
Write-Host "========================================`n" -ForegroundColor Cyan


# Display next steps - IDE-aware
Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "                        NEXT STEPS                              " -ForegroundColor Yellow
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

switch ($detectedIDE) {
    "vscode" {
        Write-Host "  1. Collab Locks extension:" -ForegroundColor White
        Write-Host "     Auto-installed above from KirilMT/collab GitHub Releases (into Cursor or VS Code," -ForegroundColor Magenta
        Write-Host "     whichever CLI setup-dev used: cursor vs code)." -ForegroundColor Magenta
        Write-Host "     If auto-install was skipped, download .vsix from:" -ForegroundColor Gray
        Write-Host "       $Script:CollabVsixReleasePage" -ForegroundColor Gray
        Write-Host "     Then install: cursor --install-extension <path> (Cursor) or" -ForegroundColor Gray
        Write-Host "                  code --install-extension <path> (VS Code)." -ForegroundColor Gray
        Write-Host "     The extension auto-starts on open and shows lock status" -ForegroundColor Gray
        Write-Host "     in the status bar." -ForegroundColor Gray
    }
    "jetbrains" {
        Write-Host "  1. Start the Collab Lock Watcher in PyCharm:" -ForegroundColor White
        Write-Host "     Run > Run... > 'Collab Lock Watcher' (written by setup-dev above)" -ForegroundColor Magenta
        Write-Host "     Runs python -m collab watch in the Run tool window." -ForegroundColor Gray
        Write-Host "     Re-run setup-dev.ps1 from PyCharm if the config is missing or stale." -ForegroundColor Gray
    }
    default {
        Write-Host "  1. Start the lock watcher manually:" -ForegroundColor White
        Write-Host "     collab daemon-start" -ForegroundColor Magenta
    }
}

Write-Host ""
Write-Host "  2. Activate the virtual environment (if not already active):" -ForegroundColor White
Write-Host "     .\.venv\Scripts\Activate.ps1" -ForegroundColor Magenta
Write-Host ""
Write-Host "  3. Run the application:" -ForegroundColor White
Write-Host "     python run.py" -ForegroundColor Magenta
Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""
