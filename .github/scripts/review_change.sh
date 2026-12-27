#!/usr/bin/env bash
# Reviews the change since a commit: review_change.sh <base> <prompt file>.
set -euo pipefail

export SCHEMA='{"type":"object","additionalProperties":false,"required":["remarks"],"properties":{"remarks":{"type":"array",
"items":{"type":"object","additionalProperties":false,"required":["kind","path","line","text"],"properties":{
"kind":{"enum":["bug","duplication","architecture","comment"]},
"path":{"type":"string"},"line":{"type":"integer"},"text":{"type":"string"}}}}}}'
bash "$(dirname "$0")/run_claude.sh" "The change is \`git diff $1...HEAD\`."$'\n\n'"$(cat "$2")" \
  --effort xhigh --allowedTools "Read,Glob,Grep,Bash"
