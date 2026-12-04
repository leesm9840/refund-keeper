"""외식서비스업 예약 취소·예약부도(노쇼) — 예약보증금 환급과 사장님용 고지 문구.

근거: 소비자분쟁해결기준(공정거래위원회고시 제2025-14호, 2025. 12. 18. 시행) 별표Ⅱ 외식서비스업
 예약보증금·위약금 한도 : 예약기반음식점 총 이용금액의 40% 이하, 일반음식점 20% 이하
 단체(대량주문)·단독 룸 예약 : 가게가 기준을 정해 미리 알린 경우 예약기반음식점 기준을 따를 수 있음
 한도를 넘는 예약보증금  : 한도 금액까지만 예약보증금으로 봄(넘는 부분은 그대로 반환)
 사전 고지가 없으면      : 일반음식점 기준(20% 이하) 적용
 [일반음식점]   이용 1시간 전까지 취소 : 예약보증금 전액 환급
                1시간 전 이후 취소     : 예약보증금의 25% 환급
                예약부도               : 예약보증금 전액이 위약금
 [예약기반음식점] 24시간 전까지 취소     : 전액 환급
                24시간 전 이후 ~ 1시간 전까지 : 50% 환급
                1시간 전 이후          : 25% 환급
                예약부도               : 예약보증금 전액이 위약금
 낸 예약보증금보다 위약금이 적으면 차액을 돌려줌.
 '지각'을 예약부도로 보려면 그 기준을 미리 알려야 함.

원문: 공정위 보도참고자료(2025-12-18) 별첨 2 신·구 대비표 1. 외식업 — 2026-11-28 대조.
다루지 않는 것: 사업자 사정으로 인한 예약 취소, 연회시설(돌잔치·회갑연) 기준.
"""
from __future__ import annotations

from fractions import Fraction

from .common import (SOURCES, RuleError, finish, fmt, nonneg_int,
                     positive_int, won)

TYPES = {"general": "일반음식점", "reservation_based": "예약기반음식점"}


def _effective(shop_type: str, bulk_or_group: bool, notified: bool) -> tuple[str, int, list[str]]:
    if shop_type not in TYPES:
        raise RuleError("shop_type은 'general'(일반음식점) 또는 'reservation_based'(예약기반음식점)여야 합니다.")
    notes = []
    eff = shop_type
    if bulk_or_group and shop_type == "general":
        eff = "reservation_based"
        notes.append("단체(대량주문) 또는 단독 룸 예약이라 예약기반음식점 기준을 적용했습니다. "
                     "가게가 그 기준(인원수 등)을 정해 미리 알린 경우에만 해당합니다.")
    if not notified and eff == "reservation_based":
        eff = "general"
        notes.append("예약보증금·위약금·환급 기준을 미리 알리지 않았으므로 일반음식점 기준을 적용했습니다.")
    return eff, (40 if eff == "reservation_based" else 20), notes


def dining_refund(total_amount, deposit, shop_type: str = "general", hours_before=None,
                  no_show: bool = False, bulk_or_group: bool = False, notified: bool = True) -> dict:
    total_amount = positive_int("총 이용금액", total_amount)
    deposit = nonneg_int("예약보증금", deposit)
    eff, cap_rate, notes = _effective(shop_type, bulk_or_group, notified)
    cap = won(Fraction(total_amount * cap_rate, 100))

    if no_show:
        refund_rate, stage = 0, "예약부도(연락 없이 오지 않음)"
    else:
        if hours_before is None:
            raise RuleError("취소 시점을 알려 주세요. hours_before(이용 시각까지 남은 시간) 또는 no_show.")
        h = Fraction(str(hours_before))
        if h < 0:
            raise RuleError("이용 시각이 이미 지났습니다. 예약부도라면 no_show로 입력하세요.")
        if eff == "general":
            refund_rate = 100 if h >= 1 else 25
        else:
            refund_rate = 100 if h >= 24 else (50 if h >= 1 else 25)
        h_txt = str(h.numerator) if h.denominator == 1 else format(float(h), "g")
        stage = f"이용 {h_txt}시간 전 취소"  # 3과 3.0이 같은 결과·확인코드가 되도록 숫자 표기를 통일

    # 한도를 넘게 받은 예약보증금은 한도 금액까지만 예약보증금으로 본다(넘는 부분은 그대로 반환).
    counted = min(deposit, cap)
    excess = deposit - counted
    refund = won(Fraction(counted * refund_rate, 100)) + excess
    if excess:
        notes.append(f"예약보증금은 총 이용금액의 {cap_rate}%({fmt(cap)})까지만 인정됩니다. "
                     f"그보다 많이 낸 {fmt(excess)}은 그대로 돌려받는 금액에 더했습니다.")
    notes.append("미리 취소 연락을 한 것은 예약부도(노쇼)가 아닙니다.")

    return finish({
        "업종": "외식서비스업",
        "적용유형": TYPES[eff],
        "시점": stage,
        "입력": {"총이용금액": total_amount, "예약보증금": deposit, "가게유형": TYPES[shop_type],
                "대량·단체": bulk_or_group, "사전고지": notified},
        "위약금한도비율": cap_rate,
        "위약금한도": cap,
        "환급비율": refund_rate,
        "기준환급액": refund,
        "가게가가질수있는금액": deposit - refund,
        "근거": [SOURCES["kftc_dining"]],
        "주의": notes,
    })


def owner_notice(shop_name: str, total_amount, shop_type: str = "general", deposit=None,
                 bulk_or_group: bool = False, late_minutes=None) -> dict:
    """사장님용: 예약 전에 손님에게 보낼 고지 문구와 한도 점검."""
    total_amount = positive_int("예상 총 이용금액", total_amount)
    eff, cap_rate, notes = _effective(shop_type, bulk_or_group, True)
    cap = won(Fraction(total_amount * cap_rate, 100))
    deposit = cap if deposit is None else nonneg_int("예약보증금", deposit)
    over = deposit > cap
    name = (shop_name or "저희 매장").strip()

    if eff == "general":
        steps = ["이용 1시간 전까지 취소: 예약보증금 전액 환급",
                 "이용 1시간 전 이후 취소: 예약보증금의 25% 환급"]
    else:
        steps = ["이용 24시간 전까지 취소: 예약보증금 전액 환급",
                 "이용 24시간 전 이후 ~ 1시간 전까지 취소: 예약보증금의 50% 환급",
                 "이용 1시간 전 이후 취소: 예약보증금의 25% 환급"]
    steps.append("연락 없이 오지 않으신 경우(예약부도): 예약보증금은 환급되지 않습니다")
    if late_minutes is not None:
        lm = positive_int("지각 기준(분)", late_minutes)
        steps.append(f"예약 시각에서 {lm}분이 지나도록 연락이 없으면 예약부도로 처리됩니다")
    else:
        notes.append("지각을 예약부도로 보려면 '몇 분'인지 기준을 문구에 넣어 미리 알려야 합니다.")

    text = (f"[{name}] 예약 안내\n"
            f"저희 매장은 '{TYPES[eff]}' 기준으로 예약을 받습니다.\n"
            f"예약보증금: {fmt(deposit)} (예상 이용금액 {fmt(total_amount)} 기준)\n"
            + "\n".join(f"- {s}" for s in steps)
            + "\n위 기준은 공정거래위원회 소비자분쟁해결기준을 따릅니다. 예약을 확정하시면 동의하신 것으로 봅니다.")
    if over:
        notes.append(f"예약보증금 {fmt(deposit)}이 기준 한도 {fmt(cap)}(총 이용금액의 {cap_rate}%)를 넘습니다. 한도 안으로 낮추세요.")
    notes.append("이 문구를 예약 확정 전에 문자·카카오톡·이메일처럼 기록이 남는 방법으로 보내야 기준이 적용됩니다.")

    return finish({
        "업종": "외식서비스업(사장님용)",
        "적용유형": TYPES[eff],
        "한도비율": cap_rate,
        "예약보증금한도": cap,
        "예약보증금": deposit,
        "한도초과": over,
        "고지문구": text,
        "근거": [SOURCES["kftc_dining"]],
        "주의": notes,
    })
