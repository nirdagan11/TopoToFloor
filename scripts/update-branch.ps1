# Bring the current branch up to date with origin/main.
#
#   powershell -ExecutionPolicy Bypass -File scripts\update-branch.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\update-branch.ps1 -Merge
#
# Default is rebase (keeps history linear). Use -Merge if the branch is shared.
# Refuses to run with uncommitted changes. Does not force-push.

param(
    [string]$Base = "main",
    [string]$Remote = "origin",
    [switch]$Merge
)

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$current = git rev-parse --abbrev-ref HEAD
if ($current -eq $Base) {
    throw "You are on '$Base'. Switch to a feature branch first (scripts\new-branch.ps1)."
}

$dirty = git status --porcelain
if ($dirty) {
    throw "Working tree has uncommitted changes. Commit or stash them first:`n$dirty"
}

git fetch $Remote --prune
if ($LASTEXITCODE -ne 0) { throw "git fetch failed." }

if ($Merge) {
    git merge "$Remote/$Base" -m "Merge $Remote/$Base into $current"
} else {
    git rebase "$Remote/$Base"
}
if ($LASTEXITCODE -ne 0) {
    throw "Conflicts found. Fix the files, then 'git add' them and 'git rebase --continue' (or 'git merge --continue'), or 'git rebase --abort' to undo."
}

# Push only if the branch already exists on the remote; a rebase rewrites history,
# so the push must be a force-with-lease, never a plain force.
git show-ref --verify --quiet "refs/remotes/$Remote/$current"
if ($LASTEXITCODE -eq 0) {
    if ($Merge) {
        git push $Remote $current
    } else {
        git push --force-with-lease $Remote $current
    }
    if ($LASTEXITCODE -ne 0) { throw "Push failed. Local branch is updated; check the remote before retrying." }
}

Write-Host "'$current' is up to date with $Remote/$Base."
