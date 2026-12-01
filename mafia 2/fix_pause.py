"""일시정지로 부풀려진 시간 기록 보정 (Mac 27B, 2026-11-30 20:42~22:57, 8077초 멈춤).

멈춘 동안 진행 중이던 호출 1건과 그 게임의 소요 시간에 멈춘 시간이 그대로 들어갔다.
같은 명령을 여러 번 실행해도 한 번만 보정된다 (paused_seconds 표시로 확인).

  python fix_pause.py experiments/mac_27b/runs
"""
import json
import sys
from pathlib import Path

PAUSED = 8077.0
GAME = "qwen3.8_27b__mon_toff__000"
TAG = f"{GAME}:night:지호"


def main(runs):
    runs = Path(runs)
    g = runs / "games" / f"{GAME}.json"
    if g.exists():
        d = json.loads(g.read_text(encoding="utf-8"))
        if "paused_seconds" not in d:
            d["seconds"] -= PAUSED
            d["paused_seconds"] = PAUSED
            g.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"게임 시간 보정: {GAME} -> {d['seconds']:.0f}s")
    c = runs / "calls.jsonl"
    if c.exists():
        rows = [json.loads(l) for l in c.open(encoding="utf-8")]
        n = 0
        for r in rows:
            if r.get("tag") == TAG and "paused_seconds" not in r and (r.get("latency") or 0) > PAUSED:
                r["latency"] -= PAUSED
                r["paused_seconds"] = PAUSED
                n += 1
        if n:
            c.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"호출 지연 보정: {n}건")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "runs")
