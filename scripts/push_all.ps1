# Scientific Toolkit - push to GitHub AND GitLab (Windows PowerShell)
#
# Usage:   powershell -ExecutionPolicy Bypass -File scripts\push_all.ps1 -Message "commit message"
# Never force-pushes, never stores credentials, stops if a remote has commits
# you do not have locally.
param(
    [string]$Message = "",
    [string]$GithubUrl = "git@github.com:Sefy76-Curiosity/Scientific-Toolkit.git",
    [string]$GitlabUrl = "git@gitlab.com:sefy76/scientific-toolkit.git",
    [string]$Branch = ""
)

function Die($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }
function GitOk { & git @args 2>$null | Out-Null; return ($LASTEXITCODE -eq 0) }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Die "git is not installed (https://git-scm.com/download/win)." }

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Test-Path "Scientific-Toolkit.py")) { Die "Scientific-Toolkit.py not found in $Root - wrong folder?" }

$BranchFromUser = ($Branch -ne "")
if (-not $BranchFromUser) { $Branch = "main" }

# ---- 1. repository ----------------------------------------------------------
$Fresh = $false
if (-not (Test-Path ".git")) {
    Write-Host ">> No .git folder - initialising a new repository."
    & git init -q
    & git checkout -q -b $Branch 2>$null
    $Fresh = $true
}
& git config core.autocrlf false
& git config core.fileMode false

# ---- 2. remotes (added only if missing) -------------------------------------
function AddRemote($name, $url) {
    $existing = & git remote get-url $name 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Host ">> Remote '$name' -> $existing" }
    else { & git remote add $name $url; Write-Host ">> Added remote '$name' -> $url" }
}
AddRemote "github" $GithubUrl
AddRemote "gitlab" $GitlabUrl

# ---- 3. .gitignore (append only missing lines) ------------------------------
if (-not (Test-Path ".gitignore")) { New-Item -ItemType File ".gitignore" | Out-Null }
$existingLines = @(Get-Content ".gitignore")
$want = @("__pycache__/","*.pyc",".DS_Store","*.log","temp/","enabled_plugins.json","backups/",
          ".fuse_hidden*","tests/test_reports/","test_reports/","config/ai_knowledge_cache.json",
          "config/ai_learning/","config/recent_files.json","config/panel_preferences.json",
          "config/publication_layouts/","*.org")
foreach ($l in $want) {
    if ($existingLines -notcontains $l) { Add-Content -Path ".gitignore" -Value $l }
}

# ---- 4. fetch remotes, divergence check -------------------------------------
$reachable = @()
foreach ($r in @("github","gitlab")) {
    & git fetch -q $r 2>$null
    if ($LASTEXITCODE -eq 0) { $reachable += $r }
    else { Write-Host "!! Could not fetch '$r' (new/empty repo, bad URL, or login needed)." -ForegroundColor Yellow }
}

if (-not $BranchFromUser) {
    $sym = & git ls-remote --symref github HEAD 2>$null | Select-String '^ref: refs/heads/(\S+)\s+HEAD$'
    if ($sym) {
        $def = $sym.Matches[0].Groups[1].Value
        if ($def -ne $Branch) { Write-Host ">> GitHub's default branch is '$def' - using that."; $Branch = $def }
    }
}
$hasHead = GitOk rev-parse -q --verify HEAD
$cur = (& git symbolic-ref --short -q HEAD 2>$null)
if ((-not $hasHead) -and $cur -and ($cur -ne $Branch)) { & git branch -m $Branch }

if ($Fresh -and (GitOk rev-parse -q --verify "refs/remotes/github/$Branch")) {
    Write-Host ">> Adopting github/$Branch history (working files untouched)."
    & git reset -q "github/$Branch"
    & git branch --set-upstream-to="github/$Branch" $Branch 2>$null | Out-Null
}
$hasHead = GitOk rev-parse -q --verify HEAD

if ($hasHead) {
    foreach ($r in $reachable) {
        if (GitOk rev-parse -q --verify "refs/remotes/$r/$Branch") {
            & git merge-base --is-ancestor "refs/remotes/$r/$Branch" HEAD
            if ($LASTEXITCODE -ne 0) {
                Write-Host ""
                Write-Host "STOP: $r/$Branch has commits that your local branch does not contain." -ForegroundColor Red
                Write-Host "      Pushing would need a force-push, which this script never does."
                Write-Host "      Inspect with:  git log --oneline HEAD..$r/$Branch"
                Write-Host "      Then merge it (git merge $r/$Branch) or ask for help. Nothing was pushed."
                exit 2
            }
        }
    }
}

# ---- 5. untrack files that should never be committed ------------------------
if ($hasHead) {
    $untrack = @("config/ai_knowledge_cache.json","config/ai_learning","config/recent_files.json",
                 "config/panel_preferences.json","config/publication_layouts","tests/test_reports",
                 "test_reports","plugins/software/geophysics_analysis_suite.py.org")
    foreach ($p in $untrack) { & git rm -r -q --cached --ignore-unmatch -- $p 2>$null | Out-Null }
    foreach ($f in (& git ls-files | Where-Object { $_ -match '(^|/)\.fuse_hidden' })) {
        & git rm -q --cached -- $f 2>$null | Out-Null
    }
}

# ---- 6. stage, review, commit -----------------------------------------------
& git add -A
& git diff --cached --quiet 2>$null
$nothing = ($LASTEXITCODE -eq 0) -and $hasHead
if ($nothing) { Write-Host ">> Nothing new to commit." }
else {
    Write-Host ""
    Write-Host "=== Changes to be committed ==="
    $status = @(& git status --short)
    $status | Select-Object -First 40 | ForEach-Object { Write-Host $_ }
    if ($status.Count -gt 40) { Write-Host "... and $($status.Count - 40) more ($($status.Count) files total)" }
    Write-Host ""
    if ($Message -eq "") { $Message = Read-Host "Commit message" }
    if ($Message -eq "") { Die "empty commit message." }
    $ok = Read-Host "Commit and push to GitHub + GitLab? [y/N]"
    if ($ok -ne "y" -and $ok -ne "Y") { Write-Host "Cancelled. Nothing committed."; exit 0 }
    & git commit -q -m $Message
    if ($LASTEXITCODE -ne 0) { Die "commit failed (is user.name / user.email set?)" }
    Write-Host ">> Committed $(& git rev-parse --short HEAD)"
}

# ---- 7. push (no force, each remote independent) ----------------------------
$failed = $false
foreach ($r in @("github","gitlab")) {
    Write-Host ""
    Write-Host ">> Pushing $Branch to $r ..."
    & git push -u $r $Branch
    if ($LASTEXITCODE -eq 0) { Write-Host "   OK: $r" }
    else { Write-Host "   FAILED: $r (the other remote is still attempted)" -ForegroundColor Yellow; $failed = $true }
}
Write-Host ""
if ($failed) { Write-Host "Finished with errors - re-run after fixing the login/URL problem."; exit 3 }
Write-Host "Done: both remotes updated."
