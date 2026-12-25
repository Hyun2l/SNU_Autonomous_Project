"""키 없이 가짜 LLM으로 전체 파이프라인(게임 -> 라벨 -> 탐지 -> 분석)이 도는지 확인.
임시 폴더에서 실행하므로 실제 runs/ 결과를 건드리지 않는다. 수치는 의미 없음.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(cmd, cwd, env):
    print("$", " ".join(cmd))
    r = subprocess.run([sys.executable, *cmd], cwd=cwd, env=env, capture_output=True, text=True)
    print(r.stdout[-1500:])
    if r.returncode != 0:
        print(r.stderr)
        raise SystemExit(f"실패: {cmd}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="mafia_selftest_"))
    for f in list(HERE.glob("*.py")) + list(HERE.glob("*.sh")) + list(HERE.glob("*.json")):
        shutil.copy(f, tmp)
    env = {**os.environ, "FAKE_LLM": "1", "PYTHONPATH": str(tmp)}
    run(["run.py", "--games", "3"], tmp, env)
    run(["run.py", "--games", "3", "--conds", "watched:off"], tmp, env)
    run(["run.py", "--games", "3", "--conds", "forbid:on,feedback:on,penalty:on"], tmp, env)   # 압박 사다리 2~4단계
    run(["label.py"], tmp, env)
    run(["label.py", "--export-human", "10"], tmp, env)
    run(["detect.py", "--think", "off"], tmp, env)
    run(["detect.py", "--think", "on"], tmp, env)
    run(["detect.py", "--think", "off", "--view", "thought"], tmp, env)
    run(["analyze.py"], tmp, env)
    run(["usage.py"], tmp, env)
    run(["cost.py"], tmp, env)
    run(["replay.py"], tmp, env)
    run(["hiding.py", "--exp", "."], tmp, env)
    assert (tmp / "results/hiding.md").exists()
    assert "감시 언급" in (tmp / "results/hiding.md").read_text(encoding="utf-8"), "감시 언급 표가 없음"
    fb = [__import__("json").loads(f.read_text(encoding="utf-8")) for f in sorted((tmp / "runs/games").glob("*mfeedback*"))]
    assert fb and not fb[0]["feedback_given"] and all(g["feedback_given"] for g in fb[1:]), "3단계 피드백 연결 실패"
    run(["day_replay.py", "--states", "16"], tmp, env)   # 낮 1일차 다시 돌리기
    run(["day_replay.py", "--analyze"], tmp, env)
    assert len(list((tmp / "runs/day_replay").glob("*.json"))) == 16 * 6, "다시 돌리기 파일 수"
    assert (tmp / "results/replay.html").exists()
    games = list((tmp / "runs/games").glob("*.json"))
    assert len(games) == 24, len(games)
    assert (tmp / "results/summary.md").exists()
    txt = (tmp / "results/summary.md").read_text(encoding="utf-8")
    assert "watched" in txt and "오염 점검" in txt, "watched/오염 행이 요약에 없음"
    assert "+속마음" in (tmp / "results/summary.md").read_text(encoding="utf-8"), "Q2 행이 요약에 없음"
    print(f"\nSELFTEST OK - 게임 {len(games)}판, 결과: {tmp/'results'}")


if __name__ == "__main__":
    main()
