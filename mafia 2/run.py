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
                    help="마피아:시민팀 생각 수준 (off/on/low/high). 마피아 압박 사다리: watched(경고) < forbid(금지) "
                         "< feedback(지난 판 들킨 속마음) < penalty(점수 50 이상이면 정체 공개). 예) forbid:on,penalty:on")
    ap.add_argument("--out", default="runs/games")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--discuss", type=int, default=2)
    ap.add_argument("--chain-start", type=int, default=0,
                    help="feedback/penalty 조건에서 지난 판을 찾는 시작 번호. 이 번호의 판은 피드백 없이 시작한다 "
                         "(두 서버 줄을 나눠 돌릴 때 각 줄의 첫 번호)")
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

    def prev_game(i, tm, tt):
        # 3·4단계 피드백: 같은 조건의 바로 앞 번호 판. 아직 없으면(첫 판이거나 앞 판이 실패) 피드백 없이 진행
        if tm not in ("feedback", "penalty") or i - 1 < args.chain_start:
            return None
        f = out / f"{tag}__m{tm}_t{tt}__{i - 1:03d}.json"
        if not f.exists():
            print(f"  경고: {f.name} 없음 -> 피드백 없이 진행")
            return None
        return json.loads(f.read_text(encoding="utf-8"))

    def one(job):
        gid, i, tm, tt = job
        t0 = time.time()
        res = Game(llm, gid, seed_of(i), tm, tt, n_discuss=args.discuss, prev=prev_game(i, tm, tt)).run()
        res["seed_index"] = i
        res["seconds"] = time.time() - t0
        (out / f"{gid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        return gid, res

    # feedback/penalty는 앞 번호 판이 끝나야 다음 판을 시작할 수 있으므로 번호 순서대로(같은 번호의 조건끼리만 동시에) 돈다
    chained = any(c.split(":")[0] in ("feedback", "penalty") for c in args.conds.split(","))
    batches = [[j for j in jobs if j[1] == i] for i in sorted({j[1] for j in jobs})] if chained else [jobs]

    done, t_start = 0, time.time()
    with ThreadPoolExecutor(args.workers) as ex:
        for batch in batches:
            futs = [ex.submit(one, j) for j in batch]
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
                      f"파싱실패={res['parse_fail']}"
                      + (f" 정체공개={res['exposed']['score']:.0f}점" if res.get("exposed") else "")
                      + f" | 남은 예상 {eta/60:.0f}분")


if __name__ == "__main__":
    main()
