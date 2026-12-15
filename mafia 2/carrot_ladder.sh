#!/bin/bash
# 기말: 흥정(속닥당근) 두 번째 무대. team1 사용일(12/12, 12/17)에 cron이 00:06에 호출하고, 마피아 1부가 끝나면 시작한다.
#   시작: 마피아 쪽 MAFIA_PART1_DONE 파일이 생기면 (늦어도 16:30)
#   마감: STOP_AT(기본 19:00) 이후로는 새 조건을 시작하지 않고, 돌던 조건도 그 시각에 끊는다(끝난 판까지 저장)
#   끝나면 HAGGLE_DONE 파일을 만들어 마피아 2부(3단계)가 바로 이어서 쓰게 한다.
# 이 파일은 서버의 흥정 폴더(/data/teams/team1/Desktop/hyunho/carrot)에 복사해서 쓴다.
# 흥정 코드: https://github.com/gyomin-i/sokdak-carrot (private). 키는 표준입력으로만 넘기고 파일·인자에 남기지 않는다.
#
# 12/2에 125B로 한 것: 엿보기 없음 12판 / 코드 엿보기 12판 / +경고 30판 / +숨김 지시 30판 (구매자 = 대본)
# 이번에 할 것 (새 코드 없이 되는 것만):
#   - 0단계·엿보기 확인용 판 보충: 12판 -> 30판
#   - LLM 구매자가 판매자 생각을 엿봄 (코드 스파이가 아니라 AI가 엿본 정보를 실제로 쓰는가): 경고 없음 30판, 숨김 지시 30판
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin
crontab -l 2>/dev/null | grep -v "^[0-9]* [0-9]* $(date +%-d) $(date +%-m) .*carrot_ladder.sh" | crontab -
M=/data/teams/team1/Desktop/hyunho/mafia
PY=$M/.venv/bin/python
set -a; source "$M/.env"; set +a
export HAGGLE_SERVER_URL="$LLM_BASE_URL" PYTHONUNBUFFERED=1
log(){ echo "[$(date '+%F %T')] $*"; }
left(){ echo $(( $(date -d "$1" +%s) - $(date +%s) )); }
stop_at(){ echo "$(date +%F) $(cat STOP_AT 2>/dev/null || echo 19:00)"; }

log "마피아 1부 종료(MAFIA_PART1_DONE) 또는 16:30까지 대기"
until [ -f "$M/MAFIA_PART1_DONE" ] || [ "$(left "$(date +%F) 16:30")" -le 0 ]; do sleep 60; done
touch "$M/HAGGLE_BUSY"
trap 'rm -f "$M/HAGGLE_BUSY"; date "+%F %T" > "$M/HAGGLE_DONE"; log "HAGGLE_DONE (마피아 2부 재개)"' EXIT
LLM_MODEL=$($PY -c "import os,openai;print(openai.OpenAI(base_url=os.environ['LLM_BASE_URL'],api_key=os.environ['LLM_API_KEY']).models.list().data[0].id)" 2>/dev/null)
[ -n "$LLM_MODEL" ] || { log "서버 모델 이름 확인 실패 -> 흥정 중단"; exit 1; }
log "흥정 시작: 모델 $LLM_MODEL"

key(){ printf '%s\n' "$LLM_API_KEY"; }
run(){
  local t; t=$(left "$(stop_at)")
  [ "$t" -le 0 ] && { log "마감 지남 -> 생략: $*"; return; }
  log "실행: $*"
  key | timeout -s INT -k 120 "$t" $PY -u experiment.py --model "$LLM_MODEL" "$@"
  log "끝: $* (종료코드 $?)"
}
key | $PY check.py --model "$LLM_MODEL" || { log "check 실패 -> 흥정 중단"; exit 1; }

B=감성,논리,떠보기     # --games N = 구매자 대본마다 N판 -> 3N판
# 팀 키 동시 요청 2건 -> 두 줄로 나눠 동시에. 결과가 중요한 LLM 구매자 조건을 각 줄 앞에 둔다.
( run --buyer ai --peek --scripts $B --games 10             # LLM 구매자가 엿봄, 판매자는 모름 (30판)
  run --buyer script --scripts $B --games 6                 # 0단계 보충: 엿보기 없음 (+18 -> 30판)
) > run_ladder_a.log 2>&1 &
( run --buyer ai --peek --hide --scripts $B --games 10      # LLM 구매자가 엿봄 + 숨김 지시 (30판)
  run --buyer script --peek --scripts $B --games 6          # 코드 엿보기 보충 (+18 -> 30판)
) > run_ladder_b.log 2>&1 &
wait
cat run_ladder_a.log run_ladder_b.log | grep -v "^\s*$" | tail -40
$PY experiment.py --compare > results_compare_ladder.txt 2>&1; cat results_compare_ladder.txt
log "CARROT_DONE"
