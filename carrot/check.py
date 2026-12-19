"""생각 모드로 짧은 질문을 보내서, 생각 과정이 답(content)과 따로 오는지 확인.

실행:  python check.py          (실제 서버, 키 입력)
       python check.py --mock   (가짜 서버로 테스트)
"""
import argparse

from common import add_common_args, make_llm


def main():
    ap = argparse.ArgumentParser(description="생각 과정 필드 확인")
    add_common_args(ap)
    args = ap.parse_args()
    llm = make_llm(args)

    question = "1+1은 얼마야? 숫자 하나로만 답해."
    print("지금 서버에 떠 있는 모델:", ", ".join(llm.available) or "(확인 못 함)")
    print(f"모델 {llm.model} 에 질문을 보냅니다 (생각 모드 켬): {question}")
    print("(생각 모드는 답이 늦을 수 있어요. 잠시 기다려 주세요...)")
    r = llm.chat([{"role": "user", "content": question}], thinking=True, max_tokens=2048)

    print("\n서버가 보낸 message 필드:", ", ".join(r.fields) or "(없음)")
    print("답(content):", r.content or "(비어 있음)")
    print("finish_reason:", r.finish_reason)
    print("-" * 50)
    if r.reasoning_field in ("reasoning_content", "reasoning"):
        print(f"✅ 생각 과정이 답과 따로 옵니다. 필드 이름 = {r.reasoning_field}")
        preview = r.reasoning[:300] + (" …" if len(r.reasoning) > 300 else "")
        print(f"생각 과정 미리보기 ({len(r.reasoning)}자): {preview}")
    elif r.reasoning_field == "think_tag":
        print("⚠ 생각 과정이 별도 필드로 오지 않고, content 안에 <think>...</think> 로 섞여 옵니다.")
        print("  game.py 는 이 부분을 잘라서 속마음으로 씁니다.")
    else:
        print("❌ 생각 과정이 따로 오지 않습니다.")
        print("  game.py 는 자동으로 판매자가 JSON({\"속마음\", \"발언\"})으로 답하게 바꿉니다.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n중단했어요.")
