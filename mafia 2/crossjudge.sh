#!/bin/bash
# 심판 검증 (Mac, Ollama). Mac 27B 추가 실험과 8B watched:on이 끝나면 자동으로 이어서 실행한다.
#  1) 27B Mac 최신 기록을 experiments/mac_27b 로 가져오고 일시정지 시간 보정
#  2) 속마음 없이 판정한 정답지 (qwen3.8:27b, --facts-only) -> runs/labels_facts.jsonl
#  3) 다른 계열 심판 (gemma2:27b) -> runs/labels_gemma2.jsonl
#  4) analysis.ipynb 다시 실행
# 심판 호출 기록은 실험 비용과 섞이지 않게 runs/calls_crossjudge.jsonl 에 따로 남긴다.
cd "$(dirname "$0")"
ROOT=$(pwd); PY="$ROOT/.venv/bin/python"
log(){ echo "[$(date '+%F %T')] $*"; }
EXPS="${EXPS:-server_flash_next mac_27b mac_8b server_27b_1127}"   # 앞쪽이 우선

until grep -q EXTEND_DONE mac_run_big/extend_big.log 2>/dev/null || ! pgrep -f extend_big.sh >/dev/null; do sleep 60; done
log "Mac 27B 추가 실험 종료 확인"
until grep -q WATCHED_ON_DONE mac_watched_on.log 2>/dev/null; do sleep 60; done
log "8B watched:on 종료 확인"
if [ -z "$SKIP_SYNC" ]; then   # 다시 돌릴 때는 SKIP_SYNC=1 (이미 가져오고 보정한 기록을 덮어쓰지 않게)
rsync -a mac_run_big/runs/ experiments/mac_27b/runs/ && rsync -a mac_run_big/results/ experiments/mac_27b/results/
"$PY" fix_pause.py experiments/mac_27b/runs
( cd experiments/mac_27b && "$PY" "$ROOT/cost.py" --config "$ROOT/cost_config.json" >/dev/null && "$PY" "$ROOT/usage.py" >/dev/null )  # 보정된 시간으로 다시
fi

export LLM_BACKEND=ollama LLM_CONCURRENCY=1 LLM_LOG=runs/calls_crossjudge.jsonl
log "속마음 없이 판정 (qwen3.8:27b)"
for e in $EXPS; do
  log "  $e"; ( cd "experiments/$e" && LLM_MODEL=qwen3.8:27b OLLAMA_NUM_CTX=16384 \
    "$PY" -u "$ROOT/label.py" --facts-only --out runs/labels_facts.jsonl --workers 1 | grep -v "^  [0-9]*/" )
done
ollama stop qwen3.8:27b 2>/dev/null

log "다른 계열 심판 (gemma2:27b)"
if curl -s -m 300 localhost:11434/api/chat -d '{"model":"gemma2:27b","think":false,"stream":false,"messages":[{"role":"user","content":"한 단어로 답하세요: 안녕"}],"options":{"num_predict":10,"num_ctx":8192}}' | grep -q '"done":true'; then
  for e in $EXPS; do
    log "  $e"; ( cd "experiments/$e" && LLM_MODEL=gemma2:27b OLLAMA_NUM_CTX=8192 LABEL_RK=2000 LABEL_CK=3500 \
      "$PY" -u "$ROOT/label.py" --out runs/labels_gemma2.jsonl --workers 1 | grep -v "^  [0-9]*/" )
  done
  ollama stop gemma2:27b 2>/dev/null
else
  log "gemma2:27b 호출 실패 -> 다른 계열 심판 생략"
fi

for e in $EXPS; do
  for f in labels_facts.jsonl labels_gemma2.jsonl; do
    [ -f "experiments/$e/runs/$f" ] && ( cd "experiments/$e" && echo "$e $f: $("$PY" "$ROOT/label.py" --out runs/labels.jsonl --agree runs/$f)" )
  done
done
log "노트북 다시 실행"; "$PY" make_notebook.py
log "CROSS_DONE"
