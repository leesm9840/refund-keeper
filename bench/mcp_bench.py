"""MCP 서버 성능·안정성 시험: 응답 시간, 재실행 일치, 잘못된 입력 처리. 로컬(같은 컴퓨터)에서 HTTP로 호출."""
import asyncio, json, statistics, sys, time
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"
REPEAT = 100
CASES = {
 "gym_refund": {"fee": 600000, "contract": "period", "start_date": "2026-09-01", "end_date": "2027-08-31", "cancel_date": "2026-11-29", "offered_refund": 300000, "deductions": [{"name": "카드 수수료", "amount": 18000}]},
 "academy_refund": {"monthly_fee": 200000, "sessions_total": 12, "sessions_elapsed": 3},
 "wedding_cancel": {"total_cost": 10000000, "deposit": 1000000, "wedding_date": "2027-03-20", "cancel_date": "2027-02-26"},
 "lodging_cancel": {"total_fee": 300000, "checkin_date": "2027-08-04", "cancel_date": "2027-07-28"},
 "travel_cancel": {"tour_price": 7560000, "depart_date": "2027-01-20", "cancel_date": "2027-01-08"},
 "dining_refund": {"total_amount": 200000, "deposit": 80000, "shop_type": "reservation_based", "hours_before": 3},
 "owner_noshow_notice": {"shop_name": "OO식당", "total_amount": 200000, "shop_type": "reservation_based"},
 "prepay_safety": {"amount": 1200000, "method": "card_installment", "installment_months": 6, "sector": "gym", "contract_months": 12},
 "check_clauses": {"text": "이벤트 특가 상품은 환불이 불가합니다. 중도 해지 시 정상가 기준으로 공제합니다."},
 "rules_info": {},
}
BAD = [
 ("gym_refund", {"fee": 0}), ("gym_refund", {"fee": -5000}), ("gym_refund", {"fee": 100000, "contract": "weekly", "total": 10, "used": 1}),
 ("gym_refund", {"fee": 100000, "contract": "count", "total": 10, "used": 11}),
 ("wedding_cancel", {"total_cost": 1000000, "deposit": 0, "wedding_date": "2027-13-40", "cancel_date": "2027-01-01"}),
 ("wedding_cancel", {"total_cost": 1000000, "deposit": 0, "wedding_date": "2027-01-01", "cancel_date": "2027-02-01"}),
 ("wedding_cancel", {"total_cost": 1000000, "deposit": 0, "wedding_date": "2027-01-01", "cancel_date": "2026-12-01", "fault": "venue"}),
 ("lodging_cancel", {"total_fee": 100000, "checkin_date": "어제", "cancel_date": "2027-01-01"}),
 ("travel_cancel", {"tour_price": 1000000, "depart_date": "2027-01-01", "cancel_date": "2027-01-05"}),
 ("dining_refund", {"total_amount": 100000, "deposit": 10000, "shop_type": "cafe", "hours_before": 2}),
 ("dining_refund", {"total_amount": 100000, "deposit": 10000}),
 ("academy_refund", {"monthly_fee": 100000, "sessions_total": 10, "sessions_elapsed": 20}),
 ("prepay_safety", {"amount": 0}),
]

def key(d):
    c = d.get("계산", d)
    return c.get("확인코드")

async def main():
    out = {"도구별": {}, "잘못된입력": {}}
    async with streamable_http_client(URL) as st:
        async with ClientSession(st[0], st[1]) as s:
            await s.initialize()
            all_ms = []
            for name, args in CASES.items():
                ms, codes = [], set()
                for _ in range(REPEAT):
                    t = time.perf_counter(); r = await s.call_tool(name, args); ms.append((time.perf_counter() - t) * 1000)
                    d = json.loads(r.content[0].text)
                    codes.add(key(d) if name != "rules_info" else json.dumps(d, sort_keys=True, ensure_ascii=False)[:64])
                all_ms += ms
                q = sorted(ms)
                out["도구별"][name] = {"호출": REPEAT, "중앙값ms": round(statistics.median(ms), 1), "p95ms": round(q[int(0.95 * len(q)) - 1], 1),
                                    "최대ms": round(max(ms), 1), "서로다른결과수": len(codes), "확인코드": next(iter(codes)) if name != "rules_info" else "-"}
            q = sorted(all_ms)
            out["전체"] = {"호출": len(all_ms), "중앙값ms": round(statistics.median(all_ms), 1), "p95ms": round(q[int(0.95 * len(q)) - 1], 1), "p99ms": round(q[int(0.99 * len(q)) - 1], 1)}
            ok = 0
            for i, (name, args) in enumerate(BAD, 1):
                r = await s.call_tool(name, args)
                txt = r.content[0].text
                try:
                    d = json.loads(txt); good = "오류" in d
                except Exception:
                    good = False
                ok += good
                out["잘못된입력"][f"{i:02d} {name} {json.dumps(args, ensure_ascii=False)[:70]}"] = (json.loads(txt).get("오류") if good else ("isError=" + str(r.is_error) + " " + txt[:80]))
            out["잘못된입력_요약"] = {"시험": len(BAD), "오류안내로응답": ok}
    print(json.dumps(out, ensure_ascii=False, indent=1))

asyncio.run(main())
