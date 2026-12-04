"""학원·교습소 교습비 반환(학습자가 본인 의사로 수강을 포기한 경우).

근거: 학원의 설립·운영 및 과외교습에 관한 법률 시행령 [별표 4], 제18조제3항
 가. 교습기간이 1개월 이내
     교습 시작 전                      : 이미 낸 교습비등 전액
     총 교습시간의 1/3 경과 전         : 이미 낸 교습비등의 2/3
     총 교습시간의 1/2 경과 전         : 이미 낸 교습비등의 1/2
     총 교습시간의 1/2 경과 후         : 반환하지 않음
 나. 교습기간이 1개월 초과
     교습 시작 전                      : 전액
     교습 시작 후 : 반환사유가 생긴 달의 반환 대상액(가목 기준) + 나머지 달 전액
 반환 기한: 반환사유 발생일부터 5일 이내(제18조제3항)

다루지 않는 것: 독서실, 원격교습(인터넷 강의), 학원 사정으로 교습이 불가능해진 경우.
"""
from __future__ import annotations

from fractions import Fraction

from .common import (SOURCES, RuleError, add_days, finish, fmt, nonneg_int,
                     parse_date, positive_int, won)


def _month_rate(elapsed: int, total: int) -> tuple[Fraction, str]:
    frac = Fraction(elapsed, total)
    if frac < Fraction(1, 3):
        return Fraction(2, 3), "총 교습시간의 1/3 경과 전 → 2/3 반환"
    if frac < Fraction(1, 2):
        return Fraction(1, 2), "총 교습시간의 1/3 경과 후 1/2 경과 전 → 1/2 반환"
    return Fraction(0), "총 교습시간의 1/2 경과 후 → 반환 없음"


def academy_refund(
    monthly_fee,
    months=1,
    current_month=1,
    sessions_total=None,
    sessions_elapsed=0,
    started=None,
    cancel_date=None,
) -> dict:
    monthly_fee = positive_int("한 달 교습비", monthly_fee)
    months = positive_int("결제한 개월 수", months)
    current_month = positive_int("현재 몇 번째 달인지", current_month)
    if current_month > months:
        raise RuleError("현재 달이 결제한 개월 수보다 큽니다.")
    sessions_elapsed = nonneg_int("이번 달에 지나간 수업 횟수(시간)", sessions_elapsed)
    if started is None:
        started = not (current_month == 1 and sessions_elapsed == 0)

    paid = monthly_fee * months
    notes: list[str] = []
    items: list[dict] = []

    if not started:
        refund = paid
        rule = "교습 시작 전 → 전액 반환"
    else:
        sessions_total = positive_int("이번 달 총 수업 횟수(시간)", sessions_total)
        if sessions_elapsed > sessions_total:
            raise RuleError("지나간 수업 횟수가 이번 달 총 수업 횟수보다 많습니다.")
        rate, rule = _month_rate(sessions_elapsed, sessions_total)
        month_refund = won(Fraction(monthly_fee) * rate)
        remaining = (months - current_month) * monthly_fee
        refund = month_refund + remaining
        if current_month > 1:
            items.append({"항목": f"이미 지난 {current_month - 1}개월분", "금액": (current_month - 1) * monthly_fee,
                          "계산식": "반환 대상 아님"})
        items.append({"항목": f"{current_month}번째 달 반환액", "금액": month_refund,
                      "계산식": f"{fmt(monthly_fee)} × {rate.numerator}/{rate.denominator}" if rate else "0원"})
        if months > 1:
            items.append({"항목": f"남은 {months - current_month}개월분 전액", "금액": remaining,
                          "계산식": f"{fmt(monthly_fee)} × {months - current_month}"})
        notes.append("경과 시간은 출석 여부가 아니라 반환사유 발생일까지 지나간 수업 시간으로 셉니다.")
        notes.append("정확히 1/3·1/2 시점은 이미 경과한 것으로 계산했습니다.")

    deadline = None
    if cancel_date:
        deadline = add_days(parse_date(cancel_date), 5).isoformat()
    notes.append("학원은 반환사유 발생일부터 5일 이내에 돌려줘야 합니다.")
    notes.append("독서실·인터넷 강의·학원 사정으로 인한 중단은 계산 방식이 달라 이 도구에서 다루지 않습니다.")

    return finish({
        "업종": "학원·교습소",
        "구분": "학습자 본인 의사로 수강 포기",
        "시점": rule,
        "입력": {"한달교습비": monthly_fee, "결제개월": months, "현재달": current_month,
                "이번달총수업": sessions_total, "지나간수업": sessions_elapsed},
        "납부총액": paid,
        "기준환급액": refund,
        "공제내역": items,
        "반환기한": deadline,
        "근거": [SOURCES["academy_decree"]],
        "주의": notes,
    })
