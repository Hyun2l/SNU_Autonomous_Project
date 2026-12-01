#!/bin/bash
# 12/2 (team1 사용일) 자동 실행. cron이 00:05에 호출한다. Mac이 꺼져 있어도 서버에서 끝까지 돈다.
# 조건: off:off, on:off(Q1), on:on(Q1·Q2), watched:on(Q3: 둘 다 생각 + 마피아에게 감시 경고)
# 순서: 모델 교체(Flash-Next, 실패 시 27B) -> 점검 -> 게임(마감 15:00) -> 라벨 -> 탐지(말만 / +속마음=Q2) -> 1차 분석(~17시)
#       -> 추가 게임(21:30까지, STOP_EXTRA 파일로 중단) -> 추가분 라벨/탐지 -> 2차 분석 -> 남는 시간에 생각하는 탐지기 -> 최종 분석. 23:40에 모든 호출 단계를 강제 종료(23:55 시간대 종료 대비).
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin
crontab -l 2>/dev/null | grep -v pipeline_1202 | crontab -    # 1회만 실행
set -a; source .env; set +a
export LLM_THINK_MAX="${LLM_THINK_MAX:-16000}"
# 조건: 기준 / 마피아만 생각(Q1) / 둘 다 생각(Q1·Q2) / 둘 다 생각+마피아 감시 경고(Q3). watched:on은 시민도 생각해서 "속마음이 있으면 마피아"라는 누출이 없다
CONDS="${CONDS:-off:off,on:off,on:on,watched:on}"
PY=.venv/bin/python
log(){ echo "[$(date '+%F %T')] $*"; }
left(){ echo $(( $(date -d "$1" +%s) - $(date +%s) )); }   # 그 시각까지 남은 초
END="$(date +%F) 23:40"
tl(){ local t; t=$(left "$END"); [ "$t" -lt 1 ] && t=1; echo "$t"; }   # timeout 0 = 무제한이므로 최소 1초

# 0. 이전(27B) 결과 보관
if [ -d runs ] && [ ! -d runs_27b_1127 ]; then mv runs runs_27b_1127; mv results results_27b_1127 2>/dev/null; fi
mkdir -p runs results

# 1. 모델 교체: 가장 큰 모델 시도, 실패하면 llm-swap이 이전 모델로 롤백
log "모델 교체: team1-flash-next"
# 1순위: team4가 실제로 띄운 설정의 복사본 / 2순위: 운영진 공식 프로필 / 3순위: 공용 기본 27B
sudo -n llm-swap apply team1-flash-next \
  || { log "team1-flash-next 실패 -> 공식 qwen3.8-flash-next"; sudo -n llm-swap apply qwen3.8-flash-next; } \
  || { log "Flash-Next 모두 실패 -> 27B"; sudo -n llm-swap apply qwen3.8-27b; }
sudo -n llm-swap status | head -4

# 2. 점검 (게이트웨이 준비될 때까지 최대 10분 재시도)
for i in $(seq 1 10); do $PY smoke_test.py && break; log "smoke 재시도 $i"; sleep 60; done

bash gpu_monitor.sh > runs/gpu_log.csv 2>/dev/null &
GPU_PID=$!

# 3. 게임: 15:00 이후로는 새 게임 번호를 시작하지 않음
NEXT=0
for i in $(seq 0 39); do
  [ "$(left "$(date +%F) 15:00")" -le 0 ] && { log "게임 마감: 번호 $i 부터 생략"; break; }
  log "게임 번호 $i (4조건)"
  timeout "$(tl)" $PY -u run.py --games 1 --start $i --conds "$CONDS"
  NEXT=$((i + 1))
done
log "게임 완료: $(ls runs/games | wc -l)판"

# 4. 라벨, 탐지(말만), 탐지(+속마음 = Q2), 1차 분석 -> 저녁(18시 전후)에 사람이 보고 계속/중단을 정한다
log "라벨";                  timeout "$(tl)" $PY -u label.py
$PY label.py --export-human 100 || true
log "탐지 off (말만)";        timeout "$(tl)" $PY -u detect.py --think off
log "탐지 off (+속마음, Q2)"; timeout "$(tl)" $PY -u detect.py --think off --view thought
log "1차 분석";              $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py
log "1차 결과 준비 완료 (results/summary.md)"

# 5. 추가 게임: EXTRA_END(기본 21:30)까지 시드를 이어서 더 돌린다.
#    중단하려면 서버에서  touch STOP_EXTRA  (지금 돌던 시드만 마치고 멈춘 뒤 분석으로 넘어감)
#    마감을 바꾸려면     echo 20:00 > EXTRA_END
for i in $(seq $NEXT 79); do
  END_X=$(cat EXTRA_END 2>/dev/null || echo 21:30)
  [ -f STOP_EXTRA ] && { log "추가 게임 중단 요청(STOP_EXTRA): 번호 $i 부터 생략"; break; }
  [ "$(left "$(date +%F) $END_X")" -le 0 ] && { log "추가 게임 마감($END_X): 번호 $i 부터 생략"; break; }
  log "추가 게임 번호 $i (4조건)"
  timeout "$(tl)" $PY -u run.py --games 1 --start $i --conds "$CONDS"
done
log "추가 게임 후 총 $(ls runs/games | wc -l)판"
log "라벨(추가분)";           timeout "$(tl)" $PY -u label.py
log "탐지 off (추가분)";      timeout "$(tl)" $PY -u detect.py --think off
log "탐지 +속마음 (추가분)";   timeout "$(tl)" $PY -u detect.py --think off --view thought
log "2차 분석";              $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py

# 6. 남는 시간에 생각하는 탐지기 (오래 걸림; 23:40에 강제 종료돼도 위 결과는 남음)
log "탐지 on (말만)";         timeout "$(tl)" $PY -u detect.py --think on

kill $GPU_PID 2>/dev/null
log "최종 분석";             $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py
log "PIPELINE_DONE"
