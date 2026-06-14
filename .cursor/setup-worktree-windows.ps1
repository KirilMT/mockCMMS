# mockCMMS worktree setup (Windows)
# Run automatically by Cursor when a new worktree is created (see .cursor/worktrees.json).
# Recreates the per-worktree dev environment that is intentionally NOT tracked by git:
#   1. Copy .env from the main checkout (ROOT_WORKTREE_PATH).
#   2. Assign a unique FLASK_RUN_PORT so a second dev server never clashes with the main one.
#   3. Build the venv + install deps + wire collab/pre-commit hooks via setup-dev.ps1.
$ErrorActionPreference = 'Stop'

Write-Host "=== mockCMMS worktree setup (Windows) ==="

$root = $env:ROOT_WORKTREE_PATH

# 1) .env is gitignored, so a fresh worktree has none. Copy it from the main checkout.
if ($root -and (Test-Path (Join-Path $root '.env'))) {
    Copy-Item (Join-Path $root '.env') '.env' -Force
    Write-Host "Copied .env from main checkout: $root"
}
elseif (Test-Path '.env.example') {
    Copy-Item '.env.example' '.env' -Force
    Write-Host "No source .env found; seeded .env from .env.example"
}
else {
    Write-Host "WARNING: no .env or .env.example found; skipping .env setup"
}

function Get-UsedWorktreePorts {
    $used = [System.Collections.Generic.HashSet[int]]::new()
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        return $used
    }
    $paths = @(git worktree list --porcelain 2>$null | Where-Object { $_ -match '^worktree ' } | ForEach-Object { $_.Substring(9) })
    foreach ($wtPath in $paths) {
        $envFile = Join-Path $wtPath '.env'
        if (-not (Test-Path $envFile)) { continue }
        foreach ($line in Get-Content $envFile) {
            if ($line -match '^\s*FLASK_RUN_PORT\s*=\s*(\d+)') {
                [void]$used.Add([int]$Matches[1])
            }
        }
    }
    return $used
}

# 2) Pick the first free TCP port in 5002-5099.
# Main checkout uses 5000; Playwright E2E in the main tree uses 5001.
function Test-PortFree {
    param([int]$Port)
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start()
        return $true
    }
    catch {
        return $false
    }
    finally {
        if ($listener) { $listener.Stop() }
    }
}

$usedPorts = Get-UsedWorktreePorts
$chosenPort = $null
foreach ($p in 5002..5099) {
    if ($usedPorts.Contains($p)) { continue }
    if (Test-PortFree -Port $p) { $chosenPort = $p; break }
}

if ($chosenPort -and (Test-Path '.env')) {
    $lines = @(Get-Content '.env')
    if ($lines -match '^\s*FLASK_RUN_PORT\s*=') {
        $lines = $lines -replace '^\s*FLASK_RUN_PORT\s*=.*', "FLASK_RUN_PORT=$chosenPort"
    }
    else {
        $lines += "FLASK_RUN_PORT=$chosenPort"
    }
    $lines | Set-Content '.env' -Encoding utf8
    Write-Host "Assigned FLASK_RUN_PORT=$chosenPort for this worktree"
}
else {
    Write-Host "WARNING: could not assign a unique FLASK_RUN_PORT (no free port in 5002-5099 or no .env)"
}

# 3) Build this worktree's own dev environment (venv, deps, hooks).
$setupDev = Join-Path (Get-Location) 'scripts\setup-dev.ps1'
if (Test-Path $setupDev) {
    Write-Host "Running scripts\setup-dev.ps1 ..."
    & $setupDev
}
else {
    Write-Host "WARNING: scripts\setup-dev.ps1 not found; skipping dev setup"
}

Write-Host "=== Worktree setup complete ==="