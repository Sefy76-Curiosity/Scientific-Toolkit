#!/usr/bin/env bash
# Scientific Toolkit - push to GitHub AND GitLab (macOS / Linux / Git Bash)
#
# Usage:   scripts/push_all.sh ["commit message"]
# Safe by design: never force-pushes, never stores credentials, stops if a
# remote has commits you do not have locally.
#
# Override defaults with environment variables if needed:
#   GITHUB_URL, GITLAB_URL, BRANCH
set -u

GITHUB_URL="${GITHUB_URL:-git@github.com:Sefy76-Curiosity/Scientific-Toolkit.git}"
GITLAB_URL="${GITLAB_URL:-git@gitlab.com:sefy76/scientific-toolkit.git}"
BRANCH_FROM_USER="${BRANCH:-}"
BRANCH="${BRANCH:-main}"

die() { echo "ERROR: $*" >&2; exit 1; }

command -v git >/dev/null 2>&1 || die "git is not installed."

# Repo root = parent of the scripts/ folder this file lives in
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT" || die "cannot enter $ROOT"
[ -f Scientific-Toolkit.py ] || die "Scientific-Toolkit.py not found in $ROOT - wrong folder?"

# ---- 1. repository ---------------------------------------------------------
FRESH=0
if [ ! -d .git ]; then
    echo ">> No .git folder - initialising a new repository."
    git init -q -b "$BRANCH" 2>/dev/null || { git init -q && git checkout -q -b "$BRANCH"; }
    FRESH=1
fi
git config core.autocrlf false
git config core.fileMode false

# ---- 2. remotes (added only if missing; existing URLs are never changed) ----
add_remote() {
    local name="$1" url="$2"
    if git remote get-url "$name" >/dev/null 2>&1; then
        echo ">> Remote '$name' -> $(git remote get-url "$name")"
    else
        git remote add "$name" "$url" && echo ">> Added remote '$name' -> $url"
    fi
}
add_remote github "$GITHUB_URL"
add_remote gitlab "$GITLAB_URL"

# ---- 3. .gitignore (append only missing lines) -----------------------------
touch .gitignore
IGNORE_LINES=(
    "__pycache__/" "*.pyc" ".DS_Store" "*.log" "temp/"
    "enabled_plugins.json" "backups/" ".fuse_hidden*"
    "tests/test_reports/" "test_reports/"
    "config/ai_knowledge_cache.json" "config/ai_learning/" "config/recent_files.json"
    "config/panel_preferences.json" "config/publication_layouts/"
    "*.org"
)
for line in "${IGNORE_LINES[@]}"; do
    grep -qxF "$line" .gitignore || echo "$line" >> .gitignore
done

# ---- 4. fetch remotes and check for divergence -----------------------------
REACHABLE=()
for r in github gitlab; do
    if git fetch -q "$r" 2>/tmp/fetch_$r.err; then
        REACHABLE+=("$r")
    else
        echo "!! Could not fetch '$r' (new/empty repo, bad URL, or login needed):"
        sed 's/^/   /' /tmp/fetch_$r.err
    fi
done

# Use GitHub's default branch name (main or master) unless BRANCH was given explicitly.
if [ -z "$BRANCH_FROM_USER" ]; then
    DEF="$(git ls-remote --symref github HEAD 2>/dev/null | sed -n 's|^ref: refs/heads/\([^[:space:]]*\)[[:space:]]*HEAD$|\1|p' | head -1)"
    if [ -n "$DEF" ] && [ "$DEF" != "$BRANCH" ]; then
        echo ">> GitHub's default branch is '$DEF' - using that."
        BRANCH="$DEF"
    fi
fi
CUR="$(git symbolic-ref --short -q HEAD || true)"
if [ -n "$CUR" ] && [ "$CUR" != "$BRANCH" ] && ! git rev-parse -q --verify HEAD >/dev/null; then
    git branch -m "$BRANCH"
fi

# Brand-new local repo: adopt GitHub's history so we continue it, not replace it.
# 'reset' (mixed) keeps every file in the working folder exactly as it is.
if [ "$FRESH" = 1 ] && git rev-parse -q --verify "refs/remotes/github/$BRANCH" >/dev/null; then
    echo ">> Adopting github/$BRANCH history (working files untouched)."
    git reset -q "github/$BRANCH"
    git branch --set-upstream-to="github/$BRANCH" "$BRANCH" >/dev/null 2>&1
fi

git rev-parse -q --verify HEAD >/dev/null && HAS_HEAD=1 || HAS_HEAD=0

if [ "$HAS_HEAD" = 1 ]; then
    for r in "${REACHABLE[@]}"; do
        if git rev-parse -q --verify "refs/remotes/$r/$BRANCH" >/dev/null; then
            if ! git merge-base --is-ancestor "refs/remotes/$r/$BRANCH" HEAD; then
                echo
                echo "STOP: $r/$BRANCH has commits that your local branch does not contain."
                echo "      Pushing would require a force-push, which this script never does."
                echo "      Inspect with:  git log --oneline HEAD..$r/$BRANCH"
                echo "      Then merge it (git merge $r/$BRANCH) or ask for help. Nothing was pushed."
                exit 2
            fi
        fi
    done
fi

# ---- 5. untrack files that should never be committed -----------------------
UNTRACK=(config/ai_knowledge_cache.json config/ai_learning config/recent_files.json
         config/panel_preferences.json config/publication_layouts
         tests/test_reports test_reports plugins/software/geophysics_analysis_suite.py.org)
if [ "$HAS_HEAD" = 1 ]; then
    for p in "${UNTRACK[@]}"; do git rm -r -q --cached --ignore-unmatch -- "$p" 2>/dev/null; done
    git ls-files -z | grep -zE '(^|/)\.fuse_hidden' | xargs -0 -r git rm -q --cached -- 2>/dev/null
fi

# ---- 6. stage, review, commit ----------------------------------------------
git add -A
if git diff --cached --quiet 2>/dev/null && [ "$HAS_HEAD" = 1 ]; then
    echo ">> Nothing new to commit."
else
    echo
    echo "=== Changes to be committed ==="
    git status --short | head -40
    TOTAL=$(git status --short | wc -l)
    [ "$TOTAL" -gt 40 ] && echo "... and $((TOTAL-40)) more ($TOTAL files total)"
    echo

    MSG="${1:-}"
    if [ -z "$MSG" ]; then read -r -p "Commit message: " MSG; fi
    [ -n "$MSG" ] || die "empty commit message."
    read -r -p "Commit and push to GitHub + GitLab? [y/N] " OK
    [ "$OK" = "y" ] || [ "$OK" = "Y" ] || { echo "Cancelled. Nothing committed."; exit 0; }
    git commit -q -m "$MSG" || die "commit failed (is user.name / user.email set?)"
    echo ">> Committed $(git rev-parse --short HEAD)"
fi

# ---- 7. push (no force, each remote independent) ---------------------------
FAILED=0
for r in github gitlab; do
    echo
    echo ">> Pushing $BRANCH to $r ..."
    if git push -u "$r" "$BRANCH"; then
        echo "   OK: $r"
    else
        echo "   FAILED: $r (see message above; the other remote is still attempted)"
        FAILED=1
    fi
done
echo
[ "$FAILED" = 0 ] && echo "Done: both remotes updated." || { echo "Finished with errors - re-run after fixing the login/URL problem."; exit 3; }
