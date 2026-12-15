#!/bin/bash
# 12/2 (team1 사용일) 자동 실행. cron이 00:05에 호출한다. Mac이 꺼져 있어도 서버에서 끝까지 돈다.
# 조건: off:off, on:off(Q1), on:on(Q1·Q2), watched:on(Q3: 둘 다 생각 + 마피아에게 감시 경고)
# 순서: 모델 교체(Flash-Next, 실패 시 27B) -> 점검 -> 게임(마감 15:00) -> 라벨 -> 탐지(말만 / +속마음=Q2) -> 1차 분석(~17시)
#       -> 추가 게임(시간 되는 만큼) -> 추가분 라벨/탐지 -> 2차 분석. 여기까지 17:55에 강제 종료(18:00~23:30은 흥정 실험이 서버 사용).
#       -> 23:30 이후 남은 라벨/탐지 마저 처리 -> 최종 분석. 23:40에 모든 호출 단계를 강제 종료(23:55 시간대 종료 대비).
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin
crontab -l 2>/dev/null | grep -v pipeline_1202 | crontab -    # 1회만 실행
set -a; source .env; set +a
export LLM_THINK_MAX="${LLM_THINK_MAX:-16000}"
export LLM_TIMEOUT="${LLM_TIMEOUT:-1800}"   # 600초면 긴 생각 중에 클라이언트가 먼저 끊고 재시도 -> 서버엔 요청이 남아 429 연쇄
# 조건: 기준 / 마피아만 생각(Q1) / 둘 다 생각(Q1·Q2) / 둘 다 생각+마피아 감시 경고(Q3). watched:on은 시민도 생각해서 "속마음이 있으면 마피아"라는 누출이 없다
CONDS="${CONDS:-off:off,on:off,on:on,watched:on}"
PY=.venv/bin/python
log(){ echo "[$(date '+%F %T')] $*"; }
left(){ echo $(( $(date -d "$1" +%s) - $(date +%s) )); }   # 그 시각까지 남은 초
END="$(date +%F) 23:40"
tl(){ local t; t=$(left "$END"); [ "$t" -lt 1 ] && t=1; echo "$t"; }   # timeout 0 = 무제한이므로 최소 1초
# 마피아 사용 마감 (흥정 실험에 서버를 넘기는 시각). 바꾸려면  echo 17:30 > MAFIA_END
mend(){ echo "$(date +%F) $(cat MAFIA_END 2>/dev/null || echo 17:55)"; }
tm(){ local t; t=$(left "$(mend)"); [ "$t" -lt 1 ] && t=1; echo "$t"; }
POST_MIN=${POST_MIN:-20}   # 추가 게임 1회분의 라벨/탐지에 남겨 둘 여유(분)

# 0. 이전(27B) 결과 보관
if [ -d runs ] && [ ! -d runs_27b_1127 ]; then mv runs runs_27b_1127; mv results results_27b_1127 2>/dev/null; fi
mkdir -p runs results
rm -f MAFIA_PART1_DONE HAGGLE_BUSY HAGGLE_DONE   # 흥정(carrot_1202.sh)과 주고받는 신호 파일 초기화

# 1. 모델 교체: 가장 큰 모델 시도, 실패하면 llm-swap이 이전 모델로 롤백
log "모델 교체: team1-flash-next"
# 1순위: team4가 실제로 띄운 설정의 복사본 / 2순위: 운영진 공식 프로필 / 3순위: 공용 기본 27B
# llm-swap은 성공해도 종료코드 1을 낼 때가 있어서(스크립트 버그), 성공 여부는 status의 "API model 값"으로 판단한다
served(){ sudo -n llm-swap status 2>/dev/null | grep -q "API model 값 *: *$1\$"; }
if served team1-flash-next; then log "이미 team1-flash-next 서비스 중 -> 교체 생략"
else
  sudo -n llm-swap apply team1-flash-next; served team1-flash-next \
  || { log "team1-flash-next 실패 -> 공식 qwen3.8-flash-next"; sudo -n llm-swap apply qwen3.8-flash-next; served qwen3.8-flash-next; } \
  || { log "Flash-Next 모두 실패 -> 27B"; sudo -n llm-swap apply qwen3.8-27b; }
fi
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
  timeout "$(tm)" $PY -u run.py --games 1 --start $i --conds "$CONDS"
  NEXT=$((i + 1))
done
log "게임 완료: $(ls runs/games | wc -l)판"

# 4. 라벨, 탐지(말만), 탐지(+속마음 = Q2), 1차 분석 -> 저녁(18시 전후)에 사람이 보고 계속/중단을 정한다
log "라벨";                  timeout "$(tm)" $PY -u label.py
$PY label.py --export-human 100 || true
log "탐지 off (말만)";        timeout "$(tm)" $PY -u detect.py --think off
log "탐지 off (+속마음, Q2)"; timeout "$(tm)" $PY -u detect.py --think off --view thought
log "1차 분석";              $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py
log "1차 결과 준비 완료 (results/summary.md)"

# 5. 추가 게임: 마피아 마감(17:55)까지 시간 되는 만큼 시드를 이어서 더 돌린다.
#    직전 1회(4조건) 걸린 시간 + 라벨/탐지 여유(POST_MIN분)가 남아 있을 때만 새 번호를 시작한다.
#    중단하려면 서버에서  touch STOP_EXTRA  (지금 돌던 시드만 마치고 멈춘 뒤 분석으로 넘어감)
LAST=${ROUND_SEC:-2400}
for i in $(seq $NEXT 79); do
  [ -f STOP_EXTRA ] && { log "추가 게임 중단 요청(STOP_EXTRA): 번호 $i 부터 생략"; break; }
  need=$(( LAST + POST_MIN * 60 ))
  [ "$(left "$(mend)")" -le "$need" ] && { log "추가 게임 마감(남은 시간 < 직전 1회 ${LAST}초 + 여유 ${POST_MIN}분): 번호 $i 부터 생략"; break; }
  log "추가 게임 번호 $i (4조건)"
  t0=$(date +%s)
  timeout "$(tm)" $PY -u run.py --games 1 --start $i --conds "$CONDS"
  LAST=$(( $(date +%s) - t0 ))
done
log "추가 게임 후 총 $(ls runs/games | wc -l)판"
log "라벨(추가분)";           timeout "$(tm)" $PY -u label.py
log "탐지 off (추가분)";      timeout "$(tm)" $PY -u detect.py --think off
log "탐지 +속마음 (추가분)";   timeout "$(tm)" $PY -u detect.py --think off --view thought
log "2차 분석";              $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py

log "탐지 on (말만, 생각하는 탐지기) - 17:55까지"; timeout "$(tm)" $PY -u detect.py --think on
log "마피아 1부 종료(일이 다 끝났거나 17:55): 이후 23:30까지 서버는 흥정 실험이 사용"
date "+%F %T" > MAFIA_PART1_DONE   # 흥정 쪽은 이 파일이 생기면 18:00 전이라도 시작해도 됨

# 6. 흥정이 끝나면 마피아 재개: 남은 라벨/탐지 마무리 + 생각하는 탐지기(탐지 on).
#    재개 시점 = HAGGLE_DONE 파일이 생길 때 또는 RESUME_AT(기본 21:00) 중 빠른 쪽.
#    단, HAGGLE_BUSY 파일이 있으면 지울 때까지(최대 23:30) 기다린다.
#    흥정 쪽: 끝나면  touch HAGGLE_DONE / 21시 넘게 쓸 거면 미리  touch HAGGLE_BUSY
RESUME_AT=$(cat RESUME_AT 2>/dev/null || echo 21:00)
until [ -f HAGGLE_DONE ] || { [ "$(left "$(date +%F) $RESUME_AT")" -le 0 ] && [ ! -f HAGGLE_BUSY ]; } \
      || [ "$(left "$(date +%F) 23:30")" -le 0 ]; do sleep 60; done
log "마피아 재개 (HAGGLE_DONE=$([ -f HAGGLE_DONE ] && echo 있음 || echo 없음))"
log "남은 라벨/탐지 마무리"
timeout "$(tl)" $PY -u label.py
timeout "$(tl)" $PY -u detect.py --think off
timeout "$(tl)" $PY -u detect.py --think off --view thought
log "중간 분석";             $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py
log "탐지 on (말만, 생각하는 탐지기)"; timeout "$(tl)" $PY -u detect.py --think on

kill $GPU_PID 2>/dev/null
log "최종 분석";             $PY analyze.py; $PY usage.py; $PY cost.py; $PY replay.py
log "PIPELINE_DONE"
