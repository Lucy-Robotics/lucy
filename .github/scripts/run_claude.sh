#!/usr/bin/env bash
# Runs Claude in a CI job, its commands without its credentials: run_claude.sh <prompt> <options of claude>.
# Writes the answer, JSON that follows $SCHEMA, as the step output `result`.
set -euo pipefail
prompt=$1
shift

# The credential scrub runs each command in bubblewrap, which AppArmor blocks by default on Ubuntu.
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends bubblewrap socat
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
npm install --global @anthropic-ai/claude-code@2.1.358

CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1 claude -p "$prompt" --model claude-opus-5-6 \
  --setting-sources user --strict-mcp-config "$@" \
  --output-format json --json-schema "$SCHEMA" > "$RUNNER_TEMP/claude.json"
echo "result=$(jq -ce 'if type == "array" then .[-1] else . end | .structured_output' "$RUNNER_TEMP/claude.json")" >> "$GITHUB_OUTPUT"
