#!/bin/bash
# 노트북을 껐다 켠 뒤 한 번 실행: 27B 추가분 후처리(게임은 더 안 돌림) -> 8B watched:on (게임은 다음날 08:00까지) -> 심판 교차검증
cd "$(dirname "$0")"
pgrep -x ollama >/dev/null || pgrep -f "Ollama.app" >/dev/null || open -a Ollama 2>/dev/null || (nohup ollama serve >/dev/null 2>&1 &)
for i in $(seq 1 30); do curl -s -m 3 localhost:11434/api/tags >/dev/null && break; sleep 2; done
curl -s -m 3 localhost:11434/api/tags >/dev/null || { echo "Ollama가 안 켜졌어요. Ollama 앱을 연 뒤 다시 실행하세요."; exit 1; }
# 강제 종료로 jsonl 마지막 줄이 잘렸으면 그 줄만 지운다 (이어하기가 깨지지 않게)
.venv/bin/python - <<'PY'
import json, glob
for f in glob.glob("mac_run_big/runs/*.jsonl") + glob.glob("experiments/*/runs/*.jsonl"):
    L = open(f, encoding="utf-8").read().splitlines(); ok = []
    for l in L:
        try: json.loads(l); ok.append(l)
        except Exception: print("잘린 줄 제거:", f)
    if len(ok) != len(L): open(f, "w", encoding="utf-8").write("\n".join(ok) + "\n")
PY
( cd mac_run_big && UNTIL="2026-12-01 00:00" nohup caffeinate -is bash extend_big.sh > extend_big.log 2>&1 < /dev/null & disown )
sleep 3
nohup caffeinate -is bash mac_watched_on.sh > mac_watched_on.log 2>&1 < /dev/null & disown
sleep 3
nohup caffeinate -is bash crossjudge.sh > crossjudge.log 2>&1 < /dev/null & disown
sleep 2; pgrep -fl "extend_big|crossjudge|mac_watched_on" | grep -v caffeinate
echo "재시작 완료. 진행 상황: tail -f mac_run_big/extend_big.log"
