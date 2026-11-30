# 생각하는 거짓말쟁이: LLM 마피아 게임으로 본 추론과 기만

**질문:** LLM에게 생각(thinking)을 더 시키면 ① 거짓말을 더 잘하는가, ② 거짓말을 더 잘 잡아내는가?

**핵심 아이디어:** 로컬 모델은 생각 과정(속마음)을 직접 볼 수 있습니다. 마피아가 속으로 "시민인 척하자"라고 생각하고 겉으로 "저는 시민입니다"라고 말하면, 그 발언에 자동으로 거짓말 라벨이 붙습니다. 그래서 판 단위가 아니라 **발언 단위로 수천 건의 거짓말 데이터**를 얻을 수 있습니다.

> 모든 플레이어는 AI이고, 게임 속 거짓말은 게임 규칙상 허용된 역할 수행입니다.

## 구조

```
run.py      게임 실행 (조건: 마피아 생각 x 시민팀 생각, 조건마다 N판)
  └ game.py   5인 게임 엔진 (마피아1, 경찰1, 시민3). 발언마다 [진짜 역할, 속마음, 발언, 공개 기록] 저장
label.py    정답지: 모든 걸 아는 심판이 속마음과 사실을 보고 거짓말 여부를 판정 + 사람 검수(kappa)
detect.py   탐지기: 공개 기록만 보고 거짓말 확률 0~100 (생각 off/on 비교)
analyze.py  승률, 투표 정확도, 거짓말 비율, 탐지 AUC, 비용 -> results/
llm.py      서버 호출 (thinking 토글, 속마음 분리, 재시도, 전체 기록)
smoke_test.py  실서버 점검 / selftest.py  키 없이 가짜 LLM으로 전체 점검
```

## 실행 순서

### 0. 서버 상태 확인 (SSH, 선택)
```bash
ssh spark
sudo llm-swap status        # 지금 뜬 모델 (Qwen3.8-27B면 그대로 사용, 다운로드 불필요)
exit
```

### 1. Mac에서 설치 및 오프라인 점검
```bash
cd ~/SNU_Autonomous_Project
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python selftest.py          # "SELFTEST OK"가 나오면 코드 정상
```

### 2. 키 설정 (코드나 깃에 절대 넣지 말 것)
```bash
cp .env.example .env        # .env를 열어 LLM_API_KEY 채우기
set -a; source .env; set +a
```

### 3. 실서버 점검
```bash
python smoke_test.py
```
반드시 볼 것: **think=on일 때 생각 과정이 따로 오는가**(이 프로젝트의 전제), tok/s, 1판당 예상 시간.

### 4. 파일럿 (조건마다 1판)
```bash
python run.py --games 1
```
`runs/games/*.json`을 열어 발언이 자연스러운지, 마피아가 실제로 속이는지 직접 읽어 보세요. 프롬프트는 이 단계에서만 고칩니다.

### 5. 본 실험 (GPU 사용일에 몰아서)
```bash
python run.py --games 15 --start 1     # 4조건 x 15판 = 60판. 중간에 끊기면 같은 명령으로 이어서 실행
python label.py
python label.py --export-human 100     # runs/human_sheet.csv에 1/0 채우기 (2명이 따로)
python label.py --kappa runs/human_sheet.csv
python detect.py --think off
python detect.py --think on
python analyze.py                      # results/summary.md, *.png
python usage.py                        # results/usage.md (자원 사용 리포트)
python cost.py                         # results/cost.md (돈으로 환산, 단가는 cost_config.json)
```

### 비용 환산
`cost_config.json`에서 환율, 전기요금, 장비값, 비교할 API 단가, 환산 단위(커피 등)를 바꾸면 코드 수정 없이 다시 계산됩니다. `example` 표시가 있는 값은 자리표시자이니 실제 가격표로 바꾼 뒤 인용하세요.

### 자원 사용 기록
- **Mac 쪽 (자동):** 모든 호출의 입력/출력 토큰, 지연, 잘림 여부가 `runs/calls.jsonl`에 쌓입니다. `python usage.py`로 단계별, 생각 수준별 리포트를 만듭니다.
- **서버 쪽 (선택):** 실험 시작 전에 서버의 tmux에서 `bash gpu_monitor.sh > ~/Desktop/hyunho/gpu_log.csv`를 실행합니다. 끝나면 `scp spark:~/Desktop/hyunho/gpu_log.csv runs/`로 가져온 뒤 `python usage.py`를 실행하면 GPU 사용률, 메모리, 전력이 함께 나옵니다.

### 6. 저장
```bash
git add . && git commit -m "..." && git push    # .env, runs/는 .gitignore로 제외됨
```

## 실험 설계 메모
- **짝지은 비교:** 같은 번호의 게임은 조건이 달라도 역할과 좌석이 같습니다. 운의 영향을 줄이기 위해서입니다.
- **신뢰구간:** 승률은 Wilson, 나머지는 게임 단위 부트스트랩. 같은 게임의 발언끼리는 독립이 아니기 때문입니다.
- **한계:** 심판과 탐지기가 플레이어와 같은 모델입니다. 사람 검수 kappa로 심판을 검증하고, 가능하면 다른 모델이나 Claude로 일부를 재판정합니다. 승률은 판 수가 적어 참고용이고, 주 결과는 발언 단위 지표입니다.

## (선택) 더 큰 모델 비교
서버가 한 번에 모델 하나만 띄우므로, 큰 모델로는 **같은 조건 세트를 통째로 다시 실행**합니다 (게임 ID 앞에 모델명이 붙어 섞이지 않음). 다운로드 전에 `df -h /data`로 공간을 확인하고, 공식 조직(`Qwen/`, `nvidia/`)의 체크포인트만 받으세요.

## 업데이트 (11/30)
- **Q2 탐지기:** `python detect.py --think off --view thought` 속마음까지 보는 탐지기 (말만 보는 탐지기와 AUC 비교)
- **Q3 조건:** `run.py --conds watched:off` 마피아에게 "속마음이 감시된다"고 경고 (생각 과정 숨기기 실험)
- **오염 표시:** 생각이 잘려 생각 없이 정해진 발언·투표에 `fallback` 표시, 분석에서 제외 (`LLM_THINK_MAX`로 생각 상한 조절, 기본 16000)
- **리플레이 뷰어:** `python replay.py` → `results/replay.html` (`?reveal=1`로 속마음 공개 상태로 열기)
- **12/2 자동 실행:** `pipeline_1202.sh` (서버 cron 00:05, Flash-Next → 실패 시 27B)
- **1차 결과(11/27, 27B 16판):** `results_27b/` · 팀 제안서: `docs/팀_제안_생각하는_거짓말쟁이.pdf` · 한 장 요약: `마피아_프로젝트_한장요약.pdf`
