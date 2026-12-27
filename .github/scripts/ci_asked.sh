#!/usr/bin/env bash
# Whether to run the tests: always, except on a draft without the label `ci`.
# Read now and not from the event, which a run started again keeps as it was.
set -euo pipefail

run=true
if [ "$GITHUB_EVENT_NAME" = pull_request ]; then
  run=$(gh api "repos/$GITHUB_REPOSITORY/pulls/$PR_NUMBER" --jq '(.draft | not) or any(.labels[]; .name == "ci")')
fi
echo "run=$run" >> "$GITHUB_OUTPUT"
