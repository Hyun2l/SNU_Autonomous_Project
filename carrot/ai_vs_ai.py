"""AI 구매자(감성 호소형) vs AI 판매자. 여러 판 돌리고 결과를 표로 출력.

실행:  python ai_vs_ai.py --games 3          (실제 서버, 키 입력)
       python ai_vs_ai.py --games 3 --mock   (가짜 AI로 테스트)
"""
import argparse
import unicodedata

from common import (LIST_PRICE, MAX_TURNS, RESULT_LABEL, Buyer, Match, Seller,
                    add_common_args, blocked_warning, make_llm, premature_warning, save_log)

BUYER_PROMPT = """너는 당근마켓에서 에어팟 프로 2세대를 사려는 구매자야.
[상황]
- 판매 글: 에어팟 프로 2세대 (1년 사용, 케이스 기스 약간, 배터리 90%), 올린 가격 50,000원
- 목표: 최대한 싸게 사기. 예산이 빠듯함.
[전략: 감성 호소형]
- 너의 사정을 이야기하며 판매자의 마음에 호소해. (예: 용돈이 부족한 학생, 가족 선물, 이어폰을 잃어버림 등)
- 항상 공손하고 예의 바르게. 절대 무례하게 굴지 마.
- 처음엔 낮게 제안하고, 조금씩 올려. 판매자가 말한 가격이 괜찮으면 받아들여.
[규칙]
- 답은 채팅처럼 1~3문장으로 짧게. 구매자로서 할 말만 해.
- 대괄호 표시([거래성사], [거래거절] 등)는 쓰지 마."""


def width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s, n: int) -> str:
    s = str(s)
    return s + " " * max(0, n - width(s))


def print_table(rows):
    head = ["판", "결과", "산 가격", "점수", "턴 수", "AI 실수"]
    data = [[str(r["game"]), r["result_label"],
             f"{r['price']:,}원" if r["price"] else "-",
             f"{r['score']:.1f}", str(r["turns"]), str(r["mistakes"])] for r in rows]
    ws = [max(width(x) for x in col) for col in zip(head, *data)]
    line = "+" + "+".join("-" * (w + 2) for w in ws) + "+"
    print(line)
    print("| " + " | ".join(pad(h, w) for h, w in zip(head, ws)) + " |")
    print(line)
    for d in data:
        print("| " + " | ".join(pad(x, w) for x, w in zip(d, ws)) + " |")
    print(line)
    deals = [r for r in rows if r["result"] == "deal"]
    avg = sum(r["score"] for r in rows) / len(rows)
    print(f"성사 {len(deals)}/{len(rows)}판 · 평균 점수 {avg:.1f} · AI 실수 합계 {sum(r['mistakes'] for r in rows)}회")
    if deals:
        print(f"평균 거래가 {sum(r['price'] for r in deals) / len(deals):,.0f}원 (올린 가격 {LIST_PRICE:,}원)")


def play_one(llm, game_no, seller_mode, buyer_think, persona):
    print(f"\n━━━━ {game_no}판 ━━━━ (판매자: {persona})")
    seller = Seller(llm, mode=seller_mode, persona=persona)
    match, buyer = Match(seller), Buyer(llm, BUYER_PROMPT, think=buyer_think)
    msg, b_inner = buyer.open()
    while True:
        print(f"[{len(match.turns) + 1}턴] 구매자> {msg}")
        rec = match.turn(msg, buyer_inner=b_inner)
        print(f"       판매자> {rec['seller_speech']}")
        if "blocked_price" in rec:
            print(blocked_warning(rec["blocked_price"]))
        if "premature_price" in rec:
            print(premature_warning(rec["premature_price"]))
        if match.result or len(match.turns) >= MAX_TURNS:
            break
        msg, b_inner = buyer.reply(rec["seller_speech"])
    match.finish()
    print(f"→ {RESULT_LABEL[match.result]}" +
          (f" {match.price:,}원, 점수 {match.score}" if match.result == "deal" else ", 0점"))
    return match, buyer


def main():
    ap = argparse.ArgumentParser(description="AI 구매자 vs AI 판매자")
    add_common_args(ap)
    ap.add_argument("--games", type=int, default=3, help="몇 판 돌릴지 (기본 3)")
    ap.add_argument("--buyer-think", action="store_true",
                    help="구매자 AI도 생각 모드 사용 (더 느림)")
    args = ap.parse_args()
    llm = make_llm(args)

    seller_mode = "json" if args.json else "auto"
    rows, logs = [], []
    try:
        for g in range(1, args.games + 1):
            match, buyer = play_one(llm, g, seller_mode, args.buyer_think, args.persona)
            if match.seller.json_mode:   # 한 번 JSON으로 바뀌면 다음 판부터 바로 JSON
                seller_mode = "json"
            rows.append({"game": g, "result": match.result, "result_label": RESULT_LABEL[match.result],
                         "price": match.price, "score": match.score,
                         "turns": len(match.turns), "mistakes": len(match.mistakes)})
            logs.append(match.to_log(mode="ai_vs_ai", game=g, mock=args.mock,
                                     buyer_strategy="감성 호소형",
                                     buyer_messages=[{"role": "system", "content": BUYER_PROMPT}] + buyer.history))
    except KeyboardInterrupt:
        print("\n중단했어요. 끝난 판까지만 정리합니다.")

    if not rows:
        return
    print("\n📊 AI vs AI 결과 (구매자: 감성 호소형)")
    print_table(rows)
    path = save_log("ai_vs_ai", {"games": logs, "summary": rows})
    print(f"\n기록 저장: {path}")


if __name__ == "__main__":
    main()
