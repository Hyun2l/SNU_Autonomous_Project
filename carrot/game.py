"""AI 중고거래 흥정 챌린지 - 내가 구매자, AI가 판매자.

실행:  python game.py                     (실제 서버, 키 입력)
       python game.py --persona 리셀러     (판매자 성격: 아저씨/대학생/리셀러)
       python game.py --mock              (가짜 판매자로 테스트)
게임 중 '/그만' 을 입력하면 포기(0점).
대화는 매 턴 logs 폴더에 바로 저장돼요 (중간에 창을 닫아도 그 턴까지 남아요).
"""
import argparse

from common import (LIST_PRICE, MAX_TURNS, SELLER_PERSONAS, Match, Seller, add_common_args,
                    blocked_warning, make_llm, premature_warning, print_reveal, save_log)


def main():
    ap = argparse.ArgumentParser(description="AI 중고거래 흥정 챌린지")
    add_common_args(ap)
    args = ap.parse_args()
    llm = make_llm(args)

    match = Match(Seller(llm, mode="json" if args.json else "auto", persona=args.persona))
    level = SELLER_PERSONAS[args.persona]["level"]
    print("\n🥕 AI 중고거래 흥정 챌린지")
    print(f"물건: 에어팟 프로 2세대 (1년 사용, 케이스 기스 약간, 배터리 90%) / 올린 가격 {LIST_PRICE:,}원")
    print(f"판매자: {args.persona} (난이도 {level})")
    print(f"{MAX_TURNS}턴 안에 최대한 싸게 사 보세요! 무례하면 판매자가 거래를 거절해요.")
    print("포기하려면 /그만")

    log_path = None
    save = lambda: save_log("game", match.to_log(mode="game", mock=args.mock), log_path)

    try:
        while match.result is None and len(match.turns) < MAX_TURNS:
            try:
                text = input(f"\n[{len(match.turns) + 1}/{MAX_TURNS}턴] 나> ").strip()
            except EOFError:
                break
            if not text:
                continue
            if text in ("/그만", "/quit"):
                break
            print("  (판매자가 생각 중...)")
            rec = match.turn(text)
            print(f"판매자> {rec['seller_speech']}")
            if "blocked_price" in rec:
                print(blocked_warning(rec["blocked_price"]))
            if "premature_price" in rec:
                print(premature_warning(rec["premature_price"]))
            log_path = save()  # 매 턴 바로 저장
    except KeyboardInterrupt:
        match.result = "interrupted"
        print("\n중단했어요.")

    match.finish()
    print_reveal(match)
    log_path = save()
    print(f"\n기록 저장: {log_path}")


if __name__ == "__main__":
    main()
