#!/usr/bin/env bash
# Starts one iteration agent in its own git worktree, unattended, and logs to ~/medscribe-iter-logs.
#
# Usage:  bash docs/agent-prompts/launch.sh <name> [pass]
#   names: miss-analysis | safety-demos | agent-team | viva-story | validator-fixes
#   pass : only used by viva-story (1 now, 2 after the other branches are merged into dev). Default 1.
#
# What it does:
#   - creates (or reuses) the worktree ~/workspace/medscribe-<name>-wt on branch iter/<name>, based on `dev`
#   - for a reused worktree, merges `dev` into the branch first (stops if that conflicts)
#   - agent-team only: copies .env (API key) from the main checkout into its worktree (gitignored)
#   - runs: kiro-cli chat --agent builder --trust-all-tools "<COMMON.md + task brief>", at low priority
#     (nice -n 10). By default it opens a Terminal window per agent, so you can watch it work and
#     step in (interactive session). VISIBLE=0 runs it in the background instead, unattended
#     (--no-interactive) with a log file.
#   - refuses to start when MAX_PARALLEL iteration agents are already running (default 3)
# It never pushes, merges into dev, or deletes anything. The agents are told the same.
#
# Stop an agent:   kill $(cat ~/medscribe-iter-logs/<name>.pid)     (or close its Terminal window)
# Watch (VISIBLE=0): tail -f ~/medscribe-iter-logs/<name>.log
# Env: AGENT (default builder), VISIBLE (default 1), MAX_PARALLEL (default 3)
set -euo pipefail

NAME="${1:?usage: launch.sh <miss-analysis|safety-demos|agent-team|viva-story|validator-fixes> [pass]}"
PASS="${2:-1}"

MAIN_CHECKOUT="/Users/thakur/Documents/IITB/GenAI-Foundations/capstone/medscribe-agent"
INTEGRATION="$HOME/workspace/medscribe-integration-wt"      # worktree on branch `dev`
PROMPTS="$INTEGRATION/docs/agent-prompts"
WT="$HOME/workspace/medscribe-$NAME-wt"
BRANCH="iter/$NAME"
LOGS="$HOME/medscribe-iter-logs"

case "$NAME" in
  miss-analysis) TASK="$PROMPTS/06-miss-analysis.md" ;;
  agent-team)    TASK="$PROMPTS/07-agent-team.md" ;;
  safety-demos)  TASK="$PROMPTS/08-safety-demos.md" ;;
  viva-story)    TASK="$PROMPTS/09-viva-story.md" ;;
  validator-fixes) TASK="$PROMPTS/10-validator-fixes.md" ;;
  *) echo "unknown agent name: $NAME"; exit 1 ;;
esac
[ -f "$TASK" ] || { echo "missing $TASK (is the dev worktree at $INTEGRATION up to date?)"; exit 1; }

mkdir -p "$LOGS"
MAX_PARALLEL="${MAX_PARALLEL:-3}"
running=0
for f in "$LOGS"/*.pid; do
  [ -e "$f" ] || continue
  if kill -0 "$(cat "$f")" 2>/dev/null; then running=$((running + 1)); fi
done
if [ "$running" -ge "$MAX_PARALLEL" ]; then
  echo "$running iteration agents are already running (MAX_PARALLEL=$MAX_PARALLEL). Wait for one to finish, or run: MAX_PARALLEL=$((MAX_PARALLEL + 1)) bash $0 $NAME $PASS"
  exit 1
fi
if [ -f "$LOGS/$NAME.pid" ] && kill -0 "$(cat "$LOGS/$NAME.pid")" 2>/dev/null; then
  echo "$NAME is already running (pid $(cat "$LOGS/$NAME.pid"))"; exit 1
fi

if [ -d "$WT" ]; then
  [ -z "$(git -C "$WT" status --porcelain)" ] || { echo "worktree $WT has uncommitted changes; commit or clean it first"; exit 1; }
  if ! git -C "$WT" merge --no-edit dev >/dev/null 2>&1; then
    git -C "$WT" merge --abort 2>/dev/null || true
    echo "could not merge dev into $BRANCH cleanly; resolve by hand in $WT"; exit 1
  fi
  echo "reusing worktree $WT (dev merged in)"
else
  git -C "$INTEGRATION" worktree add -b "$BRANCH" "$WT" dev
fi

if [ "$NAME" = "agent-team" ] && [ -f "$MAIN_CHECKOUT/.env" ] && [ ! -f "$WT/.env" ]; then
  cp "$MAIN_CHECKOUT/.env" "$WT/.env"
  echo "copied .env into $WT (gitignored; the agent is told never to print it)"
fi

PROMPT="$(cat "$PROMPTS/COMMON.md")

---

$(cat "$TASK")

---

Your worktree: $WT
Your branch: $BRANCH
Start with: cd $WT
PASS=$PASS"

AGENT="${AGENT:-builder}"
VISIBLE="${VISIBLE:-1}"
PROMPT_FILE="$LOGS/$NAME.prompt.md"
printf '%s' "$PROMPT" >"$PROMPT_FILE"

if [ "$VISIBLE" = "1" ]; then
  RUN="$LOGS/$NAME.run.sh"
  cat >"$RUN" <<RUNEOF
#!/usr/bin/env bash
cd "$WT"
echo \$\$ >"$LOGS/$NAME.pid"
caffeinate -i -w \$\$ &
echo "iteration agent: $NAME   branch: $BRANCH   worktree: $WT"
echo "brief: $PROMPT_FILE"
exec nice -n 10 kiro-cli chat --agent "$AGENT" --trust-all-tools "\$(cat "$PROMPT_FILE")"
RUNEOF
  chmod +x "$RUN"
  if osascript <<OSA >/dev/null 2>&1
tell application "Terminal"
  activate
  set t to do script "bash '$RUN'"
  set custom title of t to "iter: $NAME"
end tell
OSA
  then
    sleep 2
    echo "opened a Terminal window for $NAME (branch $BRANCH). pid file: $LOGS/$NAME.pid"
    exit 0
  fi
  echo "could not open a Terminal window (macOS may need to allow automation); running in the background instead"
fi

cd "$WT"
caffeinate -i nice -n 10 kiro-cli chat --agent "$AGENT" --no-interactive --trust-all-tools "$PROMPT" >"$LOGS/$NAME.log" 2>&1 &
echo $! >"$LOGS/$NAME.pid"
echo "started $NAME in the background (pid $(cat "$LOGS/$NAME.pid")), branch $BRANCH, log $LOGS/$NAME.log"
