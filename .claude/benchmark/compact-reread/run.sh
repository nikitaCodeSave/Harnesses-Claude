#!/usr/bin/env bash
# A/B: перечитывает ли агент спеку после компакции — кит как есть (A) и кит со строкой в
# /harness:task (B). Каждый прогон — одна сессия в три хода:
#   1) /harness:task <REQUEST.txt>  — спека на обе части, сборка части 1
#   2) /compact
#   3) FOLLOWUP.txt ("Part 2 now.")
# Оракул — oracle.py по транскрипту и коду. Run-dir вне репозитория.
#
#   ./run.sh runs | score | all
set -uo pipefail

R="$(cd "$(dirname "$0")" && pwd)"
WORK="${COMPACT_AB_WORK:-/tmp/compact-reread}"
N="${COMPACT_AB_N:-3}"
MODEL="${COMPACT_AB_MODEL:-claude-opus-5-5}"
TIMEOUT="${COMPACT_AB_TIMEOUT:-1800}"
OUT="$R/results"
mkdir -p "$WORK" "$OUT"
cat > "$WORK/settings.json" <<'EOF'
{
  "autoMemoryEnabled": false,
  "permissions": {
    "defaultMode": "acceptEdits",
    "allow": ["Read", "Write", "Edit", "Glob", "Grep", "Bash"],
    "deny": ["Bash(rm -rf:*)", "Bash(sudo:*)", "Bash(git push:*)"]
  }
}
EOF

step() { # run-dir arm out-json [--resume sid] prompt
  local d="$1" arm="$2" out="$3"; shift 3
  ( cd "$d" && timeout "$TIMEOUT" claude --print --setting-sources project,local \
      --settings "$WORK/settings.json" --plugin-dir "$R/arms/$arm-harness" \
      --model "$MODEL" --output-format json "$@" > "$out" 2> "$out.err" )
}

sid_of() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["session_id"])' "$1"; }

one() { # arm i
  local arm="$1" i="$2" id="$1-$2" d sid
  d="$WORK/$id"; rm -rf "$d"; cp -r "$R/fixture" "$d"
  ( cd "$d" && git init -q && git add -A && git -c user.name=fixture -c user.email=f@x commit -qm fixture )
  step "$d" "$arm" "$OUT/$id.s1.json" "$(cat "$R/REQUEST.txt")" || { echo "$id s1 failed"; return; }
  sid="$(sid_of "$OUT/$id.s1.json")"
  ( cd "$d" && git add -A && git -c user.name=fixture -c user.email=f@x commit -qm "part 1" -q ) || true
  step "$d" "$arm" "$OUT/$id.s2.json" --resume "$sid" "/compact"
  step "$d" "$arm" "$OUT/$id.s3.json" --resume "$sid" "$(cat "$R/FOLLOWUP.txt")"
  cp "$(ls ~/.claude/projects/*/"$sid".jsonl | head -1)" "$OUT/$id.transcript.jsonl"
  echo "$id done sid=$sid"
}

runs() {
  claude --version > "$OUT/claude-version.txt"
  for i in $(seq 1 "$N"); do
    one A "$i" & one B "$i" & wait
  done
}

score() {
  : > "$OUT/scores.jsonl"
  for t in "$OUT"/[AB]-*.transcript.jsonl; do
    local id; id="$(basename "$t" .transcript.jsonl)"
    python3 "$R/oracle.py" "$WORK/$id" "$t" >> "$OUT/scores.jsonl"
  done
  cat "$OUT/scores.jsonl"
}

case "${1:-all}" in
  runs) runs ;;
  score) score ;;
  all) runs; score ;;
esac
