"""국외여행(패키지) 계약 해제 — 여행자 사정 취소 위약금과 날짜별 달력.

근거: 소비자분쟁해결기준 별표Ⅱ 여행업(국외여행), 국외여행 표준약관 제15조에 같은 내용
 여행개시 30일 전까지 통보      : 계약금 환급
 여행개시 20일 전까지(29~20)     : 여행요금의 10% 배상
 여행개시 10일 전까지(19~10)     : 여행요금의 15% 배상
 여행개시 8일 전까지(9~8)        : 여행요금의 20% 배상
 여행개시 1일 전까지(7~1)        : 여행요금의 30% 배상
 여행 당일 통보                  : 여행요금의 50% 배상

 천재지변, 전란, 정부의 명령(외교부 여행경보 3단계 철수권고·4단계 여행금지), 운송·숙박기관의 파업·휴업으로
 여행 목적을 달성할 수 없어 취소하면 : 계약금 환급(위약금 없음)

다루지 않는 것: 국내여행, 항공권만 따로 산 경우, 특별약관이 붙은 상품(전세기·크루즈 등).
"""
from __future__ import annotations

from fractions import Fraction

from .common import (RuleError, add_days, finish, fmt, nonneg_int, parse_date,
                     positive_int, won)

SOURCE = {
    "구분": "고시",
    "이름": "소비자분쟁해결기준 별표Ⅱ 여행업(국외여행) · 국외여행 표준약관 제15조",
    "기준일": "현행",
    "효력": "합의·권고 기준(특별약관이 있으면 그 약관이 우선할 수 있음)",
    "검증": "구간 비율은 표준약관·법률 해설 교차 확인, 여행경보 비고는 공정위 신·구 대비표 원문 대조(2026-11-28)",
}

# (남은 일수 하한, 상한, 위약금 %)
BANDS = [(30, None, 0), (20, 29, 10), (10, 19, 15), (8, 9, 20), (1, 7, 30), (0, 0, 50)]


def _rate(days_left: int) -> int:
    for lo, hi, rate in BANDS:
        if days_left >= lo and (hi is None or days_left <= hi):
            return rate
    raise RuleError("여행 출발일이 이미 지났습니다.")


def travel_cancel(tour_price, paid, depart_date, cancel_date, special_terms: bool = False,
                  unavoidable: bool = False) -> dict:
    tour_price = positive_int("여행요금", tour_price)
    paid = nonneg_int("이미 낸 금액", paid)
    d, c = parse_date(depart_date), parse_date(cancel_date)
    days_left = (d - c).days
    if days_left < 0:
        raise RuleError("취소 통보일이 출발일보다 늦습니다.")
    rate = 0 if unavoidable else _rate(days_left)
    penalty = won(Fraction(tour_price * rate, 100))
    net = paid - penalty
    notes = ["날짜는 취소를 통보한 날 기준입니다. 여행사 근무일·근무시간 안에 기록이 남게 통보하세요.",
             "여행사가 자기 사정으로 취소할 때도 같은 비율로 여행자에게 배상합니다."]
    if unavoidable:
        notes.insert(0, "천재지변, 전란, 외교부 여행경보 3단계(철수권고)·4단계(여행금지), 운송·숙박기관의 파업·휴업으로 "
                        "여행 목적을 달성할 수 없는 경우입니다. 위약금 없이 낸 돈을 돌려받는 기준을 적용했습니다.")
    else:
        notes.append("천재지변이나 외교부 여행경보 3단계(철수권고)·4단계(여행금지)처럼 여행 목적을 달성할 수 없는 "
                     "사유라면 위약금 없이 취소할 수 있습니다. 해당하면 그 사유로 다시 계산하세요.")
    if special_terms:
        notes.insert(0, "특별약관이 있는 상품입니다. 계약 때 동의한 취소료 규정이 이 기준보다 우선할 수 있으니 "
                        "일정표의 취소료 규정을 먼저 확인하세요.")
    return finish({
        "업종": "국외여행",
        "구분": "불가항력 사유" if unavoidable else "여행자 사정",
        "시점": "여행 목적을 달성할 수 없는 사유로 취소" if unavoidable else (
            f"출발 {days_left}일 전 통보" if days_left else "출발 당일 통보"),
        "입력": {"여행요금": tour_price, "낸금액": paid, "출발일": d.isoformat(), "통보일": c.isoformat()},
        "위약금비율": rate,
        "위약금": penalty,
        "계산식": f"{fmt(tour_price)} × {rate}%",
        "정산": {"돌려받을금액": max(net, 0), "추가로낼금액": max(-net, 0)},
        "근거": [SOURCE],
        "주의": notes,
    })


def travel_schedule(tour_price, paid, depart_date, today=None) -> dict:
    tour_price = positive_int("여행요금", tour_price)
    paid = nonneg_int("이미 낸 금액", paid)
    d = parse_date(depart_date)
    t = parse_date(today) if today else None
    rows, events = [], []
    for i, (lo, hi, rate) in enumerate(BANDS):
        end = add_days(d, -lo)
        start = add_days(d, -hi) if hi is not None else None
        amount = won(Fraction(tour_price * rate, 100))
        label = f"~ {end.isoformat()}" if start is None else (
            end.isoformat() if start == end else f"{start.isoformat()} ~ {end.isoformat()}")
        rows.append({"구간": label, "위약금비율": rate, "위약금": amount})
        if lo > 0:
            nxt = BANDS[i + 1][2]
            events.append({"날짜": end.isoformat(),
                           "제목": ("여행 무료 취소 마지막 날" if rate == 0 else f"여행 취소 위약금 {rate}% 마지막 날")
                                   + f" (다음 날부터 {nxt}%)",
                           "메모": f"이날까지 통보하면 위약금 {fmt(amount)}"})
    if t:
        events = [e for e in events if parse_date(e["날짜"]) >= t]
    return finish({
        "업종": "국외여행",
        "입력": {"여행요금": tour_price, "낸금액": paid, "출발일": d.isoformat(),
                "오늘": t.isoformat() if t else None},
        "위약금표": rows,
        "달력일정": events,
        "근거": [SOURCE],
        "주의": ["특별약관 상품은 취소료가 다를 수 있습니다."],
    })
