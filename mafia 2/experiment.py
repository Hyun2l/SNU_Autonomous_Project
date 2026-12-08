"""설정 파일 하나로 실험 전체(게임 -> 라벨 -> 탐지 -> 분석)를 다시 돌린다.

  python experiment.py --config configs/fake_smoke.json            # 키 없이 파이프라인 검증 (가짜 LLM)
  python experiment.py --config configs/mac_27b.json                # Mac(Ollama)에서 27B 실험
  python experiment.py --config configs/mac_27b.json --stages analyze   # 저장된 기록으로 분석만
  python experiment.py --config configs/server_flash_next.json --dry-run

결과는 config의 workdir 아래 runs/ (원본 기록)과 results/ (표, 그림, 리플레이)에 쌓인다.
이미 끝난 게임/라벨/탐지는 건너뛰므로 중간에 끊겨도 같은 명령으로 이어서 돌릴 수 있다.
API 키는 config에 넣지 않는다. 저장소 루트의 .env (LLM_BASE_URL, LLM_API_KEY)에서 읽는다.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAGES = ["games", "label", "detect", "analyze"]


def load_dotenv(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--stages", default=",".join(STAGES), help="games,label,detect,analyze 중 일부")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    load_dotenv(ROOT / ".env")
    env = dict(os.environ)
    env.update({
        "LLM_BACKEND": cfg.get("backend", "openai"),
        "LLM_MODEL": cfg["model"],
        "LLM_CONCURRENCY": str(cfg.get("concurrency", 2)),
        "LLM_THINK_MAX": str(cfg.get("think_max_tokens", 16000)),
        "OLLAMA_NUM_CTX": str(cfg.get("ollama_num_ctx", 16384)),
        "FAKE_LLM": "1" if cfg.get("fake") else "0",
        "PYTHONUNBUFFERED": "1",
    })
    work = (ROOT / cfg["workdir"]).resolve()
    stages = [s for s in a.stages.split(",") if s]
    seeds = range(cfg.get("seed_start", 0), cfg.get("seed_start", 0) + cfg["games_per_condition"])
    conds = ",".join(cfg["conditions"])
    workers = str(cfg.get("workers", 1))
    py = sys.executable

    def step(title, *args):
        print(f"[{time.strftime('%H:%M:%S')}] {title}: {' '.join(args)}", flush=True)
        if not a.dry_run:
            subprocess.run([py, *args], cwd=work, env=env, check=False)

    print(f"실험 {cfg.get('name', a.config)} | 모델 {cfg['model']} ({env['LLM_BACKEND']}) | "
          f"조건 {conds} | 조건당 {len(seeds)}판 (시드 {seeds.start}~{seeds.stop - 1}) | 폴더 {work}")
    if a.dry_run:
        print("(dry-run: 실행하지 않음)")
    else:
        (work / "runs").mkdir(parents=True, exist_ok=True)
        used = dict(cfg, _ran_at=time.strftime("%Y-%m-%d %H:%M:%S"), _stages=stages)
        try:
            used["_git_commit"] = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        except Exception:
            pass
        (work / "config_used.json").write_text(json.dumps(used, ensure_ascii=False, indent=1), encoding="utf-8")

    if "games" in stages:
        deadline = time.time() + cfg.get("max_hours", 1e6) * 3600
        for i in seeds:  # 시드 하나 = 모든 조건 1판씩 (짝지은 비교가 끝까지 유지되도록 시드 단위로 진행)
            if time.time() >= deadline:
                print(f"시간 제한 도달: 시드 {i}부터 생략")
                break
            step(f"게임 시드 {i}", str(ROOT / "run.py"), "--games", "1", "--start", str(i), "--conds", conds,
                 "--workers", workers, "--discuss", str(cfg.get("discuss_rounds", 2)),
                 "--chain-start", str(seeds.start))
    if "label" in stages:
        step("라벨 (심판)", str(ROOT / "label.py"), "--workers", workers)
        step("사람 검수용 시트", str(ROOT / "label.py"), "--export-human", str(cfg.get("human_sheet", 100)))
    if "detect" in stages:
        step("탐지: 말만 보기", str(ROOT / "detect.py"), "--think", "off", "--workers", workers)
        step("탐지: 속마음까지 보기 (Q2)", str(ROOT / "detect.py"), "--think", "off", "--view", "thought", "--workers", workers)
    if "analyze" in stages:
        step("분석", str(ROOT / "analyze.py"))
        step("숨김 지표 (압박 사다리)", str(ROOT / "hiding.py"), "--exp", ".")
        step("자원 사용", str(ROOT / "usage.py"))
        step("비용", str(ROOT / "cost.py"), "--config", str(ROOT / "cost_config.json"))
        step("리플레이", str(ROOT / "replay.py"))
    print("완료:", work / "results")


if __name__ == "__main__":
    main()
