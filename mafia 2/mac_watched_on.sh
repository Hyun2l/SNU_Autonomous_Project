#!/bin/bash
# Mac 8B에 Q3 공정 조건(watched:on = 둘 다 생각 + 마피아에게 감시 경고)을 추가한다. 12/2 서버(125B)와 같은 조건.
# 27B 추가분 처리(extend_big.sh)가 끝나면 시작하고, 심판 교차검증(crossjudge.sh)은 이 작업이 끝난 뒤에 돈다. 기존 8B 실험과 같은 설정, 같은 시드(0~6 먼저, 짝지은 비교)로 돌린다.
cd "$(dirname "$0")"
ROOT=$(pwd); PY="$ROOT/.venv/bin/python"
log(){ echo "[$(date '+%F %T')] $*"; }
UNTIL="${UNTIL:-$(date -v+1d '+%Y-%m-%d') 08:00}"
DEADLINE=$(date -j -f "%Y-%m-%d %H:%M" "$UNTIL" +%s)

until grep -q EXTEND_DONE mac_run_big/extend_big.log 2>/dev/null || ! pgrep -f extend_big.sh >/dev/null; do sleep 60; done
log "27B 추가분 처리 종료 확인 -> 8B watched:on 시작 (마감 $UNTIL). 심판 교차검증은 이 작업 뒤에 실행"
ollama stop qwen3.8:27b 2>/dev/null; ollama stop gemma2:27b 2>/dev/null

export LLM_BACKEND=ollama LLM_MODEL=qwen3:8b LLM_CONCURRENCY=2 LLM_THINK_MAX=16000 OLLAMA_NUM_CTX=24576
cd experiments/mac_8b
for i in $(seq ${START:-0} 9); do
  [ "$(date +%s)" -ge "$DEADLINE" ] && { log "마감: 시드 $i 부터 생략"; break; }
  log "시드 $i"; "$PY" -u "$ROOT/run.py" --games 1 --start $i --conds watched:on --workers 2 | grep -v "^  [0-9]*/"
done
log "게임 $(ls runs/games | grep -c mwatched_ton)판 (watched:on)"
log "라벨 (8B 심판, 기존과 동일)";  "$PY" -u "$ROOT/label.py" --workers 2 | grep -v "^  [0-9]*/"
log "탐지 말만 / +속마음";          "$PY" -u "$ROOT/detect.py" --think off --workers 2 | grep -v "^  [0-9]*/"
"$PY" -u "$ROOT/detect.py" --think off --view thought --workers 2 | grep -v "^  [0-9]*/"
log "속마음 없이 판정 (27B, 새 발언만)"
LLM_MODEL=qwen3.8:27b OLLAMA_NUM_CTX=16384 LLM_CONCURRENCY=1 LLM_LOG=runs/calls_crossjudge.jsonl \
  "$PY" -u "$ROOT/label.py" --facts-only --out runs/labels_facts.jsonl --workers 1 | grep -v "^  [0-9]*/"
ollama stop qwen3.8:27b 2>/dev/null
log "분석"; "$PY" "$ROOT/analyze.py"; "$PY" "$ROOT/usage.py" >/dev/null; "$PY" "$ROOT/cost.py" --config "$ROOT/cost_config.json" >/dev/null; "$PY" "$ROOT/replay.py"
cd "$ROOT"; "$PY" make_notebook.py
log "WATCHED_ON_DONE"
