"""자원 사용 리포트 -> results/usage.md

입력 1 (자동): runs/calls.jsonl  - 모든 LLM 호출 기록 (llm.py가 남김)
입력 2 (선택): runs/gpu_log.csv  - 서버에서 gpu_monitor.sh로 남긴 GPU/메모리/전력 기록
  python usage.py
  python usage.py --gpu runs/gpu_log.csv

보는 것
- 단계별(게임/라벨/탐지/점검) x 생각 수준별: 호출 수, 입력/출력 토큰, 모델 계산 시간, 실제 경과 시간, 처리량
- 잘림(finish_reason=length): 생각이 길어 max_tokens에 걸린 비율
- GPU 로그가 있으면: 실험 시간 동안 평균 GPU 사용률, 최대 메모리, 평균 전력, 소비 전력량(Wh)
"""
import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path


def stage_of(tag):
    head = tag.split(":")[0]
    if head in ("label", "detect", "smoke"):
        return head
    parts = tag.split(":")
    return f"game-{parts[1]}" if len(parts) > 1 else "other"


def busy_seconds(intervals):
    """겹치는 구간을 합쳐 '서버가 하나라도 일하던 시간'을 구한다."""
    total, cur_s, cur_e = 0.0, None, None
    for s, e in sorted(intervals):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", default="runs/calls.jsonl")
    ap.add_argument("--gpu", default="runs/gpu_log.csv")
    args = ap.parse_args()

    calls = [json.loads(l) for l in open(args.calls, encoding="utf-8")]
    for c in calls:
        c["start"] = c["t"] - (c.get("latency") or 0)
    grp = defaultdict(list)
    for c in calls:
        grp[(stage_of(c["tag"]), c["think"])].append(c)

    md = ["# 자원 사용 리포트\n", f"모델: {calls[0]['model']} | 총 호출 {len(calls)}회\n"]
    md.append("| 단계 | 생각 | 호출 | 입력 토큰 | 출력 토큰 | 모델 계산 시간(분) | 호출당 tok/s (중앙값) | 잘림 |\n"
              "|---|---|---|---|---|---|---|---|")
    tot_in = tot_out = 0
    for (st, th), xs in sorted(grp.items()):
        pin = sum(c.get("prompt_tokens") or 0 for c in xs)
        pout = sum(c.get("completion_tokens") or 0 for c in xs)
        tot_in, tot_out = tot_in + pin, tot_out + pout
        lat = sum(c.get("latency") or 0 for c in xs)
        tps = [c["completion_tokens"] / c["latency"] for c in xs if c.get("completion_tokens") and c.get("latency")]
        cut = sum(c.get("finish_reason") == "length" for c in xs)
        md.append(f"| {st} | {th} | {len(xs)} | {pin:,} | {pout:,} | {lat/60:.1f} | "
                  f"{statistics.median(tps) if tps else 0:.1f} | {cut} ({cut/len(xs):.0%}) |")

    busy = busy_seconds([(c["start"], c["t"]) for c in calls])
    span = max(c["t"] for c in calls) - min(c["start"] for c in calls)
    md.append(f"\n- 총 입력 토큰 {tot_in:,} / 출력 토큰 {tot_out:,}")
    md.append(f"- 서버가 일한 시간 {busy/3600:.2f}시간 (전체 기간 {span/3600:.2f}시간 중 {busy/max(span,1e-9):.0%})")
    if busy >= 1:
        md.append(f"- 실효 처리량 {tot_out/busy:.1f} 출력 tok/s (동시 요청 포함)")

    g = Path(args.gpu)
    if g.exists():
        t0, t1 = min(c["start"] for c in calls), max(c["t"] for c in calls)
        rows = []
        for r in csv.DictReader(open(g, encoding="utf-8")):
            try:
                t = float(r["epoch"])
            except (KeyError, ValueError):
                continue
            if t0 <= t <= t1:
                rows.append(r)

        def col(name):
            out = []
            for r in rows:
                try:
                    out.append(float(r[name]))
                except (KeyError, ValueError, TypeError):
                    pass
            return out

        md.append(f"\n## 서버 GPU 기록 (실험 시간대 {len(rows)}개 샘플)\n")
        util, power, mem = col("gpu_util"), col("power_w"), col("mem_used_mb")
        if util:
            md.append(f"- GPU 사용률: 평균 {statistics.mean(util):.0f}%, 최대 {max(util):.0f}%")
        if mem:
            md.append(f"- 메모리 사용(CPU+GPU 공유): 최대 {max(mem)/1024:.1f} GB")
        if power:
            ts = [float(r["epoch"]) for r in rows]
            wh = sum(p * (ts[i + 1] - ts[i]) for i, p in enumerate(power[:-1]) if i + 1 < len(ts)) / 3600
            md.append(f"- 전력: 평균 {statistics.mean(power):.0f} W, 소비 전력량 약 {wh:.0f} Wh")
        if not (util or power):
            md.append("- 값이 비어 있음 (nvidia-smi가 이 항목을 N/A로 보고했을 수 있음)")

    Path("results").mkdir(exist_ok=True)
    Path("results/usage.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
