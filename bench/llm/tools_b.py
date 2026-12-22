"""조건 B: 모델이 계산 엔진을 도구로 불러 쓰게 한다(OpenAI 호환 function calling).

엔진은 실험하는 컴퓨터에서 직접 돌린다(네트워크 없음). 모델은 규칙과 입력값만 고르고, 계산은 엔진이 한다.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import engine  # noqa: E402,F401
from engine import core  # noqa: E402
from engine.common import RuleError  # noqa: E402

# 실험 1판(96문항) 동안은 이 설명을 바꾸지 않는다(조건이 달라지므로). 퇴직금·주휴수당은 2판에서 넣는다.
# 규칙별 입력 설명. 엔진 함수 서명과 server.py 도구 설명을 옮겼다(모델이 입력값을 고를 수 있게).
GUIDE = """사용할 수 있는 규칙(rule_id)과 입력(inputs). 날짜는 'YYYY-MM-DD', 금액은 원 단위 정수.
- kr.consumer.gym.refund 체육시설(헬스장·PT 등) 이용료 반환: fee(결제 총액), contract('period' 기간제|'count' 횟수제), total/used(계약 일수·횟수와 경과 일수·이용 횟수), 또는 기간제는 start_date·end_date·cancel_date, hold_days(정지 일수), fault('consumer'|'business'), started(이용 시작 여부, 시작 전이면 false)
- kr.education.academy.refund 학원 교습비 반환(본인 사정): monthly_fee, months(결제 개월 수), current_month(지금 몇 번째 달), sessions_total/sessions_elapsed(이번 달 총 수업 횟수와 지난 횟수), started(시작 전이면 false)
- kr.consumer.wedding.cancel 예식장 계약 해제: total_cost, deposit, wedding_date, cancel_date, contract_date, replacement_booked(그 날짜에 다른 예약이 잡혔는지), fault
- kr.consumer.lodging.cancel 숙박 예약 취소: total_fee, checkin_date, cancel_date, fault, disaster(천재지변 등 기상특보로 당일 이용 불가). 성수기·주말은 날짜로 자동 판단
- kr.consumer.dining.refund 음식점 예약보증금: total_amount, deposit, shop_type('general' 일반|'reservation_based' 예약기반), hours_before(이용 시각까지 남은 시간), no_show(true면 노쇼), notified(가게가 기준을 미리 알렸는지)
- kr.consumer.travel.cancel 국외여행 취소: tour_price, paid(낸 금액), depart_date, cancel_date
- kr.consumer.installment.defense 할부항변권 대상 여부: amount, method('card_installment' 할부|'card_lump' 일시불|'cash'|'transfer'), installment_months, sector('gym'|'yoga'|'pilates'|'academy'|'etc')
- kr.labor.annual_leave.days 연차 일수: years_completed(계속근로 만 연수, 1년 미만이면 0), attended_80(출근율 80% 이상), months_perfect(개근한 달 수), weekly_hours, workers_5plus(5인 이상 사업장)
- kr.labor.dismissal_notice.pay 해고예고수당: daily_ordinary_wage, notice_days(며칠 전에 알렸는지, 예고 없으면 0), service_under_3_months(근무 3개월 미만)
- kr.labor.minimum_wage.check 최저임금 미달 여부: hourly_wage 또는 monthly_wage(월급, 주 40시간이면 월 209시간)
- kr.consumer.bus.ticket_refund 시외버스 승차권 반환: fare, stage('2days_before'|'1day_to_3h'|'under_3h'|'after_departure'|'after_arrival'), day_type('weekday'|'weekend'|'holiday')
as_of에는 질문의 '오늘' 날짜를 넣으세요. 결과에 오류가 오면 입력을 고쳐 다시 부르세요."""

TOOLS = [{"type": "function", "function": {
    "name": "calculate",
    "description": "한국 법령·고시 기준 계산 엔진. " + GUIDE,
    "parameters": {"type": "object", "properties": {
        "rule_id": {"type": "string"},
        "inputs": {"type": "object"},
        "as_of": {"type": "string", "description": "YYYY-MM-DD"}},
        "required": ["rule_id", "inputs"]}}}]

SYSTEM_B = ("당신은 한국 소비자·노동 법령 상담원입니다. 계산은 반드시 calculate 도구로 하세요. "
            "도구 결과의 금액·일수·판정을 그대로 쓰고, 마지막 줄에 '정답: ' 뒤에 답만 적으세요. "
            "금액은 숫자와 '원', 일수는 숫자와 '일', 예/아니오 질문은 '예' 또는 '아니오'.")


def run_tool(args_json: str) -> str:
    try:
        a = json.loads(args_json or "{}")
        res = core.calculate(a["rule_id"], a.get("inputs") or {}, a.get("as_of") or None)
        txt = json.dumps(res, ensure_ascii=False, default=str)
    except (RuleError, KeyError, TypeError, ValueError) as e:
        txt = json.dumps({"오류": str(e)}, ensure_ascii=False)
    return txt[:2500]  # 분당 토큰 한도를 넘지 않게 자른다


# 조건 B2(12/22 추가): B의 실패 두 유형을 막는 지시만 더한 판. 도구·엔진은 B와 같다.
#  1) 도구 결과를 받고도 직접 다시 계산해 덮어씀 → 결과의 값을 그대로 옮기게 한다.
#  2) 질문에 없는 입력(예: 계약일)을 지어 넣음 → 질문에 나온 값만 넣게 한다.
SYSTEM_B2 = SYSTEM_B + (
    " 도구 결과를 받은 뒤에는 직접 다시 계산하지 마세요. 결과에 있는 금액(기준환급액·위약금·퇴직금 등)을 숫자 그대로 옮겨 답하세요."
    " 결과가 상식과 달라 보여도 결과를 따르세요. 법령 기준이 그렇게 정해져 있습니다."
    " inputs에는 질문에 나온 값만 넣으세요. 질문에 없는 날짜(계약일 등)나 사정은 지어내지 말고 빼세요.")
