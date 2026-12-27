#!/usr/bin/env bash
# Commits the agent's patch on the checked out commit and pushes it to $BRANCH.
set -euo pipefail

git apply --index "$RUNNER_TEMP/fix.patch"
if ! git diff --cached --quiet -- .github; then
  echo "::error::the fix edits .github, refused"
  exit 1
fi
[[ "$SUBJECT" =~ ^(feat|evol|fix|docs|test|chore)\([^\)]+\):\ [^[:cntrl:]]+$ ]] || SUBJECT="fix(ci): repair the failing checks"
git config user.name lucy-ci-fix
git config user.email lucy-ci-fix@lucy-robotics.com
git commit -s -m "$SUBJECT"
git push origin "HEAD:refs/heads/$BRANCH"
