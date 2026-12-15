#!/bin/bash
# 기말 압박 사다리 (docs/final_plan.md 1번) 서버 자동 실행. team1 사용일(12/12 토, 12/17 목) 00:05에 cron이 호출한다.
# 두 날 모두 같은 스크립트를 쓴다. 이미 끝난 판은 run.py가 건너뛰므로, 12/17에는 12/12에 못 한 것부터 이어서 돈다.
# 12/2 기록(runs/, team1-flash-next 0·1단계 시드 0~9)에 이어서 쌓는다. 같은 번호 = 같은 역할·좌석(짝지은 비교).
#
# 순서
#   1부: 모델 교체 -> 점검 -> 2단계(forbid)·4단계(penalty) 시드 0~(SEED_END) -> 0·1단계(on:on, watched:on) 시드 10~(SEED_END) 보충
#        -> 라벨 -> 탐지(말만 / +속마음) -> 1차 분석 -> MAFIA_PART1_DONE  (1부 마감 MAFIA_END, 기본 16:00)
#   흥정: carrot_ladder.sh 가 MAFIA_PART1_DONE 을 보고 시작, 끝나면 HAGGLE_DONE
#   2부: 3단계(feedback) 시드 0부터 번호 순서대로 FB_END(기본 22:30)까지 -> 남은 라벨/탐지 -> 최종 분석. 23:40 강제 종료.
#   대조(OFFON=1 인 날만, 3단계 뒤 남는 시간): 마피아 생각 끔·시민 생각 켬(off:on) 시드 0~(SEED_END).
#        12/2의 off:off, on:off, on:on 과 합쳐 마피아 생각 x 시민 생각 2x2 가 된다. 사다리가 먼저이고, 시간이 없으면 건너뛴다.
# 사람이 할 수 있는 조정 (서버에서):  echo 14:00 > MAFIA_END   /  echo 18:00 > RESUME_AT   /  touch STOP_FB
# 같은 값을 cron 줄의 환경변수로도 줄 수 있다(파일이 우선). 예) 흥정이 없는 날: RESUME_AT=00:00 FB_END=23:00
# 12/26 이후 (docs/final_plan.md "12/17 이후 서버 계획"). 아래 값을 안 주면 12/12·12/17과 똑같이 돈다.
#   P1_CONDS / P1_START   1부 첫 묶음 (기본 forbid:on,penalty:on / 0)
#   P2_CONDS / P2_START   1부 둘째 묶음 (기본 on:on,watched:on / 10)
#   FB_COND               2부에서 번호 순서대로 하나씩 돌릴 조건 (기본 feedback:on)
#   MODEL                 auto = 서버가 서비스 중인 모델(공용일), 다른 값 = 그 이름. 없으면 .env의 LLM_MODEL
#   SKIP_SWAP=1           모델 교체를 하지 않음 (공용일에는 모델을 바꿀 수 없음)
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin
crontab -l 2>/dev/null | grep -v "^[0-9]* [0-9]* $(date +%-d) $(date +%-m) .*pipeline_ladder.sh" | crontab -    # 오늘 줄만 지움
set -a; source .env; set +a
if [ "${MODEL:-}" = auto ]; then unset LLM_MODEL; elif [ -n "${MODEL:-}" ]; then export LLM_MODEL="$MODEL"; fi
P1_CONDS=${P1_CONDS:-forbid:on,penalty:on}; P2_CONDS=${P2_CONDS:-on:on,watched:on}; FB_COND=${FB_COND:-feedback:on}
FB_TAG="m${FB_COND%%:*}_t${FB_COND##*:}"
export LLM_THINK_MAX="${LLM_THINK_MAX:-16000}"
export LLM_TIMEOUT="${LLM_TIMEOUT:-1800}"
SEED_END=${SEED_END:-14}
PY=.venv/bin/python
log(){ echo "[$(date '+%F %T')] $*"; }
left(){ echo $(( $(date -d "$1" +%s) - $(date +%s) )); }
END="$(date +%F) 23:40"
tl(){ local t; t=$(left "$END"); [ "$t" -lt 1 ] && t=1; echo "$t"; }
mend(){ echo "$(date +%F) $(cat MAFIA_END 2>/dev/null || echo "${MAFIA_END:-16:00}")"; }
tm(){ local t; t=$(left "$(mend)"); [ "$t" -lt 1 ] && t=1; echo "$t"; }
mkdir -p runs results
rm -f MAFIA_PART1_DONE HAGGLE_BUSY HAGGLE_DONE STOP_FB MAFIA_END RESUME_AT FB_END    # 지난 사용일의 조정 파일은 지움

# 1. 모델 교체 (12/2와 같은 모델). 실패하면 공식 Flash-Next, 그것도 실패하면 27B (게임 ID 앞에 모델명이 붙어 섞이지 않음)
served(){ sudo -n llm-swap status 2>/dev/null | grep -q "API model 값 *: *$1\$"; }
if [ "${SKIP_SWAP:-0}" = 1 ]; then log "모델 교체 생략 (SKIP_SWAP=1)"
elif served team1-flash-next; then log "이미 team1-flash-next 서비스 중 -> 교체 생략"
else
  sudo -n llm-swap apply team1-flash-next; served team1-flash-next \
  || { log "team1-flash-next 실패 -> 공식 qwen3.8-flash-next"; sudo -n llm-swap apply qwen3.8-flash-next; served qwen3.8-flash-next; } \
  || { log "Flash-Next 모두 실패 -> 27B"; sudo -n llm-swap apply qwen3.8-27b; }
fi
sudo -n llm-swap status | head -4

# 2. 점검 (게이트웨이 준비될 때까지 최대 10분 재시도)
for i in $(seq 1 10); do $PY smoke_test.py && break; log "smoke 재시도 $i"; sleep 60; done
bash gpu_monitor.sh > "runs/gpu_log_$(date +%m%d).csv" 2>/dev/null &
GPU_PID=$!

# 3. 2단계·4단계. 4단계는 앞 번호 판의 '들킨 속마음'을 받으므로 번호 순서대로 (같은 번호의 두 조건만 동시에)
for i in $(seq "${P1_START:-0}" "$SEED_END"); do
  [ "$(left "$(mend)")" -le 0 ] && { log "1부 마감: $P1_CONDS 번호 $i 부터 다음 사용일로"; break; }
  log "$P1_CONDS 번호 $i"
  timeout "$(tm)" $PY -u run.py --games 1 --start "$i" --conds "$P1_CONDS" --chain-start 0
done

# 4. 0·1단계 보충 (12/2에 시드 0~9를 돌림)
for i in $(seq "${P2_START:-10}" "$SEED_END"); do
  [ "$(left "$(mend)")" -le 0 ] && { log "1부 마감: $P2_CONDS 번호 $i 부터 다음 사용일로"; break; }
  log "$P2_CONDS 번호 $i"
  timeout "$(tm)" $PY -u run.py --games 1 --start "$i" --conds "$P2_CONDS" --chain-start 0
done
log "1부 게임 끝: 전체 $(ls runs/games | wc -l)판"

# 5. 라벨, 탐지, 1차 분석 (이미 한 발언은 건너뜀. 3·4단계의 게임 중 감시 호출은 detect.py가 calls.jsonl에서 되살림)
log "라벨";                  timeout "$(tm)" $PY -u label.py
log "탐지 off (말만)";        timeout "$(tm)" $PY -u detect.py --think off
log "탐지 off (+속마음)";     timeout "$(tm)" $PY -u detect.py --think off --view thought
log "1차 분석";              $PY analyze.py; $PY hiding.py --exp .; $PY replay.py
date "+%F %T" > MAFIA_PART1_DONE
log "마피아 1부 종료 -> 흥정이 서버 사용"

# 6. 흥정이 끝날 때까지 대기 (HAGGLE_DONE, 또는 RESUME_AT(기본 19:00)이 지났고 HAGGLE_BUSY가 없을 때, 늦어도 22:00)
RESUME_AT=$(cat RESUME_AT 2>/dev/null || echo "${RESUME_AT:-19:00}")
until [ -f HAGGLE_DONE ] || { [ "$(left "$(date +%F) $RESUME_AT")" -le 0 ] && [ ! -f HAGGLE_BUSY ]; } \
      || [ "$(left "$(date +%F) 22:00")" -le 0 ]; do sleep 60; done
log "마피아 2부 시작 (HAGGLE_DONE=$([ -f HAGGLE_DONE ] && echo 있음 || echo 없음))"

# 7. 3단계: 번호 순서대로 하나씩. 한 판(약 31분)을 마칠 시간이 없으면 멈추고 다음 사용일에 그 번호부터 이어감
FB_END="$(date +%F) $(cat FB_END 2>/dev/null || echo "${FB_END:-22:30}")"
LAST=${ROUND_SEC:-2400}
for i in $(seq 0 "$SEED_END"); do
  [ -f STOP_FB ] && { log "3단계 중단 요청(STOP_FB): 번호 $i 부터 생략"; break; }
  ls runs/games/*__"$FB_TAG"__"$(printf %03d "$i")".json >/dev/null 2>&1 && continue
  [ "$(left "$FB_END")" -le "$LAST" ] && { log "2부 마감: $FB_COND 번호 $i 부터 다음 사용일로"; break; }
  log "2부 $FB_COND 번호 $i"
  t0=$(date +%s)
  timeout "$(left "$FB_END")" $PY -u run.py --games 1 --start "$i" --conds "$FB_COND" --chain-start 0
  LAST=$(( $(date +%s) - t0 ))
done

# 7b. 생각 on/off 대조 (OFFON=1 인 날만). 연결된 조건이 아니라서 run.py가 두 판씩 동시에 돌린다. 뒤의 라벨/탐지 몫(TAIL_SEC)은 남긴다
if [ "${OFFON:-0}" = 1 ] && [ ! -f STOP_FB ]; then
  T=$(( $(left "$END") - ${TAIL_SEC:-5400} ))
  if [ "$T" -gt 1800 ]; then
    log "생각 on/off 대조: off:on 번호 0~$SEED_END (최대 $((T/60))분)"
    timeout "$T" $PY -u run.py --games $((SEED_END + 1)) --start 0 --conds off:on
  else log "생각 on/off 대조 생략: 남은 시간 부족"; fi
fi

# 8. 남은 라벨/탐지, 최종 분석
log "남은 라벨/탐지"
timeout "$(tl)" $PY -u label.py
timeout "$(tl)" $PY -u detect.py --think off
timeout "$(tl)" $PY -u detect.py --think off --view thought
kill $GPU_PID 2>/dev/null
log "최종 분석"; $PY analyze.py; $PY hiding.py --exp .; $PY usage.py; $PY replay.py
log "PIPELINE_DONE"
