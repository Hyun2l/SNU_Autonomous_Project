#!/bin/bash
# 낮 1일차 다시 돌리기를 먼저 돌리고, 끝나면 같은 환경변수로 pipeline_ladder.sh를 이어서 돌린다.
# cron: 12/26, 1/13 (mafia/, 125B), 1/1, 1/2 (mafia27/, 27B). 로그는 pipeline_MMDD.log 하나에 같이 쓴다(뒤 작업이 PIPELINE_DONE을 여기서 찾음).
#   REPLAY_END  이 시각까지만 (기본 13:00). 못 끝낸 것은 다음 사용일에 이어서 돈다.
# 다시 돌리기가 실패해도 사다리는 반드시 이어진다.
# 시험: DRY=1 FAKE_LLM=1 PY=python3 (모델 교체, 점검, crontab을 건드리지 않음)
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin
log(){ echo "[$(date '+%F %T')] $*"; }
REPLAY_END=${REPLAY_END:-13:00}; PY=${PY:-.venv/bin/python}; WANT=team1-flash-next
rm -f MAFIA_PART1_DONE HAGGLE_DONE    # 지난 사용일의 표시. 남아 있으면 흥정이 바로 시작한다
(
  ok=1
  if [ "${DRY:-0}" != 1 ]; then
    crontab -l 2>/dev/null | grep -v "^[0-9]* [0-9]* $(date +%-d) $(date +%-m) .*day_replay.sh" | crontab -    # 오늘 줄만 지움
    set -a; source .env; set +a
    if [ "${MODEL:-}" = auto ]; then unset LLM_MODEL; elif [ -n "${MODEL:-}" ]; then export LLM_MODEL="$MODEL"; fi
    if [ "${SKIP_SWAP:-0}" != 1 ]; then
      served(){ sudo -n llm-swap status 2>/dev/null | grep -q "API model 값 *: *$WANT\$"; }
      served || sudo -n llm-swap apply "$WANT"
      served || { log "$WANT 준비 실패 -> 다시 돌리기 생략"; ok=0; }
    fi
    if [ $ok = 1 ]; then
      ok=0
      for i in $(seq 1 10); do $PY smoke_test.py && { ok=1; break; }; log "smoke 재시도 $i"; sleep 60; done
    fi
  fi
  export LLM_THINK_MAX="${LLM_THINK_MAX:-16000}" LLM_TIMEOUT="${LLM_TIMEOUT:-1800}"
  T=$(( $(date -d "$(date +%F) $REPLAY_END" +%s) - $(date +%s) ))
  if [ $ok = 1 ] && [ "$T" -gt 0 ]; then
    log "낮 1일차 다시 돌리기 (${REPLAY_END}까지)"
    timeout -k 60 $(( T + 600 )) $PY -u day_replay.py --until "$REPLAY_END"
    log "REPLAY_DONE (종료코드 $?)"
  else log "다시 돌리기 생략"; fi
)
exec bash "${NEXT:-pipeline_ladder.sh}"
