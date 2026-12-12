"""시외버스 승차권 반환(여객이 여행을 보류할 때).

근거: 소비자분쟁해결기준(공정거래위원회고시 제2025-14호) 별표 2, 운수업 '시외버스' 5) 여객이 승차권 반환 시
 - 출발 2일 전                      : 운임 전액 환급
 - 출발 1일 전 ~ 3시간 이전         : 운임의 5%(주말 7.5%, 명절 10%) 공제 후 환급
 - 출발 3시간 미만 ~ 출발 전        : 운임의 10%(주말 15%, 명절 20%) 공제 후 환급
 - 출발 후 ~ 도착예정시간 이전      : 운임의 50% 공제 후 환급
   (단, 고속버스 운송약관에 근거하여 2026년에는 60%, 2027년부터는 70%를 공제)
 - 도착시간 초과                    : 환급 불가

어느 구간인지, 주말·명절인지는 입력으로 받는다. 구간 경계와 주말·명절의 범위는 고시에 정의가 없어 이 도구가 판단하지 않는다.
출발 후 공제율은 해마다 달라서 판을 나눠 두었다. 기준일(as_of)에는 출발일을 넣는다.
"""
from __future__ import annotations

from fractions import Fraction

from .common import RuleError, finish, fmt, positive_int, won

RULESET = "KR-KFTC-2025-14"

SRC_BUS = {"구분": "고시", "이름": "소비자분쟁해결기준(공정거래위원회고시 제2025-14호) 별표 2 운수업 시외버스 5) 승차권 반환",
           "기준일": "2025-12-18 시행", "효력": "합의·권고 기준(운송약관이 따로 있으면 그 약관을 먼저 확인)",
           "검증": "국가법령정보센터에서 받은 별표 2 파일 원문 대조(2026-12-12)"}

STAGES = {"2days_before": "출발 2일 전", "1day_to_3h": "출발 1일 전 ~ 3시간 이전", "under_3h": "출발 3시간 미만 ~ 출발 전",
          "after_departure": "출발 후 ~ 도착예정시간 이전", "after_arrival": "도착시간 초과"}
DAYS = {"weekday": "평일", "weekend": "주말", "holiday": "명절"}
BEFORE = {"1day_to_3h": {"weekday": Fraction(5, 100), "weekend": Fraction(75, 1000), "holiday": Fraction(10, 100)},
          "under_3h": {"weekday": Fraction(10, 100), "weekend": Fraction(15, 100), "holiday": Fraction(20, 100)}}


def make_bus_ticket_refund(after_departure_pct: int, label: str):
    def bus_ticket_refund(fare, stage: str, day_type: str = "weekday") -> dict:
        fare_i = positive_int("운임", fare)
        if stage not in STAGES:
            raise RuleError(f"stage는 {list(STAGES)} 중 하나여야 합니다.")
        if day_type not in DAYS:
            raise RuleError(f"day_type은 {list(DAYS)} 중 하나여야 합니다.")
        notes = ["어느 구간인지와 주말·명절 여부는 입력한 대로 계산했습니다. 고시에는 그 범위의 정의가 없습니다.",
                 "공제액의 원 미만은 버렸습니다(고시에 끝수 규정이 없어 도구 규칙으로 정함)."]
        if stage == "2days_before":
            rate = Fraction(0)
        elif stage in BEFORE:
            rate = BEFORE[stage][day_type]
        elif stage == "after_departure":
            rate = Fraction(after_departure_pct, 100)
            notes.append(f"출발 후 공제율은 해마다 다릅니다. 이 계산은 {label} 기준 {after_departure_pct}%입니다.")
        else:
            rate = Fraction(1)
        deduction = won(fare_i * rate)
        pct = f"{float(rate * 100):g}%"
        return finish({"분야": "소비자·교통", "항목": "시외버스 승차권 반환", "구간": STAGES[stage], "요일구분": DAYS[day_type],
                       "공제율": pct, "공제액": deduction, "기준환급액": fare_i - deduction,
                       "계산식": f"{fmt(fare_i)} - {fmt(fare_i)} × {pct}", "입력": {"운임": fare_i},
                       "근거": [SRC_BUS], "주의": notes}, RULESET)
    return bus_ticket_refund
