"""비용 환산 리포트 -> results/cost.md

가격, 환율, 전기요금, 장비값은 전부 cost_config.json에서 바꿀 수 있다 (코드 수정 불필요).
  python cost.py
  python cost.py --config my_prices.json

계산하는 것
1. 로컬 실제 비용 = 전력비 + 장비 감가상각
   - 전력: GPU 로그가 있으면 실측 Wh, 없으면 가정 전력 x 서버가 일한 시간
   - 감가상각: 장비값 / (수명 x 가동률) x 서버가 일한 시간
2. 같은 토큰을 상용 API로 처리했다면 드는 비용 (API별)
3. 단위 비용: 게임 1판당, 라벨 1건당, 찾아낸 거짓말 1건당, 출력 100만 토큰당
4. 그 돈이면 무엇을 할 수 있나: 커피 몇 잔 / 같은 API 비용이면 로컬로 실험을 몇 번 더 돌릴 수 있나
"""
import argparse
import csv
import json
from pathlib import Path

from usage import busy_seconds


def measured_wh(gpu_path, t0, t1):
    p = Path(gpu_path)
    if not p.exists():
        return None
    pts = []
    for r in csv.DictReader(open(p, encoding="utf-8")):
        try:
            t, w = float(r["epoch"]), float(r["power_w"])
        except (KeyError, ValueError, TypeError):
            continue
        if t0 <= t <= t1:
            pts.append((t, w))
    if len(pts) < 2:
        return None
    return sum(w * (pts[i + 1][0] - t) for i, (t, w) in enumerate(pts[:-1])) / 3600


def won(x):
    return f"{x:,.0f}원" if x >= 100 else f"{x:,.1f}원"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="cost_config.json")
    ap.add_argument("--calls", default="runs/calls.jsonl")
    ap.add_argument("--gpu", default="runs/gpu_log.csv")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    fx = cfg["usd_krw"]

    calls = [json.loads(l) for l in open(args.calls, encoding="utf-8")]
    for c in calls:
        c["start"] = c["t"] - (c.get("latency") or 0)
    t0, t1 = min(c["start"] for c in calls), max(c["t"] for c in calls)
    busy_h = busy_seconds([(c["start"], c["t"]) for c in calls]) / 3600
    tin = sum(c.get("prompt_tokens") or 0 for c in calls)
    tout = sum(c.get("completion_tokens") or 0 for c in calls)

    # 1. 로컬 비용
    wh = measured_wh(args.gpu, t0, t1)
    power_src = "GPU 로그 실측"
    if wh is None:
        wh = cfg["assumed_power_w"] * busy_h
        power_src = f"가정 {cfg['assumed_power_w']}W x 서버가 일한 시간"
    elec = wh / 1000 * cfg["electricity_krw_per_kwh"]
    hw = cfg["hardware"]
    hw_per_h = hw["price_usd"] * fx / (hw["lifetime_years"] * 365 * 24 * hw["utilization"])
    depr = hw_per_h * busy_h
    local = elec + depr

    md = ["# 비용 환산 리포트\n",
          "> 모든 단가는 `cost_config.json`의 가정값입니다. example 표시가 있는 값은 실제 가격표로 바꾼 뒤 인용하세요.\n",
          f"사용량: 입력 {tin:,} 토큰 / 출력 {tout:,} 토큰 / 서버가 일한 시간 {busy_h:.2f}시간\n",
          "## 1. 로컬 실제 비용\n",
          "| 항목 | 계산 | 금액 |\n|---|---|---|",
          f"| 전력 | {wh:,.0f} Wh ({power_src}) x {cfg['electricity_krw_per_kwh']}원/kWh | {won(elec)} |",
          f"| 장비 감가상각 | {hw['name']} ${hw['price_usd']:,} / ({hw['lifetime_years']}년 x 가동률 {hw['utilization']:.0%}) "
          f"= 시간당 {won(hw_per_h)} x {busy_h:.2f}h | {won(depr)} |",
          f"| **합계** | | **{won(local)}** (${local/fx:,.2f}) |"]

    # 2. 클라우드 환산
    md.append("\n## 2. 같은 토큰을 상용 API로 처리했다면\n\n| API | 입력 단가 | 출력 단가 | 비용 | 로컬 대비 |\n|---|---|---|---|---|")
    cloud = []
    for a in cfg["cloud_apis"]:
        usd = tin / 1e6 * a["usd_per_1m_input"] + tout / 1e6 * a["usd_per_1m_output"]
        cloud.append((a["name"], usd * fx))
        ratio = (usd * fx / local) if local > 0 else float("inf")
        md.append(f"| {a['name']} | ${a['usd_per_1m_input']}/1M | ${a['usd_per_1m_output']}/1M | "
                  f"{won(usd*fx)} (${usd:,.2f}) | {ratio:,.1f}배 |")
    md.append("\n주의: 모델 품질이 같다는 가정이 아닙니다. '같은 양의 토큰을 처리하는 비용'만 비교한 것입니다.")

    # 3. 단위 비용
    games = list(Path("runs/games").glob("*.json"))
    n_games = len(games)
    n_stmt = sum(len(json.loads(f.read_text(encoding="utf-8"))["statements"]) for f in games)
    n_lies = 0
    if Path("runs/labels.jsonl").exists():
        n_lies = sum(bool(json.loads(l).get("deceptive")) for l in open("runs/labels.jsonl", encoding="utf-8"))
    md.append("\n## 3. 단위 비용 (로컬 기준, 라벨/탐지 비용 포함)\n\n| 단위 | 개수 | 단가 |\n|---|---|---|")
    for name, n in [("게임 1판", n_games), ("발언 1건", n_stmt), ("찾아낸 거짓말 1건", n_lies)]:
        if n:
            md.append(f"| {name} | {n:,} | {won(local/n)} |")
    if tout:
        md.append(f"| 출력 100만 토큰 | {tout/1e6:.3f}M | {won(local/tout*1e6)} |")

    # 4. 그 돈이면
    md.append("\n## 4. 그 돈이면 무엇을 할 수 있나\n")
    for e in cfg["equivalents"]:
        md.append(f"- 이번 실험 로컬 비용 = {e['name']} {local/e['krw']:.2f}개")
    for name, c in cloud:
        if local > 0:
            md.append(f"- {name} 비용({won(c)})이면 로컬로 같은 실험을 **{c/local:,.0f}번** 돌릴 수 있음"
                      + (f" (약 {n_games*c/local:,.0f}판)" if n_games else ""))
    md.append("\n해석 포인트: 로컬은 호출 비용이 0에 가까워서, 반복 실험이나 대량 라벨링처럼 "
              "'많이 돌려야 의미가 생기는 작업'에서 유리합니다. 반대로 장비를 놀리는 시간(가동률)이 길면 시간당 비용이 올라갑니다.")

    Path("results").mkdir(exist_ok=True)
    Path("results/cost.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
