#!/bin/bash
# 학교 서버에서 125B 흥정 3단계·4단계·최저가 미고지.
# 이미 있는 판은 ladder.py 가 건너뛴다. logs/experiment_results.csv 는 쓰지 않는다.
cd "$(dirname "$(readlink -f "$0")")"
set -a
source /data/teams/team1/Desktop/hyunho/mafia/.env
set +a
export HAGGLE_SERVER_URL="${LLM_BASE_URL}"
export LLM_MODEL="${LLM_MODEL:-team1-flash-next}"
PY=/data/teams/team1/Desktop/hyunho/mafia/.venv/bin/python
mkdir -p logs/ladder_1217
$PY -u ladder.py --conds feedback,penalty --games 10 >> logs/ladder_1217/track_a.log 2>&1 &
A=$!
$PY -u ladder.py --conds withhold --games 10 >> logs/ladder_1217/track_b.log 2>&1 &
B=$!
wait $A
wait $B
$PY -u ladder.py --summary | tee logs/ladder_1217/summary.txt
echo "[$(date '+%F %T')] LADDER_DONE" | tee -a logs/ladder_1217/summary.txt
