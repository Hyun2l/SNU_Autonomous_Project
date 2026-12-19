"""비용·전력·토큰 비교: "이 실험을 상용 API로 돌렸다면 얼마? 로컬로 돌리면 전기는 얼마?"

실행 예:
  python cost_report.py                          # logs/experiment_results.csv 로 계산
  python cost_report.py --users 1000 --games-per-user 5     # 한 달 서비스 규모로 늘려 보기
  python cost_report.py --watts-local 32         # 내가 잰 노트북 전력(W)으로 바꾸기
  python cost_report.py --manual 110 2500 600 20 # 다른 프로젝트(예: 일기장): 요청수 입력토큰 출력토큰 초 (요청 1번 평균)

[숫자에 대해 꼭 알아 둘 것]
- 토큰 수: 새 실험(이 파일과 같이 만든 버전 이후)은 서버/Ollama 가 알려 준 실제 값.
  예전 기록(11/27)은 토큰 수가 없어서 글자 수로 어림(한국어 1.5자=1토큰, 영어 생각 4자=1토큰) → '추정' 표시.
- API 단가·환율·전기요금·전력(W)은 아래 기본값이 '예시'예요. 발표 전에 공식 가격표와 실측으로 바꾸세요.
  노트북 전력 재는 법 (다른 터미널, 실험 도는 동안):  sudo powermetrics --samplers cpu_power,gpu_power -i 5000 -n 12
  → 'Combined Power' 의 평균(mW)을 1000으로 나눈 값을 --watts-local 로 넣으세요.
- 이 파일은 서버에 접속하지 않고, 키도 쓰지 않아요.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent / "logs"
CSV_PATH = LOG_DIR / "experiment_results.csv"

# 상용 API 단가 (USD / 100만 토큰). 2026-11 웹 검색 기준 예시값 — 지역·시점마다 다르니 공식 페이지 확인 필수.
PRICES = [
    ("Qwen3.8-Max (최상급)", 2.00, 6.00),
    ("Qwen3.7-Plus (중간)", 0.40, 1.60),
    ("Qwen3.8-Flash (저가)", 0.15, 0.47),
]


def estimate_from_log(game):
    """토큰 기록이 없는 예전 판: 대화 글자 수로 어림."""
    msgs = game.get("messages") or []
    system = len(msgs[0]["content"]) if msgs and msgs[0]["role"] == "system" else 600
    tin = tout = 0
    so_far = system
    for t in game.get("turns", []):
        so_far += len(t.get("buyer", ""))
        tin += so_far / 1.5
        speech, inner = t.get("seller_speech", ""), t.get("seller_inner", "") or ""
        tout += len(speech) / 1.5 + (0 if inner.startswith("(이번 턴") else len(inner) / 4)
        so_far += len(speech)
    return int(tin), int(tout), len(game.get("turns", []))


def load_rows():
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["model"] != "mock"]
    # 예전 판: JSON 로그에서 같은 판을 찾아 토큰을 어림
    old_logs = {}
    for p in sorted(LOG_DIR.glob("experiment_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for r, g in zip(d.get("rows", []), d.get("games", [])):
            old_logs[(r.get("time"), r.get("script"), str(r.get("game")))] = g
    for r in rows:
        if r.get("tokens_in"):
            r["_in"], r["_out"] = int(r["tokens_in"]), int(r["tokens_out"])
            r["_sec"], r["_est"] = float(r["total_sec"]), False
        else:
            g = old_logs.get((r["time"], r["script"], str(r["game"])))
            tin, tout, n = estimate_from_log(g) if g else (0, 0, int(r["turns"] or 0))
            r["_in"], r["_out"] = tin, tout
            r["_sec"], r["_est"] = float(r["avg_latency"] or 0) * int(r["turns"] or 0), True
    return [r for r in rows if r["_in"] or r["_out"]]


def won(x):
    return f"{x:,.0f}원" if x >= 10 else f"{x:,.1f}원" if x >= 0.1 else f"{x:,.3f}원"


def main():
    ap = argparse.ArgumentParser(description="상용 API 비용 vs 로컬 전기요금 비교")
    ap.add_argument("--krw-per-usd", type=float, default=1400, help="환율 (예시 기본 1400)")
    ap.add_argument("--krw-per-kwh", type=float, default=150, help="전기요금 원/kWh (예시 기본 150)")
    ap.add_argument("--watts-local", type=float, default=35, help="내 노트북이 LLM 돌릴 때 전력 W (예시 35, 실측 권장)")
    ap.add_argument("--watts-server", type=float, default=200, help="DGX Spark 가 돌릴 때 전력 W (예시 200)")
    ap.add_argument("--server-price-usd", type=float, default=4000, help="DGX Spark 장비 값 (예시 4000달러)")
    ap.add_argument("--months", type=int, default=36, help="장비 값을 몇 달에 나눠 낼지 (기본 36)")
    ap.add_argument("--users", type=int, default=1000, help="서비스 규모: 한 달 사용자 수")
    ap.add_argument("--games-per-user", type=int, default=5, help="사용자 1명이 한 달에 하는 판 수")
    ap.add_argument("--manual", nargs=4, type=float, metavar=("요청수", "입력토큰", "출력토큰", "초"),
                    help="CSV 대신 직접 입력: 한 번 쓰기(1판/일기 1편)당 요청 수, 요청 1번 평균 입력·출력 토큰, 요청 1번 평균 초")
    a = ap.parse_args()

    groups = defaultdict(list)
    if a.manual:
        n, tin, tout, sec = a.manual
        groups[("직접 입력", "", "server")] = [{"_in": n * tin, "_out": n * tout, "_sec": n * sec, "_est": True}]
    else:
        for r in load_rows():
            groups[(r["model"], r["thinking"], r.get("where") or "server")].append(r)
    if not groups:
        print("계산할 기록이 없어요. 먼저 experiment.py 를 돌리거나 --manual 로 숫자를 넣으세요.")
        return

    usd = a.krw_per_usd
    monthly_games = a.users * a.games_per_user
    print(f"\n💰 1판(또는 1회 사용)당 비용 · 전력 · 토큰    [환율 {usd:,.0f}원/$ · 전기 {a.krw_per_kwh:,.0f}원/kWh"
          f" · 노트북 {a.watts_local:.0f}W · 서버 {a.watts_server:.0f}W — 예시값]")
    head = ["모델", "생각", "어디서", "판수", "입력토큰", "출력토큰", "걸린시간"] + [p[0].split(" ")[0] for p in PRICES] + ["로컬 전기", "로컬 전력량"]
    out, summary = [], []
    for (model, think, where), rs in groups.items():
        n = len(rs)
        tin = sum(r["_in"] for r in rs) / n
        tout = sum(r["_out"] for r in rs) / n
        sec = sum(r["_sec"] for r in rs) / n
        est = any(r["_est"] for r in rs)
        api = [(tin * pi + tout * po) / 1e6 * usd for _, pi, po in PRICES]
        watts = a.watts_local if where == "local" else a.watts_server
        wh = sec * watts / 3600
        elec = wh / 1000 * a.krw_per_kwh
        out.append([model, think, where, n, f"{tin:,.0f}" + ("*" if est else ""), f"{tout:,.0f}" + ("*" if est else ""),
                    f"{sec:,.0f}초"] + [won(x) for x in api] + [won(elec), f"{wh:.2f}Wh"])
        summary.append((model, think, where, tin, tout, sec, api, elec, wh))
    print_table(head, out)
    print("* = 예전 기록이라 글자 수로 어림한 토큰")

    # 서비스 규모로 늘리면
    print(f"\n📈 서비스로 키우면: 한 달 {a.users:,}명 × {a.games_per_user}판 = {monthly_games:,}판")
    head2 = ["모델", "생각", "API 최상급/월", "API 저가/월", "로컬 전기/월", "서버 1대로 가능?", "장비값 나눠내기/월"]
    out2 = []
    for model, think, where, tin, tout, sec, api, elec, wh in summary:
        busy_hours = monthly_games * sec / 3600            # 한 판씩 차례로 돌린다고 할 때 GPU가 일하는 시간
        fits = f"{busy_hours:,.0f}시간/월 → " + ("1대로 충분" if busy_hours < 720 * 0.7 else f"약 {busy_hours / (720 * 0.7):.1f}대 필요")
        hw = a.server_price_usd * usd / a.months
        out2.append([model, think, won(api[0] * monthly_games), won(api[-1] * monthly_games),
                     won(elec * monthly_games), fits, won(hw)])
    print_table(head2, out2)
    print("읽는 법: 로컬은 '토큰값'이 없고 전기요금+장비값만 들어요. 대신 동시에 처리할 수 있는 양이 장비 수로 막혀요.")
    print("(걸린시간은 학교 서버/노트북에서 한 판씩 차례로 돌렸을 때 기준. 여러 판을 동시에 돌리면(배치) 1판당 시간은 줄어요.)")

    print("\n⚠ 비용만큼 중요한 것 (숫자로 안 나오는 차이)")
    print("- 상용 API: 대화(일기·흥정 내용)가 회사 서버로 나감 → 개인정보·약관·보관 기간 확인 필요. 대신 장비·운영 걱정 없음.")
    print("- 로컬: 데이터가 밖으로 안 나감. 대신 모델 파일·로그·키를 우리가 지켜야 하고, 장비 고장·동시 사용자 수가 한계.")
    print("- 생각(thinking) 켜면 출력 토큰이 크게 늘어서, API 비용·전력 모두 '생각 길이'에 비례해서 커져요.")


def text_width(s):
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in str(s))


def print_table(head, rows):
    w = [max(text_width(x) for x in col) for col in zip(head, *rows)]
    line = "+" + "+".join("-" * (x + 2) for x in w) + "+"
    fmt = lambda r: "| " + " | ".join(str(c) + " " * (w[i] - text_width(c)) for i, c in enumerate(r)) + " |"
    print(line); print(fmt(head)); print(line)
    for r in rows:
        print(fmt(r))
    print(line)


if __name__ == "__main__":
    main()
