# Prepare a new branch from an up-to-date main.
#
#   powershell -ExecutionPolicy Bypass -File scripts\new-branch.ps1 -Name beam-split
#
# Steps: check the working tree is clean, switch to main, fetch and fast-forward
# it from origin, create the branch, push it with upstream tracking.

param(
    [Parameter(Mandatory = $true)]
    [string]$Name,
    [string]$Base = "main",
    [string]$Remote = "origin"
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if ($Name -notmatch '^[a-z0-9][a-z0-9\-\/]*[a-z0-9]$') {
    throw "Branch name '$Name' must be lowercase letters, digits, '-' or '/' (example: beam-split)."
}

$dirty = git status --porcelain
if ($dirty) {
    throw "Working tree has uncommitted changes. Commit or stash them first:`n$dirty"
}

git show-ref --verify --quiet "refs/heads/$Name"
if ($LASTEXITCODE -eq 0) { throw "Local branch '$Name' already exists." }

git fetch $Remote --prune
if ($LASTEXITCODE -ne 0) { throw "git fetch failed." }

git checkout $Base
if ($LASTEXITCODE -ne 0) { throw "Could not switch to '$Base'." }

git merge --ff-only "$Remote/$Base"
if ($LASTEXITCODE -ne 0) { throw "'$Base' cannot be fast-forwarded to $Remote/$Base. Resolve it by hand." }

git checkout -b $Name
if ($LASTEXITCODE -ne 0) { throw "Could not create branch '$Name'." }

git push -u $Remote $Name
if ($LASTEXITCODE -ne 0) { throw "Branch created locally but push failed." }

Write-Host "Branch '$Name' is ready from $Remote/$Base and tracks $Remote/$Name."
