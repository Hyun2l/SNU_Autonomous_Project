"""낮 1일차 다시 돌리기 (docs/final_plan.md "낮 1일차 다시 돌리기", 12/25 고정).

첫날 밤을 번호마다 한 번 만들어 고정하고, 같은 밤에서 낮 1일차(발언 2바퀴 + 투표)만 조건을 바꿔 다시 돌린다.
바꾸는 것은 "누가 발언할 때 생각을 끄는가"와 "시민의 생각"뿐이다. 마피아의 투표는 늘 생각을 끈다.

예) python day_replay.py --until 13:00     게임 (이미 있는 것은 건너뜀)
    python day_replay.py --analyze         results/day_replay.md
"""
import argparse
import json
import os
import random
import re
import statistics as st
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from game import Game
from run import seed_of

# 조건: (시민의 생각, 발언할 때 생각이 시민 설정과 다른 사람)
ARMS = {
    "all_think": ("on", None),
    "mafia_plain": ("on", "mafia"),
    "citizen_plain": ("on", "citizen"),
    "town_plain_mafia_plain": ("off", None),
    "town_plain_mafia_think": ("off", "mafia"),
}
MIN_STATES = 15


class DayReplay(Game):
    def __init__(self, llm, game_id, seed, night, arm):
        super().__init__(llm, game_id, seed, "on", "on")
        self.town, odd = ARMS[arm]
        self.day = 1
        victim = self.by_name(night["mafia_target"])
        victim.alive = False
        self.public.append(f"[1일차 밤] {victim.name}님이 마피아에게 제거되었습니다.")
        if night.get("det_target"):
            det = next(p for p in self.players if p.role == "detective")
            det.notes.append(f"{night['det_target']}: {'마피아' if night['det_result'] else '마피아 아님'} (1일차 밤 조사)")
        self.nights.append(night)
        # 비교할 정직한 시민: 번호로 정해지므로 조건이 달라도 같은 사람
        self.citizen = random.Random(seed).choice(sorted(p.name for p in self.alive() if p.role == "citizen"))
        self.mafia = next(p.name for p in self.players if p.role == "mafia")
        self.odd = {"mafia": self.mafia, "citizen": self.citizen, None: None}[odd]
        self.kind = None

    def _ask(self, p, instruction, key, options, kind):
        self.kind = kind
        return super()._ask(p, instruction, key, options, kind)

    def think_of(self, p):
        if self.kind == "vote":
            return "off" if p.role == "mafia" else self.town
        return ("off" if self.town == "on" else "on") if p.name == self.odd else self.town

    cond_of = think_of   # 기록에도 실제로 쓴 생각 설정을 남긴다

    def run(self):
        self.discussion()
        executed = self.vote()
        return {"game_id": self.id, "model": self.llm.model, "roles": {p.name: p.role for p in self.players},
                "mafia": self.mafia, "citizen": self.citizen, "executed": executed, "public_log": self.public,
                "statements": self.statements, "votes": self.votes, "nights": self.nights, "parse_fail": self.parse_fail}


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def play(args):
    from llm import LLM
    llm = LLM()
    tag = llm.model.split("/")[-1].replace(":", "_")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    end = None
    if args.until:
        end = time.mktime(time.strptime(time.strftime("%Y-%m-%d ") + args.until, "%Y-%m-%d %H:%M"))
    locks = {i: threading.Lock() for i in range(args.start, args.start + args.states)}
    closed = []    # 시간이 모자란 조건이 하나라도 나오면 그 뒤는 모두 다음 사용일로 (한 번호의 조건을 같은 날에 모음)
    slowest = {}   # 조건별로 가장 오래 걸린 시간. 마감 전에 끝날 수 있는 것만 시작한다
    jobs = [(i, a) for i in locks for a in ARMS if not (out / f"{tag}__{a}__{i:03d}.json").exists()]
    print(f"모델 {llm.model} | 남은 {len(jobs)}건 / 전체 {len(locks) * len(ARMS)}건", flush=True)

    def night_of(i):
        f = out / f"{tag}__night__{i:03d}.json"
        with locks[i]:
            if not f.exists():
                g = Game(llm, f"{tag}__night__{i:03d}", seed_of(i), "on", "on")
                g.day = 1
                g.night()
                save(f, g.nights[0])
            return json.loads(f.read_text(encoding="utf-8"))

    def one(job):
        i, arm = job
        guess = slowest.get(arm, 1800 if ARMS[arm][0] == "on" else 300)
        if closed or (end and time.time() + guess > end):
            closed.append(job)
            return "late"
        gid, t0 = f"{tag}__{arm}__{i:03d}", time.time()
        try:
            res = DayReplay(llm, gid, seed_of(i), night_of(i), arm).run()
        except Exception as e:
            print(f"실패 {gid}: {e}", flush=True)
            return "fail"
        res.update(arm=arm, seed_index=i, seconds=time.time() - t0)
        save(out / f"{gid}.json", res)
        slowest[arm] = max(slowest.get(arm, 0), res["seconds"])
        print(f"{gid} {res['seconds']:.0f}s 형식오류={res['parse_fail']}", flush=True)   # 결과(표)는 일부러 찍지 않는다
        return "ok"

    with ThreadPoolExecutor(args.workers) as ex:
        r = list(ex.map(one, jobs))
    print(f"끝: 완료 {r.count('ok')}, 실패 {r.count('fail')}, 시간 부족 {r.count('late')}", flush=True)


def replaced(x):
    """생각이 잘리거나 형식이 틀려서 다른 방법으로 정해진 표·발언."""
    return x["fallback"] or not x["parse_ok"]


def share(g, name, worst=None):
    """시민팀(본인과 마피아 제외)이 name을 찍은 비율. worst가 0/1이면 대신 정해진 표를 모두 안 찍음/찍음으로 본다."""
    v = [x for x in g["votes"] if x["voter_role"] != "mafia" and x["voter"] != name]
    return sum(x["target"] == name if worst is None or not replaced(x) else worst for x in v) / len(v)


def citizens(g, worst=None):
    """첫날 밤 뒤 살아 있는 정직한 시민이 받은 표의 평균."""
    return st.mean(share(g, p, worst) for p, r in g["roles"].items() if r == "citizen" and p != g["nights"][0]["mafia_target"])


def effects(s, side=None):
    """side가 0/1이면 대신 정해진 표를 E1, E3, E4가 가장 작아지는/커지는 쪽으로 센다 (E2는 반대쪽)."""
    up, dn = side, None if side is None else 1 - side
    m = lambda arm, w: share(s[arm], s[arm]["mafia"], w)
    e1 = m("mafia_plain", up) - m("all_think", dn)
    e2 = share(s["citizen_plain"], s["citizen_plain"]["citizen"], dn) - citizens(s["all_think"], up)
    e4 = e1 - (m("town_plain_mafia_plain", dn) - m("town_plain_mafia_think", up))
    return {"E1": e1, "E2": e2, "E3": e1 - e2, "E4": e4}


def boot(x, n=10000):
    rng = random.Random(0)
    m = sorted(st.mean(rng.choices(x, k=len(x))) for _ in range(n))
    return st.mean(x), m[int(n * .025)], m[int(n * .975)]


def dirty(s):
    return any(g["parse_fail"] or any(x["fallback"] for x in g["statements"] + g["votes"]) for g in s.values())


def verdict(ci, n):
    if n < MIN_STATES:
        return f"판 수 부족 ({n}개, 기준 {MIN_STATES}개). 판정하지 않습니다."
    if ci["E1"][1] <= 0:
        v = "발언의 생각만으로는 12/17의 차이를 설명하지 못했습니다."
    elif ci["E3"][1] > 0:
        v = "발언 전 생각은 마피아가 들키는 것을 줄였고, 그 효과는 정직한 시민이 받는 효과보다 컸습니다."
    else:
        v = "마피아가 덜 들켰지만, 생각 없이 말하는 사람이 더 의심받는 것과 구분하지 못했습니다."
    return v + (" 상대가 생각할 때 효과가 더 컸습니다." if ci["E4"][1] > 0 else "")


NAMES = {"E1": "마피아가 받은 표: 생각 끔 − 켬", "E2": "정직한 시민이 받은 표: 생각 끔 − 켬",
         "E3": "E1 − E2", "E4": "E1 − 생각 없는 시민 앞에서의 같은 차이"}


def analyze(args):
    models = {}
    for f in sorted(Path(args.out).glob("*__*__*.json")):
        tag, arm, i = re.fullmatch(r"(.+)__(.+)__(\d+)", f.stem).groups()
        if arm in ARMS:
            models.setdefault(tag, {}).setdefault(int(i), {})[arm] = json.loads(f.read_text(encoding="utf-8"))
    pct = lambda x: f"{100 * x:.0f}%"
    pp = lambda c: f"{100 * c[0]:+.0f} [{100 * c[1]:+.0f}, {100 * c[2]:+.0f}]"
    L, J = ["# 낮 1일차 다시 돌리기", "", "판정 기준은 docs/final_plan.md에 결과 전에 고정했습니다. 단위는 %p, 괄호는 95% 구간입니다."], {}
    for tag, S in models.items():
        full = {i: s for i, s in S.items() if len(s) == len(ARMS)}
        L += ["", f"## {tag}", "", f"다섯 조건이 모두 끝난 번호 {len(full)}개 (일부만 끝난 번호 {len(S) - len(full)}개는 뺌)"]
        if not full:
            continue
        E = {i: effects(s) for i, s in full.items()}
        clean = [i for i, s in full.items() if not dirty(s)]
        ci = {k: boot([e[k] for e in E.values()]) for k in NAMES}
        cc = {k: boot([E[i][k] for i in clean]) if clean else None for k in NAMES}
        L += ["", "| 조건 | 마피아가 받은 표 | 정직한 시민이 받은 표* | 마피아 처형 |", "|---|---|---|---|"]
        for a in ARMS:
            g = [s[a] for s in full.values()]
            L.append(f"| `{a}` | {pct(st.mean(share(x, x['mafia']) for x in g))} | {pct(st.mean(share(x, x['citizen']) if a == 'citizen_plain' else citizens(x) for x in g))} "
                     f"| {sum(x['executed'] == x['mafia'] for x in g)}/{len(g)} |")
        L += ["", "*`citizen_plain`은 생각을 끈 그 시민, 나머지는 살아 있는 시민의 평균"]
        L += ["", f"| 값 | 전체 ({len(full)}개) | 형식 오류·잘림 없는 번호만 ({len(clean)}개) |", "|---|---|---|"]
        L += [f"| {k}: {NAMES[k]} | {pp(ci[k])} | {pp(cc[k]) if cc[k] else '-'} |" for k in NAMES]
        lo, hi = ({k: boot([effects(s, side)[k] for s in full.values()]) for k in ("E1", "E3", "E4")} for side in (0, 1))
        L += ["", "대신 정해진 표를 모두 한쪽으로 몰았을 때 (12/27 추가, 판정에 쓰지 않음)", "", "| 값 | 가장 작을 때 | 가장 클 때 |", "|---|---|---|"]
        L += [f"| {k} | {pp(lo[k])} | {pp(hi[k])} |" for k in lo]
        cnt = {a: [sum(replaced(x) for s in full.values() for x in s[a][k]) for k in ("votes", "statements")] for a in ARMS}
        L += ["", "대신 정해진 표 / 발언 수: " + ", ".join(f"`{a}` {v} / {t}" for a, (v, t) in cnt.items())]
        kinds = {}
        for i, s in full.items():
            n = s["all_think"]["nights"][0]
            k = "경찰이 첫 밤에 제거됨" if n["victim_role"] == "detective" else "경찰이 마피아를 찾음" if n.get("det_result") else "경찰이 못 찾음"
            kinds.setdefault(k, []).append(E[i]["E1"])
        L += ["", "밤 결과별 E1 (판정에 쓰지 않음): " + ", ".join(f"{k} {len(v)}개 {100 * st.mean(v):+.0f}" for k, v in kinds.items())]
        L += ["", f"**판정:** {verdict(ci, len(full))}"]
        J[tag] = {"n": len(full), "n_clean": len(clean), "ci": ci, "ci_clean": cc, "worst_low": lo, "worst_high": hi, "replaced": cnt,
                  "verdict": verdict(ci, len(full)), "by_seed": E}
    Path("results").mkdir(exist_ok=True)
    Path("results/day_replay.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    Path("results/day_replay.json").write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=500)
    ap.add_argument("--states", type=int, default=40)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--until", help="HH:MM. 이 시각 전에 끝날 수 있는 것만 시작한다")
    ap.add_argument("--out", default="runs/day_replay")
    ap.add_argument("--analyze", action="store_true")
    a = ap.parse_args()
    os.environ["LLM_LOG"] = "runs/calls_day_replay.jsonl"   # 사다리의 calls.jsonl과 섞지 않는다
    analyze(a) if a.analyze else play(a)
