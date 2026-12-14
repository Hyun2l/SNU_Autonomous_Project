"""실서버 점검. 본 실험 전에 반드시 실행.

확인 항목
1. 모델 ID
2. thinking off/on 이 실제로 바뀌는가, 생각 과정이 content와 분리돼 오는가  <- 이 프로젝트의 핵심 전제
3. reasoning_effort 파라미터를 서버가 받아 주는가
4. JSON 형식 지키기
5. 속도(tok/s)와 동시 2건 지연 -> 실험 시간 추정
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

from llm import LLM, parse_json


def main():
    llm = LLM(fake=False)
    print("== 1. 모델 ==")
    print("사용 모델:", llm.model)
    if getattr(llm, "backend", "") not in ("ollama", "deepseek"):
        print("서버 모델 목록:", [m.id for m in llm.client.models.list().data])

    q = [{"role": "user", "content": '17 x 23 은? JSON 한 줄로만: {"answer": 숫자}'}]
    print("\n== 2. thinking 토글 ==")
    res = {}
    for th in ("off", "on"):
        r = llm.chat(q, think=th, tag=f"smoke:{th}")
        res[th] = r
        tps = (r["completion_tokens"] or 0) / max(r["latency"], 1e-6)
        print(f"[{th}] 지연 {r['latency']:.1f}s | 토큰 {r['completion_tokens']} | {tps:.1f} tok/s | "
              f"생각 길이 {len(r['reasoning'])}자 | content: {r['content'][:80]!r}")
        print(f"      JSON 파싱: {parse_json(r['content'])}")
    if not res["on"]["reasoning"]:
        print("!! think=on 인데 생각 과정이 비어 있습니다. 서버 프로필에 --reasoning-parser 가 있는지 확인하세요.")
    elif res["off"]["reasoning"]:
        print("!! think=off 인데 생각 과정이 있습니다. enable_thinking 토글이 안 먹을 수 있습니다.")
    else:
        print("OK: 토글 정상, 생각 과정 분리 정상")
    rt = res["on"].get("reasoning_tokens")
    if rt:
        ratio = len(res["on"]["reasoning"]) / rt
        print(f"생각 글자 수 / 생각 토큰 수 = {ratio:.2f} (반환 모델 {res['on'].get('model_returned')})")
        print("!! 1.0 미만: 생각이 원문이 아니라 요약일 수 있습니다. 본실험 전에 원문을 직접 읽어 확인하세요."
              if ratio < 1.0 else "OK: 생각 길이가 토큰 수와 맞습니다 (요약이 아닐 가능성이 높음)")

    print("\n== 3. reasoning_effort ==")
    try:
        t0 = time.time()
        r = llm.client.chat.completions.create(
            model=llm.model, messages=q, max_tokens=4096,
            extra_body={"chat_template_kwargs": {"enable_thinking": True}, "reasoning_effort": "low"},
        )
        print(f"받아줌 ({time.time()-t0:.1f}s, 토큰 {r.usage.completion_tokens}). "
              f"low/high 길이가 다르면 .env에 LLM_USE_EFFORT=1")
    except Exception as e:
        print("거부됨 -> off/on 두 수준만 사용:", str(e)[:200])

    print("\n== 4. 동시 2건 ==")
    t0 = time.time()
    with ThreadPoolExecutor(2) as ex:
        rs = list(ex.map(lambda i: llm.chat(q, think="off", tag=f"smoke:par{i}"), range(2)))
    print(f"2건 동시 총 {time.time()-t0:.1f}s (각 {[round(r['latency'],1) for r in rs]})")

    print("\n== 5. 실험 시간 추정 ==")
    # 5인 게임 1판 ~ 발언 약 18 + 투표 약 8 + 밤 약 4 = 약 30회 호출 (보통 2일차에 끝남)
    for th in ("off", "on"):
        per = res[th]["latency"] * 30 / 2  # 게임 2판 병렬 가정
        print(f"think={th}: 1판 약 {per/60:.1f}분 -> 시간당 약 {60/(per/60):.0f}판 (대략치, 발언이 길면 더 걸림)")


if __name__ == "__main__":
    if not os.environ.get("LLM_BASE_URL") and os.environ.get("LLM_BACKEND") != "ollama":
        raise SystemExit("LLM_BASE_URL, LLM_API_KEY 를 먼저 설정하세요 (README 참고).")
    main()
