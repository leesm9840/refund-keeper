"""노동 분야 계산 3종(시제품). 조문 문언대로만 계산하고, 해석이 갈리는 부분은 입력으로 받거나 다루지 않는다.

1) 연차 유급휴가 일수 — 근로기준법 제60조 제1항·제2항·제4항
   - 1년간 80% 이상 출근: 15일
   - 계속 근로 1년 미만 또는 1년간 80% 미만 출근: 1개월 개근 시 1일
   - 3년 이상 계속 근로: 최초 1년을 넘는 계속 근로 연수 매 2년에 1일 가산, 합계 25일 한도
2) 해고예고수당 — 근로기준법 제26조
   - 30일 전에 예고하지 않으면 30일분 이상의 통상임금. 계속 근로 3개월 미만 등은 예외
3) 최저임금 미달 여부 — 최저임금법, 해마다 고시되는 시간급
   - 2026년 10,320원, 2027년 10,700원(월 환산액은 주 40시간·월 209시간 기준)

다루지 않는 것: 퇴직금(평균임금 산정), 주휴수당, 연장·야간·휴일 가산, 수습 감액, 회계연도 기준 연차,
단시간 근로자의 비례 연차, 통상임금에 무엇이 들어가는지 판단.
검증 상태: 근로기준법 제26조, 제60조 제1·2·4항, 제18조 제3항, 제11조 제1항은 국가법령정보센터 현행 본문과 대조했다(2026-12-12).
시행령 별표 1(4명 이하 사업장에 적용되는 조문)도 대조했다. 최저임금 고시 원문은 아직 대조하지 못했다.
"""
from __future__ import annotations

from .common import RuleError, finish, fmt, nonneg_int, positive_int

RULESET = "KR-LABOR-2026-12"

ORIGINAL_CHECK = "국가법령정보센터 현행 본문(시행 2026-12-10, 법률 제21784호) 원문 대조(2026-12-12)"

SRC_LEAVE = {"구분": "법령", "이름": "근로기준법 제60조(연차 유급휴가) 제1항·제2항·제4항, 제18조 제3항", "기준일": "현행(시행 2026-12-10)",
             "효력": "법정 최저 기준(회사가 더 주는 것은 별개)",
             "검증": ORIGINAL_CHECK + ". 4명 이하 사업장 제외는 제11조와 시행령 별표 1 <개정 2026.12.7.>에 따르며 별표도 대조함"}
SRC_NOTICE = {"구분": "법령", "이름": "근로기준법 제26조(해고의 예고)", "기준일": "현행(시행 2026-12-10, 조문 최종 개정 2019-01-15)",
              "효력": "법정 의무",
              "검증": ORIGINAL_CHECK + ". 4명 이하 사업장에도 적용된다는 점은 시행령 별표 1 <개정 2026.12.7.>에서 대조함"}


def _src_minwage(year: int, rate: int, announced: str) -> dict:
    return {"구분": "고시", "이름": f"{year}년 적용 최저임금 고시(시간급 {rate:,}원)", "기준일": f"{year}-01-01 ~ {year}-12-31",
            "효력": "법정 최저 기준", "검증": announced}


def annual_leave_days(years_completed, attended_80=True, months_perfect=0, weekly_hours=40, workers_5plus=True) -> dict:
    """years_completed: 계속 근로한 만 연수(1년 미만이면 0). months_perfect: 개근한 달 수(1년 미만이거나 80% 미만일 때)."""
    years = nonneg_int("계속 근로 연수", years_completed)
    months = nonneg_int("개근한 달 수", months_perfect)
    if months > 12:
        raise RuleError("개근한 달 수는 12를 넘을 수 없습니다.")
    try:
        hours = float(weekly_hours)
    except Exception as e:  # noqa: BLE001
        raise RuleError("1주 소정근로시간은 숫자로 입력해 주세요.") from e
    notes, applies, days, basis = [], True, 0, ""
    if not workers_5plus:
        applies, basis = False, "상시 5명 미만 사업장에는 제60조가 적용되지 않습니다."
    elif hours < 15:
        applies, basis = False, "4주 평균 1주 소정근로시간이 15시간 미만이면 제60조가 적용되지 않습니다."
    elif years == 0:
        days, basis = min(months, 11), "1년 미만: 1개월 개근 시 1일(제2항). 1년 동안 최대 11일"
    elif not attended_80:
        days, basis = months, "1년간 80% 미만 출근: 1개월 개근 시 1일(제2항)"
    else:
        extra = (years - 1) // 2 if years >= 3 else 0
        days = min(15 + extra, 25)
        basis = "15일(제1항)" + (f" + 가산 {extra}일(제4항)" if extra else "")
        if 15 + extra > 25:
            notes.append("가산휴가를 포함한 총 일수는 25일이 한도입니다.")
    notes.append("입사일 기준입니다. 회계연도 기준으로 주는 회사의 비례 계산은 다루지 않습니다.")
    notes.append("회사 규정이 법보다 많이 주면 그 규정이 적용됩니다.")
    return finish({"분야": "노동", "항목": "연차 유급휴가 일수", "적용": applies, "연차일수": days, "계산식": basis,
                   "입력": {"계속근로연수": years, "출근율80이상": bool(attended_80), "개근월수": months},
                   "근거": [SRC_LEAVE], "주의": notes}, RULESET)


def dismissal_notice_pay(daily_ordinary_wage, notice_days=0, service_under_3_months=False, exception=False) -> dict:
    """daily_ordinary_wage: 1일 통상임금(원). notice_days: 해고일로부터 며칠 전에 예고했는지."""
    wage = positive_int("1일 통상임금", daily_ordinary_wage)
    notice = nonneg_int("예고 일수", notice_days)
    notes = ["통상임금에 무엇이 들어가는지는 이 도구가 판단하지 않습니다. 1일 통상임금을 직접 넣어야 합니다.",
             "상시 5명 미만 사업장에도 적용됩니다.", "수당을 받았다고 해고가 정당해지는 것은 아닙니다."]
    if service_under_3_months:
        amount, basis = 0, "계속 근로한 기간이 3개월 미만이면 예고 의무가 없습니다(제26조 제1호)."
    elif exception:
        amount, basis = 0, "제26조 단서의 예외(천재·사변 등으로 사업 계속 불가, 근로자의 고의로 인한 중대한 손해)에 해당한다고 입력했습니다."
        notes.append("예외에 해당하는지는 사실관계에 따라 다툼이 있을 수 있습니다.")
    elif notice >= 30:
        amount, basis = 0, "30일 전에 예고했으므로 수당이 생기지 않습니다."
    else:
        amount, basis = wage * 30, f"{fmt(wage)} × 30일"
        if notice:
            notes.append("30일에 하루라도 모자라게 예고하면 모자란 날수가 아니라 30일분 전부입니다(조문 문언, 고용노동부 행정해석).")
    return finish({"분야": "노동", "항목": "해고예고수당", "해고예고수당": amount, "계산식": basis,
                   "입력": {"1일통상임금": wage, "예고일수": notice, "3개월미만": bool(service_under_3_months)},
                   "근거": [SRC_NOTICE], "주의": notes}, RULESET)


def make_minimum_wage_check(year: int, rate: int, announced: str):
    """해마다 판이 바뀌는 규칙. 연도별 시간급으로 계산 함수를 만든다."""
    src = _src_minwage(year, rate, announced)

    def minimum_wage_check(hourly_wage=0, monthly_wage=0, monthly_hours=209) -> dict:
        hourly, monthly = nonneg_int("시간급", hourly_wage), nonneg_int("월급", monthly_wage)
        hours = positive_int("월 기준 시간", monthly_hours)
        if bool(hourly) == bool(monthly):
            raise RuleError("시간급과 월급 중 하나만 입력해 주세요.")
        notes = ["월급에서 최저임금에 넣지 않는 임금(연장·야간·휴일 수당 등)은 빼고 넣어야 합니다.",
                 "수습 감액은 다루지 않습니다."]
        if hourly:
            short = max(0, rate - hourly)
            formula = f"{fmt(hourly)} 와 {fmt(rate)} 비교"
            out = {"미달": hourly < rate, "시간당부족액": short}
        else:
            floor = rate * hours
            short = max(0, floor - monthly)
            formula = f"{fmt(rate)} × {hours}시간 = {fmt(floor)} 와 월급 {fmt(monthly)} 비교"
            out = {"미달": monthly < floor, "월부족액": short, "월기준액": floor}
            if hours == 209:
                notes.append("209시간은 주 40시간 근무(유급 주휴 포함) 기준입니다. 근무 시간이 다르면 월 기준 시간을 바꿔 넣어야 합니다.")
        return finish({"분야": "노동", "항목": "최저임금 미달 여부", "적용연도": year, "최저시간급": rate, **out,
                       "계산식": formula, "근거": [src], "주의": notes}, RULESET)
    return minimum_wage_check
