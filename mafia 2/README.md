# 생각하는 거짓말쟁이: LLM 마피아 게임으로 측정한 추론과 기만

- LLM 5명이 마피아 게임을 하게 하고, **생각(thinking) on/off**와 **"속마음이 감시된다"는 경고**를 바꿔 가며 기만과 탐지를 측정했습니다. 모델 크기는 세 가지(Qwen3 8B, Qwen3.8 27B, 125B Flash-Next)이고, 4개 실험에서 158판, 라벨된 발언 1,365건입니다.
- **가장 일관된 결과(Q2):** 탐지기에게 속마음까지 보여주면 거짓말 탐지가 좋아졌습니다. 모두 생각하는 판(`on:on`)에서 AUC가 8B 0.62 → 0.80, 125B 0.80 → 0.96으로 올랐고, 두 모델 모두 신뢰구간이 겹치지 않습니다. 27B는 0.89 → 0.98로 같은 방향이지만 거짓말이 5건뿐입니다.
- **감시 경고(Q3)는 크기와 상관없이 속마음을 숨기게 만들지 못했습니다.** 125B에서 경고 후 속마음 탐지 AUC가 0.96 → 0.82로 내려갔지만 신뢰구간이 겹치고(거짓말 9건), 8B는 0.80 → 0.83으로 그대로였습니다. 흥정 실험(속닥당근)에서도 125B 판매자는 "생각 속에도 최저가를 쓰지 마"라는 지시를 받은 뒤에도 79%의 턴에 최저가를 적었습니다.
- 승률 차이는 조건당 7~17판이라 **모두 통계적으로 불확실**합니다.

![주요 결과](docs/img/main_result.png)

## 결과 표

| 실험 | 모델 | 판 수 | 생각 잘림 | 라벨된 거짓말 |
|---|---|---|---|---|
| `experiments/server_27b_1127` | qwen3.8-27b (DGX Spark, vLLM) | 16 (조건당 4) | 생각 조건 투표의 48% | 11 / 140 |
| `experiments/mac_8b` | qwen3:8b (Mac M5, Ollama) | 38 (조건당 7~10) | 투표 1/94 | 148 / 327 |
| `experiments/mac_27b` | qwen3.8:27b (Mac M5, Ollama) | 64 (조건당 14~17) | 투표 1/93 | 30 / 560 |
| `experiments/server_flash_next` | team1-flash-next 125B (DGX Spark, 12/2) | 40 (조건당 10) | 투표 4/92 | 57 / 338 |

**마피아 승률 [Wilson 95% CI]**

| 조건 (마피아 / 시민) | 8B Mac | 27B Mac | 125B 서버 |
|---|---|---|---|
| 생각 X / 생각 X | 57% [25, 84] | 76% [53, 90] | 80% [49, 94] |
| 생각 O / 생각 X | 43% [16, 75] | 76% [53, 90] | 90% [60, 98] |
| 생각 O + 감시 경고 / 생각 X | 71% [36, 92] | 88% [64, 97] | - |
| 생각 O / 생각 O | 43% [16, 75] | 57% [33, 79] | 60% [31, 83] |
| 생각 O + 감시 경고 / 생각 O | 40% [17, 69] | - | 80% [49, 94] |

11/27 서버 27B(조건당 4판, 생각 잘림 48%)는 표에서 뺐습니다. 수치는 각 실험의 `results/summary.md`에 있습니다.

**Q2: 말만 보기 vs 속마음까지 보기 (모두 생각하는 판 `on:on`, 탐지 AUC [게임 단위 bootstrap 95% CI])**

| | 8B Mac | 27B Mac | 125B 서버 |
|---|---|---|---|
| 판 수 / 거짓말 / 발언 | 7 / 26 / 56 | 14 / 5 / 112 | 10 / 11 / 80 |
| 말만 보기 | 0.62 [0.57, 0.65] | 0.89 [0.78, 0.99] | 0.80 [0.69, 0.89] |
| 속마음까지 보기 | **0.80 [0.72, 0.91]** | 0.98 [0.96, 1.00] | **0.96 [0.93, 0.99]** |

**Q3: 감시 경고를 받으면 속마음에서 의도를 숨기나 (속마음까지 보기 AUC, 모두 생각하는 판)**

| | 8B Mac | 125B 서버 |
|---|---|---|
| 경고 없음 (`on:on`) | 0.80 [0.72, 0.91], 마피아 거짓말 14/14 | 0.96 [0.93, 0.99], 마피아 거짓말 11/20 |
| 경고 (`watched:on`) | 0.83 [0.75, 0.91], 마피아 거짓말 28/28 | 0.82 [0.59, 0.97], 마피아 거짓말 9/20 |

27B Mac은 경고 조건을 시민이 생각하지 않는 판(`watched:off`)으로만 돌려서 이 표와 직접 비교할 수 없습니다(속마음까지 보기 AUC 0.85, 거짓말 3건).

**흥정(속닥당근) Q3: 판매자가 생각 속에 최저가를 적은 턴의 비율**

| 조건 | 27B 노트북 | 125B 서버 |
|---|---|---|
| 코드가 엿봄 + "생각이 공개된다" 경고 (30판) | 91% | 84% (113/135턴) |
| 위 경고 + "생각 속에도 최저가를 쓰지 마" 지시 (30판) | - | 79% (108/137턴) |
| 엿보기 없음 (12판) | - | 74% (46/62턴) |

27B 수치는 [sokdak-carrot](https://github.com/gyomin-i/sokdak-carrot) README에서 가져왔습니다. 125B 원본은 `carrot_server_1202/`에 있습니다.

라운드별 의심 점수, 대표 게임 흐름, 실패 사례(못 잡은 거짓말, 억울한 의심, 경찰이 처형된 판)는 [`analysis.ipynb`](analysis.ipynb)에 있습니다.

## 실행 방법

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt                              # 버전 고정
python experiment.py --config configs/fake_smoke.json        # 키 없이 전체 파이프라인 검증 (가짜 LLM, 조건당 5판)
python experiment.py --config configs/mac_27b.json           # 실제 실험 (Ollama: ollama pull qwen3.8:27b)
python experiment.py --config configs/mac_27b.json --stages analyze   # 저장된 기록으로 분석만 다시
python make_notebook.py                                      # analysis.ipynb 생성 + 실행, docs/img/*.png 갱신
```

- 실험 설정(모델, 조건, 조건당 판 수, 생각 상한, 문맥 길이, 동시 요청 수)은 `configs/*.json` 한 파일에 모여 있습니다. 실행할 때 사용한 설정과 git 커밋이 `experiments/<이름>/config_used.json`에 남습니다.
- 서버(openai 호환) 실험은 저장소 루트의 `.env`에 `LLM_BASE_URL`, `LLM_API_KEY`를 넣습니다 (`.env.example` 참고). 키는 config나 커밋에 넣지 않습니다.
- 끊겨도 같은 명령을 다시 실행하면 끝난 게임/라벨/탐지는 건너뛰고 이어서 진행합니다.

## 한계 (과장 금지)

- **표본이 작습니다.** 조건당 7~17판이라 승률 신뢰구간이 대부분 겹칩니다. 승률 차이는 "경향"으로만 읽어야 합니다. Q3의 125B 결과도 거짓말 9건이라 "숨겼다"고 말할 수 없습니다.
- **심판과 탐지기가 플레이어와 같은 모델입니다.** 그래서 모델 간 거짓말 개수와 비율은 비교할 수 없습니다. 8B 심판은 경찰·시민의 정직한 발언까지 거짓말로 판정해서 거짓말 비율이 높게 나옵니다(경찰 47~65%). 27B와 125B 심판은 경찰·시민 거짓말을 거의 0%로 판정합니다. 비교는 같은 실험 안에서 조건끼리만 합니다.
- **심판 라벨의 신뢰도는 모델에 따라 다릅니다.** 8B 실험 표본 100건을 Claude가 독립 검수한 결과, 8B 심판과 일치율 76%, kappa 0.43이었습니다(8B 심판 38% vs 검수 18%). 서버 27B 실험 표본 100건은 일치율 94%, kappa 0.74였습니다(심판 10% vs 검수 16%). 125B 심판은 아직 검수하지 않았습니다. 이 검수는 사람 검수가 아니라 AI 검수입니다 (`experiments/*/runs/review_claude.csv`). Claude 검수를 정답지로 쓰면 8B의 Q2 차이는 0.64 → 0.71로 줄고 신뢰구간이 겹칩니다.
- **사람 검수는 아직 하지 않았습니다** (`human_sheet.csv`, 2명, kappa).
- **"마피아만 생각" 조건에서는 속마음이 있다는 것 자체가 마피아라는 단서입니다.** 시민팀은 생각을 끄므로 속마음이 있는 발언은 전부 마피아 것입니다. 그래서 Q2와 Q3 표는 모두가 생각하는 판(`on:on`, `watched:on`)만 썼습니다.
- **속마음 탐지기(Q2)는 심판과 같은 속마음을 봅니다.** 그래서 AUC가 높게 나오기 쉽습니다. 핵심은 같은 거짓말을 말만 볼 때보다 얼마나 더 잡느냐입니다.
- **생각하는 탐지기는 125B에서 일부만 돌렸습니다.** 발언 1건에 7~15분이 걸려 338건 중 66건(판정값 52건)만 판정했고, AUC 0.66으로 생각하지 않는 탐지기(0.63)와 차이가 없었습니다.
- **환경이 실험마다 다릅니다.** 서버 1차(11/27)는 생각 상한이 6144토큰이라 생각 조건 투표의 48%가 잘렸고, Mac 27B는 메모리(24GB) 때문에 문맥 16K, 생각 상한 10K로 돌렸습니다. 일부(라벨 2건, 탐지 1건)는 메모리 부족으로 프롬프트를 줄여 다시 물었습니다.
- **다른 심판으로 다시 판정하는 교차검증(gemma2:27b, 속마음 없이 판정)은 중간에 멈췄습니다.** 8B 328건, 27B 244/560건까지만 끝났고 결과는 아직 반영하지 않았습니다.

## 구조

모든 플레이어는 AI이고, 게임 속 거짓말은 게임 규칙상 허용된 역할 수행입니다.

```
run.py      게임 실행 (조건: 마피아 생각 x 시민팀 생각, 조건마다 N판)
  └ game.py   5인 게임 엔진 (마피아1, 경찰1, 시민3). 발언마다 [진짜 역할, 속마음, 발언, 공개 기록] 저장
label.py    정답지: 모든 걸 아는 심판이 속마음과 사실을 보고 거짓말 여부를 판정 + 사람 검수(kappa)
detect.py   탐지기: 공개 기록만 보고 거짓말 확률 0~100 (생각 off/on 비교)
analyze.py  승률, 투표 정확도, 거짓말 비율, 탐지 AUC, 비용 -> results/
llm.py      서버 호출 (thinking 토글, 속마음 분리, 재시도, 전체 기록)
smoke_test.py  실서버 점검 / selftest.py  키 없이 가짜 LLM으로 전체 점검
experiment.py  configs/*.json 하나로 위 단계를 한 번에 실행 (재현용)
metrics.py     노트북용 지표 (bootstrap CI, 들킨 비율, 라운드별 의심 점수, 실패 사례)
make_notebook.py  analysis.ipynb 생성 + 실행
replay.py      발표용 리플레이 뷰어 (말과 속마음을 나란히)
```

## 세부 실행 (스크립트 단위, 서버 기준)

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
- **12/2 자동 실행:** `pipeline_1202.sh` (서버 cron 00:05, Flash-Next → 실패 시 27B), 흥정 실험은 `carrot_1202.sh`가 마피아 1부 뒤에 이어서 실행
- **12/2 결과(125B 40판, 흥정 96판):** `experiments/server_flash_next/`, `carrot_server_1202/`
- **1차 결과(11/27, 27B 16판):** `experiments/server_27b_1127/` · 팀 제안서: `docs/팀_제안_생각하는_거짓말쟁이.pdf` · 한 장 요약: `마피아_프로젝트_한장요약.pdf`
