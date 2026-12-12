"""체육시설업(헬스장·수영장·골프연습장·PT 등) 이용료 반환.

근거: 체육시설의 설치·이용에 관한 법률 시행령 [별표 3의2] (2024. 8. 27. 개정)
 1. 일반이용자 사정으로 해지
    가. 이용개시일 전   : 반환금액 = 이용료 - 위약금
    나. 이용개시일 이후 : 기간제 = [이용료 - (이용료 × 경과일수/계약일수)] - 위약금
                         횟수제 = [이용료 - (이용료 × 이용횟수/계약횟수)] - 위약금
 2. 체육시설업자 사정으로 해지
    가. 이용개시일 전   : 반환금액 = 이용료 + 위약금
    나. 이용개시일 이후 : [이용료 - 이용분] + 위약금
 위약금 = 이용료의 1/10
 이용료 = 계약 시 납부한 총 금액(계약금·입회금·가입비·부대시설 이용료 포함, 보증금 제외)
"""
from __future__ import annotations

from fractions import Fraction

from .common import (SOURCES, RuleError, finish, fmt, nonneg_int, parse_date,
                     positive_int, won)


def gym_refund(
    fee,
    contract: str = "period",
    total=None,
    used=0,
    fault: str = "consumer",
    started=None,
    start_date=None,
    end_date=None,
    cancel_date=None,
    hold_days=0,
) -> dict:
    fee = positive_int("이용료(실제 결제한 총 금액)", fee)
    if contract not in ("period", "count"):
        raise RuleError("contract는 'period'(기간제) 또는 'count'(횟수제)여야 합니다.")
    if fault not in ("consumer", "business"):
        raise RuleError("fault는 'consumer'(이용자 사정) 또는 'business'(사업자 사정)여야 합니다.")
    hold_days = nonneg_int("정지(홀딩) 일수", hold_days)
    notes: list[str] = []

    if contract == "period" and start_date and end_date and cancel_date:
        s, e, c = parse_date(start_date), parse_date(end_date), parse_date(cancel_date)
        if e < s:
            raise RuleError("종료일이 시작일보다 빠릅니다.")
        total = (e - s).days + 1
        if c < s:
            used, started = 0, False
        else:
            if c > e:
                raise RuleError("해지일이 계약 종료일보다 늦습니다. 이미 끝난 계약입니다.")
            used = (c - s).days + 1 - hold_days  # 해지일 당일을 이용일수에 포함
            used = max(0, used)
            started = True
            notes.append("경과일수는 시작일부터 해지일까지(해지일 포함)로 세었습니다.")
            if hold_days:
                notes.append(f"정지 기간 {hold_days}일은 경과일수에서 뺐습니다.")

    total = positive_int("계약 일수/횟수", total)
    used = nonneg_int("경과 일수/이용 횟수", used)
    if used > total:
        raise RuleError("경과 일수(이용 횟수)가 계약 일수(횟수)보다 많습니다.")
    if started is None:
        started = used > 0

    penalty = won(Fraction(fee, 10))
    used_amt = won(Fraction(fee * used, total)) if started else 0
    unit = "일" if contract == "period" else "회"

    items = []
    if started:
        items.append({
            "항목": "이용분",
            "금액": used_amt,
            "계산식": f"{fmt(fee)} × {used}{unit} ÷ {total}{unit}",
        })
    if fault == "consumer":
        refund = fee - used_amt - penalty
        items.append({"항목": "위약금(이용료의 1/10)", "금액": penalty, "계산식": f"{fmt(fee)} ÷ 10"})
        formula = "이용료 - 이용분 - 위약금" if started else "이용료 - 위약금"
        if refund < 0:
            refund = 0
            notes.append("공제액이 이용료보다 커서 돌려받을 금액이 없습니다.")
    else:
        refund = fee - used_amt + penalty
        items.append({"항목": "위약금(이용료의 1/10) — 사업자가 더해서 지급", "금액": -penalty,
                      "계산식": f"{fmt(fee)} ÷ 10"})
        formula = "이용료 - 이용분 + 위약금" if started else "이용료 + 위약금"

    notes.append("이용료는 실제로 결제한 금액입니다. 정상가(할인 전 가격)로 다시 계산하는 방식은 이 기준에 없습니다.")
    notes.append("가입비·입회금·부대시설 이용료는 이용료에 포함해 계산합니다(보증금은 제외).")

    return finish({
        "업종": "체육시설업(헬스장·PT 등)",
        "구분": "이용자 사정" if fault == "consumer" else "사업자 사정",
        "시점": "이용개시일 이후" if started else "이용개시일 전",
        "입력": {"이용료": fee, "계약형태": "기간제" if contract == "period" else "횟수제",
                "계약": f"{total}{unit}", "경과": f"{used}{unit}"},
        "기준환급액": refund,
        "계산식": formula,
        "공제내역": items,
        "근거": [SOURCES["gym_decree"]],
        "주의": notes,
    })


# ---- 공통 틀 등록(계산 내용은 위 함수 그대로) ----
from .core import register  # noqa: E402

register(
    "kr.consumer.gym.refund", "체육시설업 이용료 반환(중도 해지)", "소비자·환불",
    gym_refund, [SOURCES["gym_decree"]],
    effective_from=None,  # 2024-08-27은 개정일. 시행일은 원문에서 다시 확인해야 한다.
    verified="원문 대조 완료",
    notes=("2024-08-27 개정 별표 기준. 그 이전 계약에 적용되는 옛 기준은 넣지 않았다.",),
)
