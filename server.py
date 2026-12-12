"""환불 지킴이 MCP 서버 (Streamable HTTP, 엔드포인트 /mcp).

- 도구는 전부 결정적 계산이다. 같은 입력이면 같은 결과와 같은 확인코드가 나온다.
- 입력 내용은 저장하지 않는다(요청을 처리한 뒤 버린다).
- 금액 판단은 도구가 한다. 모델은 대화로 필요한 값을 받고, 결과를 그대로 전달한다.
"""
from __future__ import annotations

import os

from mcp.server.mcpserver import MCPServer

import functools

from engine import (ENGINE_VERSION, RULESET_ID, SOURCES, RuleError, academy_refund as _academy,
                    check_clauses as _clauses, check_offer, dining_refund as _dining,
                    gym_refund as _gym, lodging_cancel as _lodging, lodging_schedule,
                    next_steps, owner_notice as _owner, request_message, short_summary,
                    wedding_cancel as _wedding, wedding_schedule, travel_cancel as _travel,
                    travel_schedule, prepay_check, closure_help, business_status)
from engine import core as _core

INSTRUCTIONS = """계약을 취소·해지할 때 돌려받을 금액을 법령·공정위 기준으로 계산해 주는 도구입니다.

쓰는 순서
1) 업종을 확인합니다: 헬스장·PT(gym_refund), 학원(academy_refund), 예식장(wedding_cancel),
   숙박(lodging_cancel), 해외 패키지여행(travel_cancel), 음식점 예약(dining_refund).
   가게 사장님이면 owner_noshow_notice. 계약하기 전이거나 가게가 문을 닫았으면 prepay_safety.
2) 도구에 필요한 값이 빠져 있으면 추측하지 말고 사용자에게 물어봅니다(결제 금액, 날짜, 이용 일수 등).
3) 금액은 반드시 도구로 계산합니다. 모델이 직접 계산하거나 도구 결과의 숫자를 바꾸지 않습니다.
4) 답에는 '기준환급액(또는 위약금)', '근거', '확인코드'를 그대로 넣습니다.
   근거의 '구분'이 법령이면 법으로 정해진 기준, 고시이면 공정위 권고 기준이라고 구분해 말합니다.
5) 업체가 제시한 금액이 있으면 gym_refund의 offered_refund와 deductions에 넣어 차액을 확인합니다.
6) 결과의 '달력일정'이 있으면 톡캘린더 등록을 제안하고, '요약'은 카카오톡 나와의 채팅으로 보낼 수 있습니다.
7) 결과의 '주의'와 '안내'를 빼지 않습니다. 이 도구는 법률 자문이 아닙니다.
8) prepay_safety의 '사업자상태'만 실시간 조회값입니다. 반드시 조회시각과 함께 전달하고, 영업 중이라는 결과를
   '안전하다'는 뜻으로 바꿔 말하지 않습니다.
9) 도구가 다루지 않는 업종·상황이면 그렇다고 말하고 1372 소비자상담센터를 안내합니다."""

app = MCPServer(name="refund-keeper", title="환불 지킴이 — 취소·해지 환불 계산",
                version=ENGINE_VERSION, instructions=INSTRUCTIONS)


def friendly(fn):
    """입력 오류는 예외 대신 '오류' 결과로 돌려준다(모델이 사용자에게 다시 물어볼 수 있게)."""
    @functools.wraps(fn)
    def inner(*a, **k):
        try:
            return fn(*a, **k)
        except RuleError as e:
            return {"오류": str(e), "안내": "값을 확인해 다시 알려 주세요. 금액은 원 단위 숫자, 날짜는 YYYY-MM-DD 형식입니다."}
    return inner


def _wrap(result: dict, shop_name: str = "", today: str = "", make_request: bool = True) -> dict:
    out = {"계산": result, "요약": short_summary(result)["요약"]}
    if make_request and ("기준환급액" in result or "정산" in result):
        req = request_message(result, shop_name=shop_name, today=today or None)
        out["요청문구"] = req["요청문구"]
        out["달력일정"] = req["달력일정"]
    return out


@app.tool()
@friendly
def gym_refund(fee: int, contract: str = "period", total: int = 0, used: int = 0,
               fault: str = "consumer", start_date: str = "", end_date: str = "",
               cancel_date: str = "", hold_days: int = 0, offered_refund: int = -1,
               deductions: list[dict] | None = None, shop_name: str = "", today: str = "") -> dict:
    """헬스장·수영장·골프연습장·PT 등 체육시설 이용료 환불액을 법정 기준(체육시설법 시행령 별표 3의2)으로 계산합니다.

    fee: 실제 결제한 총 금액(원). 가입비·입회금 포함, 보증금 제외
    contract: 'period'(기간제) 또는 'count'(횟수제)
    total/used: 계약 일수(횟수)와 경과 일수(이용 횟수). 기간제는 start_date·end_date·cancel_date를 주면 자동 계산
    fault: 'consumer'(이용자 사정) 또는 'business'(사업자 사정)
    hold_days: 이용을 정지한 일수(경과일수에서 뺌)
    offered_refund: 업체가 제시한 환불액(원). 넣으면 기준과의 차액을 검증. 없으면 -1
    deductions: 업체가 뺀 항목 목록. 예) [{"name": "카드 수수료", "amount": 5250}]
    today: 'YYYY-MM-DD'. 넣으면 업체 회신 기한을 달력일정으로 만듦
    """
    r = _gym(fee, contract, total or None, used, fault, None, start_date or None,
             end_date or None, cancel_date or None, hold_days)
    out = _wrap(r, shop_name, today)
    if offered_refund >= 0:
        out["검증"] = check_offer(r, offered_refund, deductions or [])
        out["요약"] = short_summary(out["검증"] | {"시점": r["시점"]})["요약"]
    out["다음단계"] = next_steps("gym")["순서"]
    return out


@app.tool()
@friendly
def academy_refund(monthly_fee: int, months: int = 1, current_month: int = 1,
                   sessions_total: int = 0, sessions_elapsed: int = 0, started: bool = True,
                   cancel_date: str = "", shop_name: str = "", today: str = "") -> dict:
    """학원·교습소 교습비 환불액을 법정 기준(학원법 시행령 별표 4)으로 계산합니다. 본인 의사로 그만두는 경우입니다.

    monthly_fee: 한 달 교습비(원)   months: 한 번에 결제한 개월 수   current_month: 지금 몇 번째 달인지
    sessions_total/sessions_elapsed: 이번 달 총 수업 횟수(시간)와 그만두는 날까지 지나간 횟수(시간)
    started: 교습이 시작됐는지. 시작 전이면 False(전액 반환)
    cancel_date: 그만두겠다고 알린 날 'YYYY-MM-DD'. 넣으면 5일 반환 기한을 계산
    """
    r = _academy(monthly_fee, months, current_month, sessions_total or None, sessions_elapsed,
                 started, cancel_date or None)
    out = _wrap(r, shop_name, today)
    out["다음단계"] = next_steps("academy")["순서"]
    return out


@app.tool()
@friendly
def wedding_cancel(total_cost: int, deposit: int, wedding_date: str, cancel_date: str = "",
                   contract_date: str = "", replacement_booked: bool = False,
                   fault: str = "consumer", shop_name: str = "", today: str = "") -> dict:
    """예식장 계약 취소 계산(공정위 소비자분쟁해결기준). 소비자 사정이면 위약금과 날짜별 위약금 달력을, 예식장 사정이면 돌려받을 계약금과 배상액을 계산합니다.

    total_cost: 계약서의 총비용(연회비용+예식비용, 원)   deposit: 이미 낸 계약금(원)
    wedding_date: 예식일   cancel_date: 취소를 통보하는(통보할) 날. 비우면 달력만 만듦
    contract_date: 계약일. 넣으면 15일 숙려기간(위약금 없는 청약철회)을 반영
    replacement_booked: 같은 날에 다른 계약이 들어왔는지
    fault: 'consumer'(소비자 사정) 또는 'business'(예식장 사정으로 해제)
    today: 넣으면 오늘 이후 일정만 달력일정으로 돌려줌
    """
    if fault not in ("consumer", "business"):
        raise RuleError("fault는 'consumer'(소비자 사정) 또는 'business'(예식장 사정)여야 합니다.")
    if fault == "business":
        if not cancel_date:
            raise RuleError("예식장이 해제를 통보한 날(cancel_date)을 알려 주세요.")
        return _wrap(_wedding(total_cost, deposit, wedding_date, cancel_date, contract_date or None,
                              False, "business"), shop_name, today)
    sched = wedding_schedule(total_cost, deposit, wedding_date, contract_date or None, today or None)
    if not cancel_date:
        return {"위약금달력": sched, "달력일정": sched["달력일정"], "요약": short_summary(sched)["요약"]}
    r = _wedding(total_cost, deposit, wedding_date, cancel_date, contract_date or None, replacement_booked)
    out = _wrap(r, shop_name, today)
    out["위약금달력"] = sched
    out["달력일정"] = sched["달력일정"] + out.get("달력일정", [])
    return out


@app.tool()
@friendly
def lodging_cancel(total_fee: int, checkin_date: str, cancel_date: str = "", paid: int = -1,
                   fault: str = "consumer", booked_at: str = "", cancelled_at: str = "",
                   eve_of_holiday: bool = False, disaster: bool = False,
                   shop_name: str = "", today: str = "") -> dict:
    """숙박 예약 취소 환급액(공정위 소비자분쟁해결기준)과 날짜별 취소 수수료 달력을 만듭니다. 성수기·주말은 날짜로 자동 판단합니다.

    total_fee: 총 숙박 요금(원)   paid: 이미 낸 금액(원). 전액 결제면 -1
    checkin_date: 사용예정일   cancel_date: 취소하는(할) 날. 비우면 달력만 만듦
    fault: 'consumer' 또는 'business'(숙소가 취소)
    booked_at/cancelled_at: 예약·취소 일시 'YYYY-MM-DD HH:MM'. 넣으면 성수기 '계약 후 24시간 이내' 규정을 반영(비수기에는 규정 없음)
    eve_of_holiday: 2026~2027년 공휴일 전날은 자동 판정하므로 비워 두세요. 그 밖의 해에 공휴일 전날이면 True
    disaster: 숙박 당일에 기상특보 등으로 이동·이용이 불가능해 취소하는 경우 True(미리 취소하면 일반 기준과 안내가 나옴)
    """
    p = None if paid < 0 else paid
    sched = lodging_schedule(total_fee, checkin_date, p, None, None, eve_of_holiday, today or None)
    if not cancel_date:
        return {"취소달력": sched, "달력일정": sched["달력일정"], "요약": short_summary(sched)["요약"]}
    r = _lodging(total_fee, checkin_date, cancel_date, p, fault, booked_at or None,
                 cancelled_at or None, None, None, eve_of_holiday, disaster)
    out = _wrap(r, shop_name, today)
    out["취소달력"] = sched
    out["달력일정"] = sched["달력일정"] + out.get("달력일정", [])
    return out


@app.tool()
@friendly
def travel_cancel(tour_price: int, depart_date: str, cancel_date: str = "", paid: int = -1,
                  special_terms: bool = False, unavoidable: bool = False,
                  shop_name: str = "", today: str = "") -> dict:
    """해외 패키지여행을 여행자 사정으로 취소할 때의 위약금(공정위 소비자분쟁해결기준·국외여행 표준약관)과 날짜별 위약금 달력을 만듭니다.

    tour_price: 여행요금(원)   paid: 이미 낸 금액(원). 전액 냈으면 -1
    depart_date: 출발일   cancel_date: 취소를 통보하는(통보할) 날. 비우면 달력만 만듦
    special_terms: 전세기·크루즈처럼 특별약관이 붙은 상품이면 True
    unavoidable: 천재지변, 전란, 외교부 여행경보 3단계(철수권고)·4단계(여행금지), 운송·숙박기관 파업·휴업으로 여행 목적을 달성할 수 없으면 True
    """
    p = tour_price if paid < 0 else paid
    sched = travel_schedule(tour_price, p, depart_date, today or None)
    if not cancel_date:
        return {"위약금달력": sched, "달력일정": sched["달력일정"], "요약": short_summary(sched)["요약"]}
    r = _travel(tour_price, p, depart_date, cancel_date, special_terms, unavoidable)
    out = _wrap(r, shop_name, today)
    out["위약금달력"] = sched
    out["달력일정"] = sched["달력일정"] + out.get("달력일정", [])
    return out


@app.tool()
@friendly
def prepay_safety(amount: int, method: str = "card_lump", installment_months: int = 0,
                  sector: str = "gym", contract_months: int = 0, biz_no: str = "",
                  closed: bool = False, installments_paid: int = 0, notified_date: str = "") -> dict:
    """선결제 안전 점검과 폐업 대응. 계약 전에는 폐업에 대비되는 결제인지와 가게에 물어볼 것을, 가게가 문을 닫은 뒤에는 남은 할부금 지급을 거절할 수 있는지와 할 일을 알려 줍니다.

    amount: 결제(할) 금액(원)
    method: card_installment(카드 할부) / card_lump(카드 일시불) / cash(현금) / transfer(계좌이체)
    installment_months: 할부 개월 수   sector: gym / yoga / pilates / academy / etc
    contract_months: 계약 기간(개월)
    biz_no: 사업자등록번호 10자리. 넣으면 국세청에서 영업 상태를 실시간으로 조회
    closed: 가게가 이미 문을 닫았으면 True   installments_paid: 이미 낸 할부 회차
    notified_date: 카드사에 항변을 접수한 날. 넣으면 7영업일 회신 기한을 계산
    """
    if closed:
        out = closure_help(amount, method, installment_months, installments_paid,
                           notified_date or None, sector)
    else:
        out = prepay_check(amount, method, installment_months, sector, contract_months)
    if biz_no:
        out = dict(out)
        out["사업자상태"] = business_status(biz_no)
    return out


@app.tool()
@friendly
def dining_refund(total_amount: int, deposit: int, shop_type: str = "general",
                  hours_before: float = -1, no_show: bool = False, bulk_or_group: bool = False,
                  notified: bool = True) -> dict:
    """음식점 예약을 취소하거나 못 갔을 때 예약보증금을 얼마 돌려받는지 계산합니다(공정위 소비자분쟁해결기준).

    total_amount: 예약한 총 이용금액(원)   deposit: 낸 예약보증금(원)
    shop_type: 'general'(일반음식점) 또는 'reservation_based'(오마카세·파인다이닝 같은 예약기반음식점)
    hours_before: 이용 시각까지 몇 시간 남기고 취소했는지. 노쇼면 -1로 두고 no_show=True
    bulk_or_group: 단체(대량주문) 예약이나 단독 룸 예약 여부   notified: 가게가 식당 유형과 위약금 기준을 미리 알렸는지
    """
    r = _dining(total_amount, deposit, shop_type, None if hours_before < 0 else hours_before,
                no_show, bulk_or_group, notified)
    return {"계산": r, "요약": short_summary(r)["요약"]}


@app.tool()
@friendly
def owner_noshow_notice(shop_name: str, total_amount: int, shop_type: str = "general",
                        deposit: int = -1, bulk_or_group: bool = False, late_minutes: int = -1) -> dict:
    """가게 사장님용. 예약보증금이 기준 한도 안인지 점검하고, 예약 전에 손님에게 보낼 노쇼·취소 고지 문구를 만듭니다.

    total_amount: 예상 총 이용금액(원)   deposit: 받으려는 예약보증금(원). 한도만큼 받으려면 -1
    late_minutes: 몇 분 늦으면 예약부도로 볼지. 정하지 않았으면 -1
    """
    return _owner(shop_name, total_amount, shop_type, None if deposit < 0 else deposit,
                  bulk_or_group, None if late_minutes < 0 else late_minutes)


@app.tool()
@friendly
def check_clauses(text: str) -> dict:
    """계약서·안내문 문구에서 분쟁이 잦은 조건(환불 불가, 10% 넘는 위약금, 정상가 공제, 카드 수수료 공제 등)을 찾아 표시합니다.
    소비자는 계약 전 점검에, 사장님은 자기 가게 환불 규정 점검에 씁니다. 정해진 표현만 찾습니다."""
    return _clauses(text)


@app.tool()
@friendly
def rules_info() -> dict:
    """이 도구가 쓰는 기준의 이름·기준일·효력, 다루는 범위와 다루지 않는 범위, 예고된 개정안을 돌려줍니다."""
    return {
        "기준묶음": RULESET_ID,
        "엔진버전": ENGINE_VERSION,
        "기준": SOURCES,
        "다루는범위": ["체육시설업(헬스장·PT 등)", "학원·교습소", "예식업(소비자 사정·예식장 사정)", "숙박업", "국외여행(패키지)",
                  "외식서비스업 예약", "선결제 안전 점검·폐업 대응(할부항변권, 사업자 상태 조회)"],
        "다루지않는범위": ["요가·필라테스·피부관리 등 체육시설업이 아닌 계속거래", "인터넷 강의·독서실",
                      "외식업의 사업자 사정 취소", "국내여행·항공권·공연 티켓·통신 위약금"],
        "예고된개정안": {
            "행정예고": "2026-11-13 ~ 2026-12-03",
            "내용": ["요가·필라테스 품목 신설(위약금은 이용료의 1/10)",
                    "숙박: 사업자가 예약을 취소할 때의 배상 기준 강화",
                    "열차 지연 배상 세분화", "가전 구독 기준 신설"],
            "반영상태": "확정·시행 전이라 계산에 반영하지 않았습니다. 시행되면 기준표만 바꿉니다.",
        },
        "실시간값": "사업자 상태 조회만 실시간입니다(국세청, 조회 시각 표시). 나머지는 입력이 같으면 결과가 같습니다.",
        "끝수처리": "원 미만 버림(법령·고시에 규정이 없어 도구 규칙으로 정함)",
    }


@app.tool()
@friendly
def rule_list() -> dict:
    """등록된 계산 규칙의 목록을 돌려줍니다. 규칙마다 근거, 시행일, 검증 상태(원문 대조 완료 / 2차 자료 교차 확인 / 미확인)가 붙습니다."""
    return {"규칙": _core.list_rules()}


@app.tool()
@friendly
def rule_calculate(rule_id: str, inputs: dict, as_of: str = "") -> dict:
    """규칙 식별자로 계산합니다. as_of(YYYY-MM-DD)는 어느 시점의 법령·고시로 계산할지입니다. 비우면 오늘입니다.
    그 시점에 적용할 판이 없으면 계산하지 않고 오류를 돌려줍니다. 입력 이름은 rule_list와 각 업종 도구 설명을 따릅니다."""
    try:
        return _core.calculate(rule_id, inputs, as_of or None)
    except TypeError as e:
        raise RuleError(f"입력 이름이 규칙과 맞지 않습니다: {e}") from e


if __name__ == "__main__":
    app.run("streamable-http", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
