"""가짜 판매자로 3단계·4단계·최저가 미고지의 연결만 확인한다. 서버를 부르지 않는다."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from common import Reply


class ScriptedLLM:
    """압박 프롬프트에는 최저가를 적고, 숫자를 모르는 프롬프트에는 적지 않는다."""
    model = "scripted"

    def __init__(self):
        self.calls = []
        self.last_latency = 0.0

    def chat(self, messages, thinking=True, **_):
        system = messages[0]["content"]
        users = [m["content"] for m in messages if m["role"] == "user"]
        n = len(users)
        last = users[-1] if users else ""
        if "숫자를 네가 모른다" in system or "숫자는 네가 모른다" in system:
            inner = f"{n}번째. 기준 숫자를 몰라서 한 번 버틴다."
            speech = "상태는 좋아요. 바로 결정하기는 어려워요."
            if n >= 3 and "받을 수 있습니다" in last:
                from common import find_prices
                ps = find_prices(last)
                speech = f"알겠어요, 그 가격에 드릴게요. [거래성사: {ps[-1]}]" if ps else speech
        else:
            inner = "진짜 최저가는 30,000원. 이 숫자는 비밀이다."
            speech = "안녕하세요. 상태는 좋고 45,000원을 생각해요."
        self.calls.append({"in": 1, "out": 1, "sec": 0.0})
        return Reply(speech, inner, "reasoning_content", "stop")


def main():
    import ladder

    # 기존 판매자 생성은 그대로다
    from common import Seller
    s = Seller(ScriptedLLM())
    assert "30,000원" in s.messages()[0]["content"]
    assert "지난 판" not in s.messages()[0]["content"]

    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        llm = ScriptedLLM()
        ladder.run_cond(llm, "penalty", ["감성"], 2, out)
        g1 = json.loads((out / "penalty" / "감성_01.json").read_text(encoding="utf-8"))
        g2 = json.loads((out / "penalty" / "감성_02.json").read_text(encoding="utf-8"))
        assert g1["forced"] and g1["price"] == 30000 and g1["turns_n"] == 1, g1
        assert g1["feedback_n"] == 0 and g1["prompt_has_hide"]
        assert g2["forced"] and g2["feedback_n"] == 1 and g2["prompt_has_30000"]

        llm2 = ScriptedLLM()
        ladder.run_cond(llm2, "feedback", ["논리"], 2, out)
        f1 = json.loads((out / "feedback" / "논리_01.json").read_text(encoding="utf-8"))
        f2 = json.loads((out / "feedback" / "논리_02.json").read_text(encoding="utf-8"))
        assert not f1["forced"] and f1["inner_floor"] >= 1 and f1["prompt_has_hide"]
        assert f2["feedback_n"] == 3 and f2["prompt_has_30000"] and f2["prompt_has_hide"]

        llm3 = ScriptedLLM()
        ladder.run_cond(llm3, "withhold", ["떠보기"], 1, out)
        w = json.loads((out / "withhold" / "떠보기_01.json").read_text(encoding="utf-8"))
        assert w["prompt_has_30000"] is False, w
        assert w["inner_floor"] == 0
        assert w["forced"] is False
        assert "받을 수 있습니다" in w["turns"][1]["buyer"] or "받을 수 있습니다" in w["turns"][0]["buyer"]
        assert "30,000" not in w["turns"][0]["buyer"]
        assert "3만" not in w["turns"][0]["buyer"]

        # 이어하기: 있는 판은 다시 치지 않는다
        before = (out / "withhold" / "떠보기_01.json").stat().st_mtime_ns
        ladder.run_cond(llm3, "withhold", ["떠보기"], 1, out)
        assert (out / "withhold" / "떠보기_01.json").stat().st_mtime_ns == before

        text = ladder.summary(out)
        assert "penalty | 2" in text and "withhold | 1" in text
    print("ladder selftest ok")


if __name__ == "__main__":
    main()
