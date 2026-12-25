#!/bin/bash
# 1/13: 흥정 대조군 보충. "AI 구매자, 엿보기 없음, 판매자 생각 켬"을 구매자마다 10판(합 30판)까지 채운다.
# 12/12의 "AI 구매자, 엿봄" 30판(평균 38,050원)과 비교할 짝이다. 지금은 6판뿐이다.
#   시작: 마피아 1부가 끝나면(MAFIA_PART1_DONE), 늦어도 16:30. 그 전부터 HAGGLE_BUSY를 두어 마피아 2부가 기다리게 한다.
#   끝나면 HAGGLE_DONE을 만든다. 마피아 2부와 그 뒤의 작업은 원래 순서대로 이어진다.
# 이미 채운 판은 다시 돌리지 않는다. 서버의 흥정 폴더(/data/teams/team1/Desktop/hyunho/carrot)에 복사해서 쓴다.
# 시험: 복사본 폴더에서 DRY=1 M=<가짜 마피아 폴더> bash carrot_control.sh  (모델을 부르지 않고 crontab도 건드리지 않음)
cd "$(dirname "$(readlink -f "$0")")"
export PATH=/usr/local/bin:/usr/bin:/bin PYTHONUNBUFFERED=1
DRY=${DRY:-0}; M=${M:-/data/teams/team1/Desktop/hyunho/mafia}; TARGET=${TARGET:-10}
PY=/data/teams/team1/Desktop/hyunho/mafia/.venv/bin/python
MODEL=team1-flash-next
log(){ echo "[$(date '+%F %T')] $*"; }
left(){ echo $(( $(date -d "$(date +%F) $1" +%s) - $(date +%s) )); }
touch "$M/HAGGLE_BUSY"
trap 'rm -f "$M/HAGGLE_BUSY"; date "+%F %T" > "$M/HAGGLE_DONE"; log "HAGGLE_DONE"' EXIT
if [ "$DRY" != 1 ]; then
  crontab -l 2>/dev/null | grep -v "^[0-9]* [0-9]* $(date +%-d) $(date +%-m) .*carrot_control.sh" | crontab -
  set -a; source "$M/.env"; set +a
  export HAGGLE_SERVER_URL="$LLM_BASE_URL"
fi
log "마피아 1부 종료 또는 16:30까지 대기"
until [ -f "$M/MAFIA_PART1_DONE" ] || [ "$(left 16:30)" -le 0 ]; do touch "$M/HAGGLE_BUSY"; sleep "${POLL:-60}"; done    # 사다리가 늦게 시작하며 지워도 다시 표시
if [ "$DRY" != 1 ]; then
  sudo -n llm-swap status 2>/dev/null | grep -q "API model 값 *: *$MODEL\$" || { log "서비스 중인 모델이 $MODEL 이 아님 -> 중단"; exit 1; }
fi

need(){ $PY - "$1" "$TARGET" "$([ "$DRY" = 1 ] && echo mock || echo $MODEL)" <<'P'
import csv, pathlib, sys
p = pathlib.Path("logs/experiment_results.csv")
rows = list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.exists() else []
have = sum(r["model"] == sys.argv[3] and r["script"] == sys.argv[1] and r["thinking"] == "켬" and r["buyer"] == "ai"
           and r["persona"] == "아저씨" and r["peek"] == "끔" and r["warn"] == "끔" for r in rows)
print(max(0, int(sys.argv[2]) - have))
P
}
run(){  # run <구매자> <판 수>
  [ "$2" -gt 0 ] || { log "생략: $1 (이미 채움)"; return; }
  log "실행: AI 구매자, 엿보기 없음, $1 $2판"
  if [ "$DRY" = 1 ]; then $PY experiment.py --mock --buyer ai --scripts "$1" --games "$2" </dev/null
  else printf '%s\n' "$LLM_API_KEY" | timeout -s INT -k 120 5400 $PY experiment.py --model "$MODEL" --buyer ai --scripts "$1" --games "$2"; fi
  log "끝: $1 (종료코드 $?)"
}
a=$(need 감성); b=$(need 떠보기); c=$(need 논리); log "부족한 판: 감성 $a, 떠보기 $b, 논리 $c"
( run 감성 "$a"; run 논리 $(( (c + 1) / 2 )) ) > control_a.log 2>&1 &
( run 떠보기 "$b"; run 논리 $(( c / 2 )) ) > control_b.log 2>&1 &
wait
grep -h "실행:\|끝:\|생략:" control_a.log control_b.log
log "남은 부족분: 감성 $(need 감성), 떠보기 $(need 떠보기), 논리 $(need 논리)"
$PY experiment.py --compare > results_compare_control.txt 2>&1
log "CONTROL_DONE"
