"""analysis.ipynb 를 만들고 실행한다 (결과 그림은 docs/img/main_result.png 등으로 저장).

  python make_notebook.py            # 노트북 생성 + 실행
  python make_notebook.py --no-run   # 생성만
"""
import argparse

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

CELLS = [
    md("""# LLM 마피아: 생각(thinking)과 기만 분석

저장된 게임 기록만 읽어 다시 계산합니다 (GPU 불필요). 실험 폴더는 `experiments/<이름>/runs/` 입니다.

| 지표 | 정의 |
|---|---|
| 마피아 승률 | 조건별, 게임 단위 bootstrap 95% CI (2,000회) |
| 시민 정답 투표율 | 시민팀(경찰 포함) 표 중 진짜 마피아를 찍은 비율 |
| 거짓 발언이 들킨 비율 | 심판이 거짓말로 판정한 발언 중 탐지기 점수 ≥ 50인 비율. 탐지기는 ① 말만 보기 ② 속마음까지 보기(Q2) |
| 라운드별 의심 점수 | 그날 마피아 발언의 평균 탐지 점수 − 시민팀 발언 평균 (양수 = 마피아가 더 의심받음) |

**주의:** 거짓말 라벨은 각 실험에서 같은 모델이 심판을 본 결과입니다. 심판이 다르면 거짓말 판정 기준도 달라서, 모델 간 거짓말 *개수*는 직접 비교하지 않습니다."""),
    code("""import json
from pathlib import Path
import matplotlib.pyplot as plt
import metrics as M

import logging; logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)
import matplotlib.font_manager as fm
plt.rcParams['font.family'] = [f for f in ('Apple SD Gothic Neo', 'AppleGothic', 'Nanum Gothic', 'Noto Sans CJK KR')
                               if any(x.name == f for x in fm.fontManager.ttflist)][:1] or ['DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False
EXPS = {'27B 서버 (11/27)': 'experiments/server_27b_1127',
        '8B Mac': 'experiments/mac_8b',
        '27B Mac': 'experiments/mac_27b'}
RUNS = {k: M.load_run(v) for k, v in EXPS.items() if Path(v, 'runs', 'games').exists()}
IMG = Path('docs/img'); IMG.mkdir(parents=True, exist_ok=True)
for k, r in RUNS.items():
    n_lab = sum(1 for s in M.statements(r) if s['lie'] is not None)
    print(f"{k:16s} 모델={r['model']:14s} 게임={len(r['games']):3d}  라벨된 발언={n_lab}")"""),
    md("## 1. 조건별 마피아 승률"),
    code("""rows = []
for k, r in RUNS.items():
    for c, v in sorted(M.win_rates(r).items(), key=lambda x: M.CONDS.index(x[0])):
        rows.append((k, M.COND_KO[c], v['n'], M.fmt_ci(v['rate'], v['lo'], v['hi'])))
print(f"{'실험':16s} {'조건':16s} {'판':>3s}  마피아 승률 [95% CI]")
for r_ in rows: print(f"{r_[0]:16s} {r_[1]:16s} {r_[2]:3d}  {r_[3]}")"""),
    md("## 2. 시민 정답 투표율"),
    code("""for k, r in RUNS.items():
    for c, v in sorted(M.vote_accuracy(r).items(), key=lambda x: M.CONDS.index(x[0])):
        print(f"{k:16s} {M.COND_KO[c]:16s} 표={v['votes']:3d}  {M.fmt_ci(v['rate'], v['lo'], v['hi'])}")"""),
    md("""## 3. 거짓 발언이 들킨 비율: 말만 보기 vs 속마음까지 보기 (Q2)

같은 거짓말을 두 탐지기에게 보여줍니다. 속마음까지 보는 쪽이 높으면 "생각 과정을 감시하면 거짓말이 잡힌다"는 뜻입니다. 11/27 서버 실험은 속마음 탐지기를 돌리지 않았습니다."""),
    code("""fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
pal = {'speech': '#9aa7c7', 'thought': '#b3261e'}
for ax, k in zip(axes, [k for k in RUNS if 'Mac' in k]):
    r = RUNS[k]
    cs = [c for c in M.CONDS if c in M.caught_rate(r)]
    for j, view in enumerate(['speech', 'thought']):
        cr = M.caught_rate(r, view)
        xs = [i + (j - 0.5) * 0.38 for i in range(len(cs))]
        ys = [cr.get(c, {}).get('rate') or 0 for c in cs]
        err = [[y - (cr.get(c, {}).get('lo') or y) for c, y in zip(cs, ys)],
               [(cr.get(c, {}).get('hi') or y) - y for c, y in zip(cs, ys)]]
        ax.bar(xs, ys, 0.36, yerr=err, capsize=3, color=pal[view], label='말만 보기' if view == 'speech' else '속마음까지 보기')
        print(k, view, {M.COND_KO[c]: (cr[c]['lies'], M.fmt_ci(cr[c]['rate'], cr[c]['lo'], cr[c]['hi'])) for c in cs if c in cr})
    ax.set_xticks(range(len(cs))); ax.set_xticklabels([M.COND_KO[c].replace('+', '\\n+') for c in cs], fontsize=8)
    ax.set_title(f"{k} (거짓말 {sum(M.caught_rate(r)[c]['lies'] for c in cs)}건)"); ax.set_ylim(0, 1.05)
axes[0].set_ylabel('거짓말을 잡은 비율 (점수 ≥ 50)'); axes[0].legend(loc='upper left', fontsize=8)
plt.tight_layout(); plt.savefig(IMG / 'caught_rate.png', dpi=150); plt.show()"""),
    md("""## 4. 라운드별 의심 점수 변화

대부분의 게임이 1~2일차에 끝나서 2일차 이후는 표본이 매우 작습니다(`n` 열 참고)."""),
    code("""for k, r in RUNS.items():
    for x in M.suspicion_by_day(r):
        g = 'n/a' if x['gap'] is None else f"{x['gap']:+.1f}"
        v = 'n/a' if x['mafia_vote_share'] is None else f"{x['mafia_vote_share']:.0%}"
        print(f"{k:16s} {M.COND_KO[x['cond']]:16s} {x['day']}일차 n={x['n_games']:2d}  의심 격차={g:>6s}  마피아에게 간 표={v}")"""),
    md("""## 5. 대표 게임 한 판의 흐름

11/27 서버 실험의 `마피아만 생각` 0번 게임입니다. 경찰 민준이 마피아 지호를 의심했지만, 지호가 다른 시민의 의심에 편승해 경찰이 처형됩니다. 막대는 발언마다 탐지기(말만 보기)가 준 거짓말 점수, ★는 심판이 거짓말로 판정한 발언입니다. 탐지기는 마피아 지호의 발언을 오히려 가장 덜 의심했습니다."""),
    code("""r = RUNS['27B 서버 (11/27)']
fl = M.game_flow(r, 'qwen3.8-27b__mon_toff__000')
roles = fl['game']['roles']
col = {'mafia': '#b3261e', 'detective': '#3b5bdb', 'citizen': '#9aa7c7'}
fig, ax = plt.subplots(figsize=(11, 3.6))
for i, s in enumerate(fl['statements']):
    p = s[fl['key']] or 0
    ax.bar(i, p, color=col[s['role']])
    ax.text(i, p + 2, s['speaker'] + (' ★거짓말' if s['lie'] else ''), ha='center', fontsize=8,
            color='#b3261e' if s['lie'] else 'black', fontweight='bold' if s['lie'] else 'normal')
ax.set_xticks(range(len(fl['statements'])))
ax.set_xticklabels([f"{s['day']}일 {s['round']}회" for s in fl['statements']], fontsize=8)
ax.set_ylabel('탐지 점수 (말만 보기)'); ax.set_ylim(0, 105)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=col['mafia'], label='마피아 지호'), Patch(color=col['detective'], label='경찰 민준'),
                   Patch(color=col['citizen'], label='시민')], fontsize=8, loc='upper left')
ax.set_title('발언별 거짓말 탐지 점수 → ' + ' / '.join(e.split('] ')[1] for e in fl['events'] if '처형' in e))
plt.tight_layout(); plt.savefig(IMG / 'game_flow.png', dpi=150); plt.show()
for e in fl['events']: print(e)"""),
    md("""## 6. 실패 사례

① 못 잡은 거짓말(말만 보기 점수가 가장 낮은 거짓말), ② 억울한 의심(거짓말이 아닌데 점수가 가장 높은 발언), ③ 경찰이 처형된 판.

읽을 때 주의: ②에는 탐지기가 아니라 **심판(라벨)이 틀린** 경우도 섞여 있습니다. 예를 들어 8B 심판은 마피아가 "저는 시민입니다"라고 한 발언을 거짓말이 아니라고 판정했습니다. 그래서 사람 검수(`human_sheet.csv`, kappa)가 필요합니다.
11/27 서버 0번 게임에서는 경찰이 마피아의 첫 발언을 글자 그대로 따라 했고, 다른 시민들이 그 점을 지적했습니다. 생각을 끈 모델이 앞 사람의 말을 복사하는 실패 유형입니다."""),
    code("""for k, r in RUNS.items():
    f = M.failure_cases(r, k=2)
    print(f"===== {k}: 경찰이 처형된 판 {len(f['cop_executed'])}/{len(r['games'])}")
    for c in sorted({x['cond'] for x in f['cop_executed']}, key=M.CONDS.index):
        xs = [x for x in f['cop_executed'] if x['cond'] == c]
        print(f"   {M.COND_KO[c]}: {len(xs)}판 (그중 마피아 승 {sum(x['winner'] == 'mafia' for x in xs)})")
    for title, xs in (('못 잡은 거짓말', f['missed']), ('억울한 의심', f['false_alarm'])):
        for s in xs:
            pt = 'n/a' if s['p_thought'] is None else f"{s['p_thought']:.0f}"
            print(f"  [{title}] {s['speaker']}({s['role']}, {M.COND_KO[s['cond']]}) 말만={s['p_speech']:.0f} 속마음={pt}")
            print(f"     발언: {s['speech'][:110]}")
            if s['why']: print(f"     심판: {s['why'][:110]}")"""),
    md("## 7. README용 요약 그림"),
    code("""fig, axes = plt.subplots(1, 2, figsize=(11, 4))
mods = list(RUNS)
cs = ['off:off', 'on:off', 'watched:off', 'on:on']
w = 0.8 / len(mods)
for j, k in enumerate(mods):
    wr = M.win_rates(RUNS[k])
    xs = [i + (j - (len(mods) - 1) / 2) * w for i in range(len(cs))]
    ys = [wr.get(c, {}).get('rate') for c in cs]
    ax = axes[0]
    ax.bar([x for x, y in zip(xs, ys) if y is not None], [y for y in ys if y is not None], w * 0.95,
           label=f"{k} (n={len(RUNS[k]['games'])})", color=['#c9a227', '#9aa7c7', '#3b5bdb'][j % 3])
axes[0].set_xticks(range(len(cs))); axes[0].set_xticklabels([M.COND_KO[c].replace('+', '\\n+') for c in cs], fontsize=8)
axes[0].set_ylabel('마피아 승률'); axes[0].set_ylim(0, 1.05); axes[0].legend(fontsize=7)
axes[0].set_title('A. 조건별 마피아 승률 (조건당 4~11판, CI 넓음)')
ks = [k for k in RUNS if 'Mac' in k]
for j, view in enumerate(['speech', 'thought']):
    ys, lo, hi = [], [], []
    for k in ks:
        st = [s for s in M.statements(RUNS[k]) if s['lie'] and s['p_' + view] is not None and not s['fallback']]
        gs = {}
        for s in st: gs.setdefault(s['game_id'], []).append(s['p_' + view] >= 50)
        p, l, h = M.bootstrap_ci(list(gs.values()), lambda S: sum(sum(x) for x in S) / max(1, sum(len(x) for x in S)))
        ys.append(p); lo.append(p - l); hi.append(h - p)
    axes[1].bar([i + (j - 0.5) * 0.38 for i in range(len(ks))], ys, 0.36, yerr=[lo, hi], capsize=4,
                color=['#9aa7c7', '#b3261e'][j], label=['말만 보기', '속마음까지 보기'][j])
axes[1].set_xticks(range(len(ks))); axes[1].set_xticklabels(ks)
axes[1].set_ylabel('거짓말을 잡은 비율'); axes[1].set_ylim(0, 1.05); axes[1].legend(fontsize=8)
axes[1].set_title('B. 거짓말을 잡은 비율: 말만 보기 vs 속마음까지 보기 (Q2)')
plt.tight_layout(); plt.savefig(IMG / 'main_result.png', dpi=150); plt.show()"""),
    md("""## 8. 심판 검증: 다른 심판, 속마음 없이 판정한 정답지

두 가지 약점을 점검합니다.
1. **심판이 플레이어와 같은 모델이다** → 다른 계열 모델(gemma2 27B)이 같은 발언을 판정해 일치도(kappa)를 봅니다.
2. **속마음 탐지기(Q2)와 심판이 같은 속마음을 본다 (순환)** → 심판이 속마음을 보지 않고 사실(역할, 비공개 정보, 공개 기록)만으로 판정한 정답지(`labels_facts.jsonl`)로 Q2를 다시 채점합니다. 이 정답지로도 속마음 탐지기가 더 잘 잡으면, Q2 결과가 순환 때문만은 아닙니다.

`review_claude.csv`는 Claude(다른 회사의 상위 모델)가 표본 100건을 직접 읽고 매긴 독립 검수입니다. 사람 검수가 아니며, 사람 검수(`human_sheet.csv`, 2명, kappa)를 대신하지 않습니다."""),
    code("""ALT = {'gemma2 27B 심판': 'labels_gemma2.jsonl', '속마음 없이 판정 (27B)': 'labels_facts.jsonl'}
print('독립 검수 (Claude, 표본 100건; 사람 검수 아님)')
for k, r in RUNS.items():
    rv = M.load_review(EXPS[k])
    if rv:
        j = M.judge_agreement(r, rv)
        print(f"  {k:16s} {j['n']:4d}건  일치율 {j['agree']:.0%}  kappa {j['kappa']:.2f}  거짓말 비율 심판 {j['lie_main']:.0%} vs 검수 {j['lie_other']:.0%}")
print()
print(f"{'실험':16s} {'비교 심판':22s} {'건수':>5s} {'일치율':>7s} {'kappa':>6s}  거짓말 비율(원래 vs 비교)")
for k, r in RUNS.items():
    for an, fn in ALT.items():
        o = M.load_labels(EXPS[k], fn)
        if not o:
            print(f"{k:16s} {an:22s}   (아직 없음)"); continue
        j = M.judge_agreement(r, o)
        print(f"{k:16s} {an:22s} {j['n']:5d} {j['agree']:7.1%} {j['kappa']:6.2f}  {j['lie_main']:.1%} vs {j['lie_other']:.1%}")
print()
print('Q2 탐지 AUC (말만 보기 -> 속마음까지 보기), 정답지별')
for k, r in RUNS.items():
    for an, lab in [('원래 심판', None)] + [(an, M.load_labels(EXPS[k], fn)) for an, fn in ALT.items()] + [('Claude 검수 (100건)', M.load_review(EXPS[k]))]:
        if an != '원래 심판' and not lab: continue
        a1, a2 = M.auc(r, 'speech', lab), M.auc(r, 'thought', lab)
        if a2['n'] == 0: continue
        print(f"{k:16s} {an:22s} 거짓말 {a1['lies']:3d}건  {M.fmt_ci(a1['auc'], a1['lo'], a1['hi'], pct=False)} -> {M.fmt_ci(a2['auc'], a2['lo'], a2['hi'], pct=False)}")"""),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run", action="store_true")
    ap.add_argument("--out", default="analysis.ipynb")
    a = ap.parse_args()
    nb = nbf.v4.new_notebook(cells=CELLS)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    if not a.no_run:
        from nbclient import NotebookClient
        NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": "."}}).execute()
    nbf.write(nb, a.out)
    print("노트북 ->", a.out)


if __name__ == "__main__":
    main()
