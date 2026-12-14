"""규칙 등록부. 계산 함수는 각 업종 파일에 그대로 두고, 여기서는 근거·시행 기간·검증 상태만 적는다.

검증 상태는 docs/rules_sources.md 기록을 따른다. 기록이 서로 다르면 낮은 쪽으로 적었다.
시행일을 원문에서 확인하지 못한 규칙은 effective_from을 비워 "미확인"으로 둔다.
"""
from .academy import academy_refund
from .common import SOURCES
from .core import register
from .dining import dining_refund
from .gym import gym_refund
from .labor import (SRC_LEAVE, SRC_NOTICE, SRC_SEVERANCE, SRC_WEEKLY_HOLIDAY, _src_minwage,
                    annual_leave_days, dismissal_notice_pay, make_minimum_wage_check, severance_pay,
                    weekly_holiday_pay)
from .lodging import lodging_cancel
from .prepay import SRC_INSTALLMENT, prepay_check
from .transport import SRC_BUS, make_bus_ticket_refund
from .travel import SOURCE as SRC_TRAVEL
from .travel import travel_cancel
from .wedding import wedding_cancel

KFTC_2025_14 = "2025-12-18"  # 소비자분쟁해결기준 고시 제2025-14호 시행일

register("kr.consumer.gym.refund", "체육시설업 이용료 반환(중도 해지)", "소비자·환불",
         gym_refund, [SOURCES["gym_decree"]], effective_from="2024-08-28", verified="원문 대조 완료",
         notes=("별표 3의2 <개정 2024.8.27.>, 시행 2024-08-28(국가법령정보센터 별표연혁). 현행 판(시행 2026-03-26)의 별표 본문과 대조함(2026-12-12).",
                "2024-08-28 전에 적용되던 옛 기준은 넣지 않았다.",))

register("kr.education.academy.refund", "학원 교습비 반환", "소비자·환불",
         academy_refund, [SOURCES["academy_decree"]], verified="원문 대조 완료",
         notes=("별표 4 <개정 2020.3.31.>를 현행 판(시행 2026-10-01)의 별표 본문과 대조함(2026-12-12).",
                "이 내용이 처음 시행된 날은 확인하지 못해 시행일을 비워 둔다.",
                "정확히 1/3, 1/2 시점은 '경과'로 계산한다. 별표 문언만으로는 어느 쪽인지 분명하지 않다.",
                "독서실, 원격교습, 학원 사정으로 인한 반환(제1호·제2호)은 다루지 않는다.",))

register("kr.consumer.wedding.cancel", "예식장 계약 해제 위약금", "소비자·환불",
         wedding_cancel, [SOURCES["kftc_wedding"]], effective_from=KFTC_2025_14, verified="원문 대조 완료",
         notes=("권고 기준. 2025-12-18 전에 적용되던 옛 기준은 넣지 않았다.",))

register("kr.consumer.lodging.cancel", "숙박 예약 취소 환급", "소비자·환불",
         lodging_cancel, [SOURCES["kftc_lodging"]], effective_from=KFTC_2025_14, verified="원문 대조 완료",
         notes=("권고 기준. 공휴일 자동 판정은 2026~2027년만 들어 있다.",))

register("kr.consumer.dining.refund", "음식점 예약보증금 환급", "소비자·환불",
         dining_refund, [SOURCES["kftc_dining"]], effective_from=KFTC_2025_14, verified="원문 대조 완료",
         notes=("별표 2 '연회시설 운영업 외 외식업'을 국가법령정보센터에서 받은 별표 파일과 대조함(2026-12-12).",
                "일반음식점: 1시간 전까지 전액, 그 뒤 25%, 예약부도 0. 예약기반음식점: 24시간 전까지 전액, 1시간 전까지 50%, 그 뒤 25%, 예약부도 0. 한도 20%·40%.",
                "연회시설 운영업(돌잔치·회갑연 등)은 다루지 않는다.",))

register("kr.consumer.travel.cancel", "국외 패키지여행 취소 위약금", "소비자·환불",
         travel_cancel, [SRC_TRAVEL], verified="원문 대조 완료",
         notes=("별표 2 '국외여행'의 여섯 구간(30일 전까지 계약금 환급, 10%, 15%, 20%, 30%, 당일 50%)과 불가항력 비고를 별표 파일과 대조함(2026-12-12).",
                "이 구간표가 처음 시행된 날은 확인하지 못해 시행일을 비워 둔다.",
                "참가자 수 미달, 감염병 특례, 여행 출발 뒤의 일정 변경은 다루지 않는다.",))

register("kr.consumer.installment.defense", "할부항변권 대상 여부", "소비자·결제",
         prepay_check, [SRC_INSTALLMENT], verified="원문 대조 완료",
         notes=("법 제2조 제1호(2개월 이상 3회 이상 분할), 제16조(신용제공자 7영업일), 시행령 제11조(신용카드 20만 원)를 현행 본문과 대조함(2026-12-12).",
                "신용카드가 아닌 간접할부(기준 10만 원)는 다루지 않는다.",))

# ---- 노동 (시제품) ----
register("kr.labor.annual_leave.days", "연차 유급휴가 일수", "노동",
         annual_leave_days, [SRC_LEAVE], verified="원문 대조 완료",
         notes=("현행 본문(시행 2026-12-10)과 대조함. 2027년에 시행될 개정이 있는지는 따로 확인해야 한다.",
                "시행령 별표 1 <개정 2026.12.7.>에 제60조가 없음을 대조함(2026-12-12). 4명 이하 사업장에는 적용되지 않는다.",))

register("kr.labor.dismissal_notice.pay", "해고예고수당", "노동",
         dismissal_notice_pay, [SRC_NOTICE], verified="원문 대조 완료",
         notes=("현행 본문(시행 2026-12-10)과 대조함. 예외 제3호의 구체적 사유(고용노동부령)는 다루지 않는다.",
                "시행령 별표 1 <개정 2026.12.7.>에 제26조가 있음을 대조함(2026-12-12). 4명 이하 사업장에도 적용된다.",))

register("kr.labor.severance.pay", "퇴직금", "노동",
         severance_pay, [SRC_SEVERANCE], verified="원문 대조 완료",
         notes=("퇴직급여법 현행 본문(시행 2026-09-18)과 근로기준법 제2조(시행 2026-12-10)를 대조함(2026-12-12).",
                "1년 미만 끝수를 날수로 비례하는 것은 조문이 아니라 실무 관행이다. 평균임금에 넣을 임금 항목은 판단하지 않는다.",))

register("kr.labor.weekly_holiday.pay", "주휴수당", "노동",
         weekly_holiday_pay, [SRC_WEEKLY_HOLIDAY], verified="원문 대조 완료",
         notes=("근로기준법 제55조·제18조 제3항, 시행령 제30조와 별표 2(단시간근로자 1일 소정근로시간 산정)를 대조함(2026-12-12).",
                "1주 단위로 계산한다. 4주 평균이 15시간 근처에서 오르내리는 경우는 다루지 않는다.",))

# 같은 규칙의 두 판. 기준일로 고른다.
_MW = [(2026, 10_320, "고용노동부고시 제2025-47호(2025-08-05) 본문 전사본의 '모든 산업 시간급 10,320원, 월 환산 209시간 기준 2,156,880원'과 대조(2026-12-13). "
                      "국가법령정보센터 본문·관보 PDF는 직접 열지 못함"),
       (2027, 10_700, "고용노동부고시 제2026-60호(2026-08-05, 시행 2027-01-01, 국가법령정보센터 행정규칙 목록에서 번호·시행일 확인) "
                      "본문 전사본의 '모든 산업 시간급 10,700원, 월 환산 209시간 기준 2,236,300원'과 대조(2026-12-13). 관보 PDF는 직접 열지 못함")]
for _y, _rate, _how in _MW:
    register("kr.labor.minimum_wage.check", f"최저임금 미달 여부({_y}년)", "노동",
             make_minimum_wage_check(_y, _rate, _how), [_src_minwage(_y, _rate, _how)],
             effective_from=f"{_y}-01-01", effective_to=f"{_y}-12-31", verified="2차 자료 교차 확인")

# ---- 교통: 시외버스 승차권 반환. 출발 후 공제율이 해마다 달라 판을 셋으로 나눈다 ----
for _from, _to, _pct, _label in [("2025-12-18", "2025-12-31", 50, "2025년"), ("2026-01-01", "2026-12-31", 60, "2026년"),
                                 ("2027-01-01", None, 70, "2027년부터")]:
    register("kr.consumer.bus.ticket_refund", f"시외버스 승차권 반환({_label})", "소비자·교통",
             make_bus_ticket_refund(_pct, _label), [SRC_BUS], effective_from=_from, effective_to=_to,
             verified="원문 대조 완료",
             notes=("고시 제2025-14호 별표 2의 문언대로. 2025-12-18 전의 기준은 넣지 않았다.",
                    "기준일에는 출발일을 넣는다. 공제율이 바뀌는 기준이 출발일인지 반환일인지는 고시에 적혀 있지 않다.",))
