#!/usr/bin/env bash
# Starts the implementation agent and the review/merge agent in parallel, unattended.
# Usage:   bash docs/agent-prompts/run-overnight.sh            (uses kiro-cli)
#          AGENT=claude bash docs/agent-prompts/run-overnight.sh
# Stop:    kill $(cat ~/medscribe-overnight-logs/*.pid)
set -euo pipefail

REPO="/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent"
PROMPTS="$REPO/docs/agent-prompts"
LOGS="$HOME/medscribe-overnight-logs"
AGENT="${AGENT:-kiro}"
mkdir -p "$LOGS"
cd "$REPO"

gh auth status >/dev/null 2>&1 || { echo "gh is not logged in"; exit 1; }
git fetch origin --quiet

run_agent() {  # $1 = name, $2 = prompt file
  local name="$1" prompt_file="$2"
  local prompt; prompt="$(cat "$prompt_file")"
  if [ "$AGENT" = "claude" ]; then
    caffeinate -i claude -p --dangerously-skip-permissions "$prompt" >"$LOGS/$name.log" 2>&1 &
  else
    caffeinate -i kiro-cli chat --no-interactive --trust-all-tools "$prompt" >"$LOGS/$name.log" 2>&1 &
  fi
  echo $! >"$LOGS/$name.pid"
  echo "started $name (pid $(cat "$LOGS/$name.pid")), log: $LOGS/$name.log"
}

run_agent implement "$PROMPTS/01-implement.md"
sleep 60   # let the implementer create the `dev` branch first
run_agent review "$PROMPTS/02-review-merge.md"

echo "Both agents are running. Tail with: tail -f $LOGS/*.log"
