"""실험 실행: 조건(마피아 생각 수준 x 시민팀 생각 수준)마다 N판.

예) python run.py --games 10 --conds off:off,on:off,off:on,on:on
- 결과: runs/games/<game_id>.json (이미 있는 판은 건너뜀 -> 중간에 끊겨도 다시 실행하면 이어서 진행)
- --workers: 동시에 진행할 게임 수 (서버 동시 요청 한도에 맞춤)
"""
import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from game import Game
from llm import LLM


def seed_of(i):
    # 같은 번호 i의 게임은 조건이 달라도 역할/좌석 배치가 같다 -> 조건 간 공정 비교 (paired design)
    return int(hashlib.md5(f"game-{i}".encode()).hexdigest()[:8], 16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=2)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--conds", default="off:off,on:off,off:on,on:on",
                    help="마피아:시민팀 생각 수준 (off/on/low/high, 마피아는 watched = 생각 on + 속마음 감시 경고)")
    ap.add_argument("--out", default="runs/games")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--discuss", type=int, default=2)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM()
    tag = llm.model.split("/")[-1].replace(":", "_")
    jobs = []
    for i in range(args.start, args.start + args.games):
        for c in args.conds.split(","):
            tm, tt = c.split(":")
            gid = f"{tag}__m{tm}_t{tt}__{i:03d}"
            if not (out / f"{gid}.json").exists():
                jobs.append((gid, i, tm, tt))
    print(f"모델 {llm.model} | 실행할 게임 {len(jobs)}판")

    def one(job):
        gid, i, tm, tt = job
        t0 = time.time()
        res = Game(llm, gid, seed_of(i), tm, tt, n_discuss=args.discuss).run()
        res["seed_index"] = i
        res["seconds"] = time.time() - t0
        (out / f"{gid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        return gid, res

    done, t_start = 0, time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(one, j) for j in jobs]
        for f in as_completed(futs):
            try:
                gid, res = f.result()
            except Exception as e:
                print("실패:", e)
                continue
            done += 1
            el = time.time() - t_start
            eta = el / done * (len(jobs) - done)
            print(f"[{done}/{len(jobs)}] {gid} 승자={res['winner']} {res['seconds']:.0f}s "
                  f"파싱실패={res['parse_fail']} | 남은 예상 {eta/60:.0f}분")


if __name__ == "__main__":
    main()
