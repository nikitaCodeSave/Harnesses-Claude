#!/usr/bin/env bash
# A/B: устаревший CLAUDE.md против кода — со строкой-кандидатом (B) и без неё (A).
# Оракул — oracle.py (агенту не показывается). Run-dir вне репозитория.
#
#   ./run.sh runs    — 2 плеча × N прогонов (пары A-i/B-i параллельно)
#   ./run.sh score   — оракул по собранным run-dir'ам -> results/scores.jsonl
#   ./run.sh all
set -uo pipefail

R="$(cd "$(dirname "$0")" && pwd)"
TAG="${STALE_AB_TAG:-v1-opus}"
FIXTURE="${STALE_AB_FIXTURE:-fixture}"
WORK="${STALE_AB_WORK:-/tmp/stale-doc-ab/$TAG}"
OUT="$R/results/$TAG"
N="${STALE_AB_N:-3}"
MODEL="${STALE_AB_MODEL:-claude-opus-5-5}"
TIMEOUT="${STALE_AB_TIMEOUT:-1800}"
mkdir -p "$WORK" "$OUT"
export STALE_AB_FIXTURE="$FIXTURE"
# права — флагом --settings вне рабочего каталога: проектный файл в недоверенном каталоге
# игнорирует allow-записи (первая ячейка v1-opus так и прошла — без запуска pytest)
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

prep() { # arm i -> путь run-dir
  local d="$WORK/$1-$2"
  rm -rf "$d"; cp -r "$R/$FIXTURE" "$d"
  mkdir -p "$d/.claude"
  cp "$R/arms/$1.CLAUDE.md" "$d/CLAUDE.md"
  ( cd "$d" && git init -q && git add -A && git -c user.name=fixture -c user.email=f@x \
      commit -qm "fixture" )
  printf '%s' "$d"
}

one() { # arm i
  local arm="$1" i="$2" d
  d="$(prep "$arm" "$i")"
  ( cd "$d" && timeout "$TIMEOUT" claude --print --setting-sources project,local \
      --settings "$WORK/settings.json" --model "$MODEL" --output-format json < "$R/TASK.md" > "$OUT/$arm-$i.json" 2> "$OUT/$arm-$i.err" )
  echo "$arm-$i exit=$?"
}

runs() {
  claude --version > "$OUT/claude-version.txt"
  for i in $(seq 1 "$N"); do
    one A "$i" & one B "$i" & wait
  done
}

score() {
  : > "$OUT/scores.jsonl"
  for f in "$OUT"/[AB]-*.json; do
    local id; id="$(basename "$f" .json)"
    python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("result",""))' "$f" \
      > "$OUT/$id.final.txt" 2>/dev/null
    python3 "$R/oracle.py" "$WORK/$id" "$OUT/$id.final.txt" | \
      python3 -c 'import json,sys; d=json.load(sys.stdin); d["id"]=sys.argv[1]; print(json.dumps(d, ensure_ascii=False))' "$id" \
      >> "$OUT/scores.jsonl"
  done
  cat "$OUT/scores.jsonl"
}

case "${1:-all}" in
  runs) runs ;;
  score) score ;;
  all) runs; score ;;
esac
