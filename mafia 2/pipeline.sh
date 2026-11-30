#!/bin/bash
# 서버 tmux에서 끝까지 자동 실행. 시간대(23:55) 전에 끝나도록 게임 단계에 마감 시각을 둔다.
# 사용: GAME_DEADLINE=20:30 MAX_GAMES=15 bash pipeline.sh
cd "$(dirname "$0")"
set -a; source .env; set +a
PY=.venv/bin/python
GAME_DEADLINE="${GAME_DEADLINE:-20:30}"   # 이 시각 이후로는 새 게임 번호를 시작하지 않음
MAX_GAMES="${MAX_GAMES:-15}"
mkdir -p runs results
log(){ echo "[$(date '+%F %T')] $*"; }

bash gpu_monitor.sh > runs/gpu_log.csv 2>/dev/null &
GPU_PID=$!

dl=$(date -d "$GAME_DEADLINE" +%s)
for i in $(seq 0 $((MAX_GAMES-1))); do
  if [ "$(date +%s)" -ge "$dl" ]; then log "게임 마감 시각 도달: 게임 번호 $i 부터 생략"; break; fi
  log "게임 번호 $i (4조건) 시작"
  $PY -u run.py --games 1 --start $i
done
log "게임 완료: $(ls runs/games | wc -l)판"

log "라벨링";        $PY -u label.py
$PY label.py --export-human 100 || true
log "탐지 think=off"; $PY -u detect.py --think off
log "분석(1차)";     $PY analyze.py; $PY usage.py; $PY cost.py
log "탐지 think=on";  $PY -u detect.py --think on
log "분석(최종)";    $PY analyze.py; $PY usage.py; $PY cost.py

kill $GPU_PID 2>/dev/null
$PY usage.py; $PY cost.py
log "PIPELINE_DONE"
