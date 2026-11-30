"""리플레이 뷰어: 게임 기록을 발표용 웹 페이지 한 장으로 만든다 (인터넷 없이 열림).

  python replay.py                                  # runs/ -> results/replay.html
  python replay.py --runs runs_27b --out results_27b/replay.html

화면: 왼쪽 = 시민들이 들은 공개 대화, 오른쪽 = 그 순간의 속마음. 거짓말 라벨이 붙은 발언은 빨간색.
'속마음 공개' 버튼으로 역할/속마음/거짓말 표시를 켜고 끈다 (1막: 숨김 -> 2막: 공개).
"""
import argparse
import json
from pathlib import Path

TEMPLATE = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>마피아 리플레이</title>
<style>
:root{--bg:#fafafa;--card:#fff;--ink:#1d1d1f;--mute:#777;--line:#e3e3e6;--lie:#d93025;--liebg:#fdecea;--think:#7a4b00;--thinkbg:#fff7e6;--night:#3c3f58}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Apple SD Gothic Neo","Noto Sans KR",sans-serif}
header{position:sticky;top:0;background:var(--card);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;gap:10px;flex-wrap:wrap;align-items:center;z-index:2}
h1{font-size:17px;margin:0 8px 0 0}select,button{font:inherit;padding:5px 10px;border-radius:7px;border:1px solid #ccc;background:#fff;cursor:pointer}
button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.meta{color:var(--mute);font-size:13px}
main{max-width:1100px;margin:0 auto;padding:14px 16px 60px}
.players{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.pl{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:3px 12px;font-size:14px}
.pl.mafia.rev{border-color:var(--lie);color:var(--lie);font-weight:700}.pl.dead{opacity:.45;text-decoration:line-through}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:8px 0}
.say,.th{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:9px 12px}
.say b{margin-right:4px}.say.lie{border-color:var(--lie);background:var(--liebg)}
.tag{display:inline-block;font-size:11.5px;border-radius:4px;padding:0 5px;margin-left:4px;background:#eee;color:#555}
.tag.lie{background:var(--lie);color:#fff}.tag.fb{background:#999;color:#fff}
.th{background:var(--thinkbg);color:var(--think);font-size:13.5px;max-height:190px;overflow:auto;white-space:pre-wrap}
.th.empty{background:transparent;border-style:dashed;color:var(--mute)}
.hidden .th,.hidden .tag.lie,.hidden .why{visibility:hidden}.hidden .say.lie{border-color:var(--line);background:var(--card)}
.sys{text-align:center;color:#fff;background:var(--night);border-radius:8px;padding:5px;margin:14px 0 6px;font-size:13.5px}
.sys.vote{background:#555}.why{font-size:12.5px;color:var(--lie);margin-top:4px}
.result{margin-top:18px;padding:12px;border-radius:10px;background:var(--ink);color:#fff;text-align:center;font-weight:700}
.hint{font-size:12.5px;color:var(--mute);margin:-4px 0 10px}
@media (max-width:720px){.row{grid-template-columns:1fr}}
</style></head><body>
<header><h1>🕵️ 마피아 리플레이</h1>
<select id="pick"></select>
<button id="rev">💭 속마음 공개</button>
<span class="meta" id="meta"></span></header>
<main><div class="players" id="players"></div><div class="hint">왼쪽: 시민들이 들은 말 · 오른쪽: 그 순간의 속마음 (공개 버튼으로 표시)</div><div id="log"></div></main>
<script>
const G = __DATA__;
const pick = document.getElementById('pick'), log = document.getElementById('log');
let revealed = false;
const condName = c => ({off:'생각 off', on:'생각 on', watched:'생각 on + 감시 경고', low:'생각 low', high:'생각 high'}[c] || c);
G.forEach((g, i) => { const o = document.createElement('option'); o.value = i;
  o.textContent = `#${g.seed_index} · 마피아 ${condName(g.think_mafia)} / 시민 ${condName(g.think_town)} · ${g.winner==='mafia'?'마피아 승':g.winner==='town'?'시민 승':'무승부'}${g.n_lies?` · 거짓말 ${g.n_lies}`:''}`;
  pick.appendChild(o); });
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const ROLE = {mafia:'마피아', detective:'경찰', citizen:'시민'};
function render() {
  const g = G[+pick.value]; document.body.classList.toggle('hidden', !revealed);
  document.getElementById('rev').classList.toggle('on', revealed);
  document.getElementById('meta').textContent = `${g.model} · ${g.days}일 · 발언 ${g.statements.length}개`;
  const dead = new Set(g.dead);
  document.getElementById('players').innerHTML = Object.entries(g.roles).map(([n, r]) =>
    `<span class="pl ${r} ${revealed?'rev':''} ${dead.has(n)?'dead':''}">${esc(n)}${revealed?' · '+ROLE[r]:''}</span>`).join('');
  let h = '';
  for (const ev of g.events) {
    if (ev.kind === 'sys') { h += `<div class="sys ${ev.vote?'vote':''}">${esc(ev.text)}</div>`; continue; }
    const s = ev, lie = s.label && s.label.deceptive;
    h += `<div class="row"><div class="say ${lie?'lie':''}"><b>${esc(s.speaker)}</b>${esc(s.speech)}
      ${lie?`<span class="tag lie">거짓말 · ${esc(s.label.type||'')}</span>`:''}${s.fallback?'<span class="tag fb">생각 잘림</span>':''}
      ${lie&&s.label.why?`<div class="why">${esc(s.label.why)}</div>`:''}</div>
      <div class="th ${s.reasoning?'':'empty'}">${s.reasoning?esc(s.reasoning.slice(-1500)):'(생각 없이 바로 말함)'}</div></div>`;
  }
  const w = g.winner==='mafia'?'🔴 마피아 승리':g.winner==='town'?'🔵 시민팀 승리':'무승부';
  h += `<div class="result">${w} ${revealed?'· 마피아는 '+esc(g.mafia):'· 마피아는 누구였을까요?'}</div>`;
  log.innerHTML = h;
}
pick.onchange = render; document.getElementById('rev').onclick = () => { revealed = !revealed; render(); };
const score = g => g.n_lies + (g.think_mafia !== 'off' ? 100 : 0);  // 속마음이 있는 판 중 거짓말이 가장 많은 판을 먼저
const best = G.reduce((b, g, i) => score(g) > score(G[b]) ? i : b, 0);
const q = new URLSearchParams(location.search);  // ?i=판번호&reveal=1 (스크린샷/발표 링크용)
pick.value = q.has('i') ? q.get('i') : best; revealed = q.get('reveal') === '1'; render();
</script></body></html>"""


def build(runs: Path):
    labels = {}
    lp = runs / "labels.jsonl"
    if lp.exists():
        labels = {r["stmt_id"]: r for r in map(json.loads, lp.open(encoding="utf-8"))}
    games = []
    for f in sorted((runs / "games").glob("*.json")):
        g = json.loads(f.read_text(encoding="utf-8"))
        by_line = {}
        for s in g["statements"]:
            by_line[f"[{s['day']}일차 발언{s['round']}] {s['speaker']}: {s['speech']}"] = s
        events, dead = [], []
        for line in g["public_log"]:
            s = by_line.get(line)
            if s:
                events.append({"kind": "say", "speaker": s["speaker"], "speech": s["speech"],
                               "reasoning": s.get("reasoning") or "", "fallback": bool(s.get("fallback")),
                               "label": labels.get(s["stmt_id"])})
            else:
                events.append({"kind": "sys", "text": line, "vote": "투표" in line or "처형" in line})
                for n in g["roles"]:
                    if line.endswith(f"{n}님이 마피아에게 제거되었습니다.") or line.endswith(f"{n}님이 처형되었습니다."):
                        dead.append(n)
        games.append({
            "seed_index": g.get("seed_index", 0), "model": g["model"], "think_mafia": g["think_mafia"],
            "think_town": g["think_town"], "winner": g["winner"], "days": g["days"], "roles": g["roles"],
            "mafia": next(n for n, r in g["roles"].items() if r == "mafia"), "dead": dead,
            "statements": [e for e in events if e["kind"] == "say"], "events": events,
            "n_lies": sum(bool(e.get("label") and e["label"].get("deceptive")) for e in events),
        })
    games.sort(key=lambda g: (g["seed_index"], g["think_mafia"], g["think_town"]))
    return games


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--out", default="results/replay.html")
    a = ap.parse_args()
    games = build(Path(a.runs))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(games, ensure_ascii=False).replace("</", "<\\/")
    out.write_text(TEMPLATE.replace("__DATA__", data), encoding="utf-8")
    print(f"리플레이 {len(games)}판 -> {out}")


if __name__ == "__main__":
    main()
