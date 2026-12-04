"""예식업 계약 해제 — 소비자 사정 위약금, 사업자 사정 배상액, 날짜별 달력.

근거: 소비자분쟁해결기준(공정거래위원회고시 제2025-14호, 2025. 12. 18. 시행) 별표Ⅱ 예식업
 계약체결일부터 15일 이내 청약철회 : 계약금 환급, 위약금 청구 금지
 예식예정일 150일 전까지            : 계약금 환급(조건을 갖춘 계약추진비만 공제 가능)
 149~60일 전                        : 계약금 환급 + 총비용의 10% 배상
 59~30일 전                         : 계약금 환급 + 총비용의 20% 배상
 29~10일 전                         : 계약금 환급 + 총비용의 40% 배상
 9~1일 전                           : 계약금 환급 + 총비용의 50% 배상
 예식 당일                          : 계약금 환급 + 총비용의 70% 배상
 비고: 예식일에 대체 계약이 생기면 계약금 환급, 위약금 청구 금지

 [사업자 사정] 150일 전까지 계약금 환급 / 149~60일 전 +10% / 59~30일 전 +20% / 29일 전~당일 +70% 배상
원문: 공정위 보도참고자료(2025-12-18) 별첨 2 신·구 대비표 2. 예식업 — 2026-11-28 대조.
"""
from __future__ import annotations

from datetime import date
from fractions import Fraction

from .common import (SOURCES, RuleError, add_days, finish, fmt, nonneg_int,
                     parse_date, positive_int, won)

# (남은 일수 하한, 상한, 위약금 비율 %)
BANDS = [
    (150, None, 0),
    (60, 149, 10),
    (30, 59, 20),
    (10, 29, 40),
    (1, 9, 50),
    (0, 0, 70),
]
WITHDRAW_DAYS = 15
# 사업자 귀책: (남은 일수 하한, 상한, 배상 비율 %)
BANDS_BUSINESS = [(150, None, 0), (60, 149, 10), (30, 59, 20), (0, 29, 70)]


def _rate(days_left: int) -> int:
    for lo, hi, rate in BANDS:
        if days_left >= lo and (hi is None or days_left <= hi):
            return rate
    raise RuleError("예식일이 이미 지났습니다.")


def wedding_cancel(total_cost, deposit, wedding_date, cancel_date,
                   contract_date=None, replacement_booked: bool = False,
                   fault: str = "consumer") -> dict:
    if fault not in ("consumer", "business"):
        raise RuleError("fault는 'consumer'(소비자 사정) 또는 'business'(예식장 사정)여야 합니다.")
    total_cost = positive_int("총비용", total_cost)
    deposit = nonneg_int("계약금", deposit)
    w, c = parse_date(wedding_date), parse_date(cancel_date)
    days_left = (w - c).days
    if days_left < 0:
        raise RuleError("해제 통보일이 예식일보다 늦습니다.")
    notes: list[str] = []
    k = parse_date(contract_date) if contract_date else None
    if k and c < k:
        raise RuleError("해제 통보일이 계약일보다 빠릅니다.")

    if fault == "business":
        rate = next(r for lo, hi, r in BANDS_BUSINESS if days_left >= lo and (hi is None or days_left <= hi))
        comp = won(Fraction(total_cost * rate, 100))
        return finish({
            "업종": "예식업",
            "구분": "사업자 사정",
            "시점": f"예식 {days_left}일 전 통보" if days_left else "예식 당일 통보",
            "입력": {"총비용": total_cost, "계약금": deposit, "예식일": w.isoformat(),
                    "통보일": c.isoformat(), "계약일": k.isoformat() if k else None},
            "배상비율": rate,
            "배상액": comp,
            "기준환급액": deposit + comp,
            "계산식": f"계약금 {fmt(deposit)} + {fmt(total_cost)} × {rate}%",
            "계산내역": [{"항목": "계약금 환급", "금액": deposit},
                        {"항목": f"배상(총비용의 {rate}%)", "금액": comp}],
            "근거": [SOURCES["kftc_wedding"]],
            "주의": ["예식장 사정으로 계약이 해제된 경우의 기준입니다. 계약금을 돌려받고 배상액을 따로 받습니다.",
                    "총비용은 계약 때 정한 실제 거래 가격 기준이며 연회비용과 예식비용을 합한 금액입니다.",
                    "날짜는 예식장이 해제를 통보한 날 기준입니다. 통보받은 문자나 메일을 보관하세요."],
        })

    if k and (c - k).days <= WITHDRAW_DAYS:
        rate, stage = 0, f"계약체결일부터 {WITHDRAW_DAYS}일 이내 청약철회"
        notes.append("숙려기간 안이라 예식까지 남은 날과 관계없이 계약금을 돌려받고 위약금이 없습니다.")
    elif replacement_booked:
        rate, stage = 0, "예식일에 대체 계약 발생"
        notes.append("같은 예식일에 다른 계약이 들어온 경우 계약금을 돌려받고 위약금을 청구할 수 없습니다.")
    else:
        rate = _rate(days_left)
        stage = f"예식 {days_left}일 전 통보" if days_left else "예식 당일 통보"
        if rate == 0:
            notes.append("150일 전까지는 계약금을 돌려받습니다. 계약 15일이 지난 뒤라면, 실제 제공된 항목을 "
                         "미리 서면으로 알리고 소비자가 동의한 계약추진비만 뺄 수 있습니다.")

    penalty = won(Fraction(total_cost * rate, 100))
    net = deposit - penalty  # +면 돌려받을 돈, -면 더 낼 돈
    notes.append("총비용은 계약 때 정한 실제 거래 가격 기준이며 연회비용과 예식비용을 합한 금액입니다.")
    notes.append("사업자는 계약금을 돌려주고 위약금을 청구합니다. 아래 정산액은 둘을 상계한 금액입니다.")

    return finish({
        "업종": "예식업",
        "구분": "소비자 사정",
        "시점": stage,
        "입력": {"총비용": total_cost, "계약금": deposit, "예식일": w.isoformat(),
                "통보일": c.isoformat(), "계약일": k.isoformat() if k else None},
        "위약금비율": rate,
        "위약금": penalty,
        "계산식": f"{fmt(total_cost)} × {rate}%",
        "정산": {"돌려받을금액": max(net, 0), "추가로낼금액": max(-net, 0)},
        "근거": [SOURCES["kftc_wedding"]],
        "주의": notes,
    })


def wedding_schedule(total_cost, deposit, wedding_date, contract_date=None, today=None) -> dict:
    """오늘 이후 날짜 구간별 위약금 표와 달력에 넣을 날짜."""
    total_cost = positive_int("총비용", total_cost)
    deposit = nonneg_int("계약금", deposit)
    w = parse_date(wedding_date)
    t = parse_date(today) if today else None
    k = parse_date(contract_date) if contract_date else None

    rows, events = [], []
    if k:
        wd_end = add_days(k, WITHDRAW_DAYS)
        if wd_end > w:
            wd_end = w
        rows.append({"구간": f"{k.isoformat()} ~ {wd_end.isoformat()}", "내용": "청약철회(숙려기간)",
                     "위약금비율": 0, "위약금": 0})
        events.append({"날짜": wd_end.isoformat(), "제목": "예식장 위약금 없이 취소할 수 있는 마지막 날(숙려기간)",
                       "메모": "계약금 전액 환급, 위약금 없음"})
    for lo, hi, rate in BANDS:
        start = add_days(w, -hi) if hi is not None else None
        end = add_days(w, -lo)
        amount = won(Fraction(total_cost * rate, 100))
        label = f"~ {end.isoformat()}" if start is None else (
            end.isoformat() if start == end else f"{start.isoformat()} ~ {end.isoformat()}")
        rows.append({"구간": label, "내용": "예식 당일" if lo == 0 else (f"예식 {lo}일 전까지" if hi is None else f"예식 {hi}~{lo}일 전"),
                     "위약금비율": rate, "위약금": amount})
        if lo > 0:
            nxt = BANDS[BANDS.index((lo, hi, rate)) + 1][2]
            events.append({"날짜": end.isoformat(),
                           "제목": f"예식장 위약금 {rate}% 마지막 날 (다음 날부터 {nxt}%)",
                           "메모": f"이날까지 취소 통보 시 위약금 {fmt(amount)}"})
    if t:
        events = [e for e in events if parse_date(e["날짜"]) >= t]
    return finish({
        "업종": "예식업",
        "입력": {"총비용": total_cost, "계약금": deposit, "예식일": w.isoformat(),
                "계약일": k.isoformat() if k else None, "오늘": t.isoformat() if t else None},
        "위약금표": rows,
        "달력일정": events,
        "근거": [SOURCES["kftc_wedding"]],
        "주의": ["날짜는 해제를 통보한 날 기준입니다. 통보는 문자·이메일처럼 기록이 남는 방법으로 하세요."],
    })
