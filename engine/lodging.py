"""숙박업 예약 취소 — 환급액과 날짜별 달력.

근거: 소비자분쟁해결기준(공정거래위원회고시 제2025-14호, 2025. 12. 18. 시행) 별표Ⅱ 숙박업
 성수기: 여름 7/15~8/24, 겨울 12/20~2/20.  주말: 금·토요일 숙박, 공휴일 전날 숙박.
 [성수기] 계약 후 24시간 이내 또는 사용예정일 10일 전까지 : 계약금 환급
          7일 전까지  : 총 요금의 10%(주말 20%) 공제 후 환급
          5일 전까지  : 30%(주말 40%)
          3일 전까지  : 50%(주말 60%)
          1일 전까지 또는 당일 : 80%(주말 90%)
 [비수기] 2일 전까지 : 계약금 환급
          1일 전까지 : 10%(주말 20%) 공제 후 환급
          당일 또는 연락 없이 불참 : 20%(주말 30%)
 사업자 사정: 같은 비율을 계약금 환급에 더해 배상(성수기 1일 전·당일은 '손해배상', 금액 미정)
 천재지변: 기상특보 등으로 이동·이용이 불가능해 당일 취소하면 계약금 환급
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from fractions import Fraction

from .common import (SOURCES, RuleError, add_days, finish, fmt, nonneg_int,
                     parse_date, parse_datetime, positive_int, won)

# (남은 일수 하한, 주중 %, 주말 %)
PEAK = [(10, 0, 0), (7, 10, 20), (5, 30, 40), (3, 50, 60), (0, 80, 90)]
OFF = [(2, 0, 0), (1, 10, 20), (0, 20, 30)]


def is_peak(d: date) -> bool:
    md = (d.month, d.day)
    return (7, 15) <= md <= (8, 24) or md >= (12, 20) or md <= (2, 20)


def is_weekend_night(d: date, eve_of_holiday: bool = False) -> bool:
    return d.weekday() in (4, 5) or eve_of_holiday  # 금(4)·토(5) 숙박


def _rate(days_left: int, peak: bool, weekend: bool) -> int:
    for lo, wk, we in (PEAK if peak else OFF):
        if days_left >= lo:
            return we if weekend else wk
    raise RuleError("사용예정일이 이미 지났습니다.")


def lodging_cancel(total_fee, checkin_date, cancel_date, paid=None, fault: str = "consumer",
                   booked_at=None, cancelled_at=None, peak=None, weekend=None,
                   eve_of_holiday: bool = False, disaster: bool = False) -> dict:
    total_fee = positive_int("총 요금", total_fee)
    paid = total_fee if paid is None else nonneg_int("이미 낸 금액", paid)
    if fault not in ("consumer", "business"):
        raise RuleError("fault는 'consumer' 또는 'business'여야 합니다.")
    ci, c = parse_date(checkin_date), parse_date(cancel_date)
    days_left = (ci - c).days
    if days_left < 0:
        raise RuleError("취소일이 사용예정일보다 늦습니다.")
    peak = is_peak(ci) if peak is None else bool(peak)
    weekend = is_weekend_night(ci, eve_of_holiday) if weekend is None else bool(weekend)
    notes: list[str] = []
    season = ("성수기" if peak else "비수기") + (" 주말" if weekend else " 주중")

    within_24h = False
    if booked_at and cancelled_at:
        b, x = parse_datetime(booked_at), parse_datetime(cancelled_at)
        limit = min(b + timedelta(hours=24), datetime(ci.year, ci.month, ci.day))
        within_24h = b <= x <= limit

    if disaster and fault == "consumer":
        rate, stage = 0, "천재지변으로 이동·이용 불가"
        notes.append("기상청이나 정부·지자체의 특보·경보가 있고 실제로 이동이나 숙박 이용이 불가능한 경우에 해당합니다. "
                     "출발지에서 숙소까지 가는 경로의 재난도 포함됩니다.")
    elif within_24h and fault == "consumer":
        rate, stage = 0, "계약 후 24시간 이내 취소"
        notes.append("예약 후 24시간 안에 취소하면 계약금을 돌려받습니다(사용예정일 0시 전까지).")
    else:
        rate = _rate(days_left, peak, weekend)
        stage = f"사용예정일 {days_left}일 전 취소" if days_left else "사용예정일 당일 취소"

    amount = won(Fraction(total_fee * rate, 100))
    if fault == "consumer":
        refund = max(paid - amount, 0)
        formula = f"{fmt(paid)} - {fmt(total_fee)} × {rate}%"
        extra = None
        if paid < amount:
            notes.append("낸 금액이 공제액보다 적어 돌려받을 금액이 없습니다.")
    else:
        refund = paid + amount
        formula = f"{fmt(paid)} + {fmt(total_fee)} × {rate}%"
        extra = None
        if peak and days_left <= 2:
            refund = paid
            formula = f"{fmt(paid)} + 손해배상"
            extra = "성수기 1일 전·당일에 사업자가 취소하면 계약금 환급에 더해 손해배상을 받습니다. 배상액은 기준에 정해져 있지 않습니다."
            notes.append(extra)

    notes.append("주말은 금·토요일 숙박과 공휴일 전날 숙박입니다. 공휴일 전날이면 eve_of_holiday를 켜세요.")
    notes.append("사용예정일 당일까지 연락이 없으면 당일 취소로 봅니다.")

    return finish({
        "업종": "숙박업",
        "구분": "소비자 사정" if fault == "consumer" else "사업자 사정",
        "시점": stage,
        "적용구분": season,
        "입력": {"총요금": total_fee, "낸금액": paid, "사용예정일": ci.isoformat(), "취소일": c.isoformat()},
        "공제비율" if fault == "consumer" else "배상비율": rate,
        "공제액" if fault == "consumer" else "배상액": amount,
        "기준환급액": refund,
        "계산식": formula,
        "근거": [SOURCES["kftc_lodging"]],
        "주의": notes,
    })


def lodging_schedule(total_fee, checkin_date, paid=None, peak=None, weekend=None,
                     eve_of_holiday: bool = False, today=None) -> dict:
    total_fee = positive_int("총 요금", total_fee)
    paid = total_fee if paid is None else nonneg_int("이미 낸 금액", paid)
    ci = parse_date(checkin_date)
    peak = is_peak(ci) if peak is None else bool(peak)
    weekend = is_weekend_night(ci, eve_of_holiday) if weekend is None else bool(weekend)
    t = parse_date(today) if today else None
    table = PEAK if peak else OFF
    rows, events = [], []
    for i, (lo, wk, we) in enumerate(table):
        rate = we if weekend else wk
        amount = won(Fraction(total_fee * rate, 100))
        end = add_days(ci, -lo)
        if i == 0:
            label, desc = f"~ {end.isoformat()}", f"{lo}일 전까지"
        else:
            start = add_days(ci, -(table[i - 1][0] - 1))
            label = end.isoformat() if start == end else f"{start.isoformat()} ~ {end.isoformat()}"
            desc = "당일" if (lo == 0 and start == end) else (f"{table[i - 1][0] - 1}일 전 ~ 당일" if lo == 0 else f"{table[i - 1][0] - 1}~{lo}일 전")
        rows.append({"구간": label, "내용": desc, "공제비율": rate, "공제액": amount,
                     "환급액": max(paid - amount, 0)})
        if lo > 0:
            nxt = table[i + 1]
            nxt_rate = nxt[2] if weekend else nxt[1]
            events.append({"날짜": end.isoformat(),
                           "제목": ("숙소 무료 취소 마지막 날" if rate == 0 else f"숙소 취소 수수료 {rate}% 마지막 날")
                                   + f" (다음 날부터 {nxt_rate}%)",
                           "메모": f"이날까지 취소하면 {fmt(max(paid - amount, 0))} 환급"})
    if t:
        events = [e for e in events if parse_date(e["날짜"]) >= t]
    return finish({
        "업종": "숙박업",
        "적용구분": ("성수기" if peak else "비수기") + (" 주말" if weekend else " 주중"),
        "입력": {"총요금": total_fee, "낸금액": paid, "사용예정일": ci.isoformat(),
                "오늘": t.isoformat() if t else None},
        "취소표": rows,
        "달력일정": events,
        "근거": [SOURCES["kftc_lodging"]],
        "주의": ["예약 후 24시간 안에는 전액 환급입니다(사용예정일 0시 전까지).",
                "숙박 플랫폼의 '환불 불가' 상품은 약관이 다를 수 있어 분쟁이 잦습니다. 이 표는 공정위 권고 기준입니다."],
    })
