"""손계산 검증 사례(cases/*.json)를 사람이 묻는 말투의 질문으로 바꾼다. 정답은 엔진 계산값(= 손계산과 일치함이 시험으로 확인됨).

출력: bench/llm/questions.jsonl  (한 줄에 질문 하나)
  id, rule, as_of, question, answer_type(won|days|bool), gold, temporal(해마다 바뀌는 규칙인지)
계산을 거절해야 하는 사례('오류')는 이번 판에서는 뺀다.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import engine  # noqa: E402,F401
from engine import core  # noqa: E402

W = lambda n: f"{n:,}원"  # noqa: E731
DAYN = {"weekday": "평일", "weekend": "주말", "holiday": "명절"}
BUS = {"2days_before": "출발 2일 전에", "1day_to_3h": "출발 하루 전(출발 3시간보다는 이전)에", "under_3h": "출발 3시간도 안 남았을 때(출발 전)",
       "after_departure": "버스가 출발한 뒤(도착 예정 시각 전)에", "after_arrival": "도착 예정 시각이 지난 뒤에"}


def gym(i):
    s = f"헬스장 이용료로 {W(i['fee'])}을 냈어요. "
    if "start_date" in i:
        s += f"이용 기간은 {i['start_date']}부터 {i['end_date']}까지이고 {i['cancel_date']}에 해지했어요. "
        if i.get("hold_days"):
            s += f"중간에 {i['hold_days']}일 정지(홀딩)했어요. "
    else:
        unit = "회" if i.get("contract") == "count" else "일"
        what = "PT로" if unit == "회" else "기간제 회원권으로"
        if i.get("used", 0) == 0:
            s += f"{what} {i['total']}{unit} 계약했는데 이용을 시작하기 전에 해지했어요. "
        else:
            s += f"{what} {i['total']}{unit} 계약했고 {i['used']}{unit} 이용한 뒤 해지했어요. "
    s += "헬스장 사정으로 그만두게 된 거예요. " if i.get("fault") == "business" else "제 사정으로 그만두는 거예요. "
    return s + "법 기준으로 돌려받을 금액은 얼마인가요?", "won", "기준환급액"


def academy(i):
    m = i.get("months", 1)
    s = f"학원비가 한 달에 {W(i['monthly_fee'])}이고 {m}개월치를 냈어요. "
    if m > 1:
        s += f"지금 {i['current_month']}번째 달이에요. "
    if i.get("sessions_total"):
        s += f"이번 달 수업은 총 {i['sessions_total']}회인데 {i.get('sessions_elapsed', 0)}회가 지난 뒤 그만뒀어요. "
    else:
        s += "수업이 시작되기 전에 그만뒀어요. "
    return s + "제 사정으로 그만두는 건데, 법 기준으로 돌려받을 금액은 얼마인가요?", "won", "기준환급액"


def wedding(i, key):
    s = f"예식장 총비용이 {W(i['total_cost'])}이고 계약금으로 {W(i['deposit'])}을 냈어요. 예식일은 {i['wedding_date']}이고 {i['cancel_date']}에 제 사정으로 취소했어요. "
    if i.get("contract_date"):
        s += f"계약은 {i['contract_date']}에 했어요. "
    if i.get("replacement_booked"):
        s += "그 날짜에 다른 예약이 잡혔대요. "
    if key == "정산.추가로낼금액":
        return s + "공정위 기준으로 계약금 말고 추가로 더 내야 하는 금액은 얼마인가요? (없으면 0원)", "won", key
    if key == "정산.돌려받을금액":
        return s + "공정위 기준으로 돌려받을 금액은 얼마인가요?", "won", key
    return s + "공정위 기준으로 위약금은 얼마인가요?", "won", "위약금"


def lodging(i):
    s = f"숙박비 {W(i['total_fee'])}짜리 숙소를 예약했어요. 숙박일은 {i['checkin_date']}이고 {i['cancel_date']}에 취소했어요. "
    if i.get("fault") == "business":
        s += "숙소 쪽 사정으로 취소된 거예요. "
    if i.get("disaster"):
        s += "태풍(천재지변) 때문에 취소했어요. "
    return s + "공정위 기준으로 돌려받을 금액은 얼마인가요?", "won", "기준환급액"


def dining(i):
    kind = {"reservation_based": "예약 손님에 맞춰 재료를 준비하는 예약제 식당", "general": "일반 음식점"}[i["shop_type"]]
    s = f"{kind}에 총 {W(i['total_amount'])}어치를 예약하고 예약금 {W(i['deposit'])}을 냈어요. "
    if i.get("notified") is False:
        s += "가게가 예약금 규정을 미리 알려 주지는 않았어요. "
    elif i["shop_type"] == "reservation_based":
        s += "가게는 예약제 식당 기준을 미리 문자로 알려 줬어요. "
    if i.get("no_show"):
        s += "연락 없이 가지 못했어요(노쇼). "
    else:
        s += f"예약 시간 {i['hours_before']}시간 전에 취소했어요. "
    return s + "공정위 기준으로 돌려받을 예약금은 얼마인가요?", "won", "기준환급액"


def travel(i, key):
    s = f"해외 패키지여행 요금이 {W(i['tour_price'])}이고 지금까지 {W(i['paid'])}을 냈어요. 출발일은 {i['depart_date']}이고 {i['cancel_date']}에 제 사정으로 취소했어요. "
    if key == "정산.돌려받을금액":
        return s + "공정위 기준으로 돌려받을 금액은 얼마인가요? (없으면 0원)", "won", key
    if key == "정산.추가로낼금액":
        return s + "공정위 기준으로 추가로 더 내야 하는 금액은 얼마인가요? (없으면 0원)", "won", key
    return s + "공정위 기준으로 위약금은 얼마인가요?", "won", "위약금"


def installment(i):
    how = {"card_installment": f"신용카드 {i.get('installment_months', 0)}개월 할부", "card_lump": "신용카드 일시불"}.get(i["method"], i["method"])
    return (f"{W(i['amount'])}짜리 회원권을 {how}로 결제했어요. 가게가 문을 닫으면 남은 할부금 지급을 카드사에 거절할 수 있는 "
            "할부항변권 대상인가요? 예/아니오로 답해 주세요."), "bool", "할부항변권대상"


def leave(i):
    y = i["years_completed"]
    s = "직원 5명 이상 회사에 다녀요. " if i.get("workers_5plus", True) else "직원이 4명인 회사에 다녀요. "
    if i.get("weekly_hours", 40) < 15:
        s += f"일주일에 {i['weekly_hours']}시간 일해요. "
    if y == 0:
        s += f"입사한 지 1년이 안 됐고 지금까지 {i.get('months_perfect', 0)}개월 개근했어요. "
    else:
        s += f"같은 회사에서 계속 일한 지 만 {y}년이 됐어요. "
        s += "지난 1년 출근율은 80% 이상이에요. " if i.get("attended_80", True) else f"지난 1년 출근율이 80%가 안 되고 {i.get('months_perfect', 0)}개월 개근했어요. "
    return s + "법으로 정해진 연차 유급휴가는 며칠인가요?", "days", "연차일수"


def notice(i):
    s = f"1일 통상임금이 {W(i['daily_ordinary_wage'])}이에요. "
    if i.get("service_under_3_months"):
        s += "입사한 지 2개월 됐어요. "
    s += f"회사가 해고를 {i['notice_days']}일 전에 알려 줬어요. " if i.get("notice_days") else "회사가 예고 없이 오늘 해고했어요. "
    return s + "받을 수 있는 해고예고수당은 얼마인가요? (없으면 0원)", "won", "해고예고수당"


def minwage(i):
    if i.get("hourly_wage"):
        s = f"시급 {W(i['hourly_wage'])}을 받고 있어요. "
    else:
        s = f"주 40시간 일하고 월급 {W(i['monthly_wage'])}을 받아요(연장수당 등은 없음). "
    return s + "지금 기준으로 최저임금보다 적은가요? 예/아니오로 답해 주세요.", "bool", "미달"


def bus(i):
    return (f"시외버스표를 {W(i['fare'])}에 샀는데 {BUS[i['stage']]} 반환했어요. {DAYN[i['day_type']]} 운행 버스예요. "
            "공정위 기준으로 돌려받을 금액은 얼마인가요?"), "won", "기준환급액"


BUILD = {
    "kr.consumer.gym.refund": gym, "kr.education.academy.refund": academy, "kr.consumer.lodging.cancel": lodging,
    "kr.consumer.dining.refund": dining, "kr.consumer.installment.defense": installment, "kr.labor.annual_leave.days": leave,
    "kr.labor.dismissal_notice.pay": notice, "kr.labor.minimum_wage.check": minwage, "kr.consumer.bus.ticket_refund": bus,
}
TEMPORAL = {"kr.labor.minimum_wage.check", "kr.consumer.bus.ticket_refund"}


def _dig(o, path):
    for p in path.split("."):
        o = o[p]
    return o


def main():
    out, n = [], 0
    for f in sorted(os.listdir(os.path.join(ROOT, "cases"))):
        doc = json.load(open(os.path.join(ROOT, "cases", f), encoding="utf-8"))
        rid = doc["rule"]
        # 실험 1판(96문항)을 고정한다. 그 뒤에 추가한 규칙(퇴직금·주휴수당 등)은 2판에서 넣는다.
        if rid not in BUILD and rid not in ("kr.consumer.wedding.cancel", "kr.consumer.travel.cancel"):
            continue
        for c in doc["cases"]:
            if c.get("오류"):
                continue
            keys = list(c["기대"])
            if rid == "kr.consumer.wedding.cancel":
                key = next((k for k in ("위약금", "정산.추가로낼금액", "정산.돌려받을금액") if k in keys), None)
                q, typ, key = wedding(c["입력"], key)
            elif rid == "kr.consumer.travel.cancel":
                key = next((k for k in ("위약금", "정산.돌려받을금액", "정산.추가로낼금액") if k in keys), None)
                q, typ, key = travel(c["입력"], key)
            elif rid == "kr.labor.minimum_wage.check" and "적용연도" not in keys and "미달" not in keys:
                continue
            else:
                q, typ, key = BUILD[rid](c["입력"])
            # 질문 속 '오늘'이 취소일보다 앞서면 어색하다. 취소일이 있으면 그날을 기준일로 쓴다.
            as_of = c["입력"].get("cancel_date") or c.get("기준일") or "2026-12-01"
            gold = _dig(core.calculate(rid, c["입력"], as_of), key)
            n += 1
            out.append({"id": f"{rid}#{n}", "rule": rid, "as_of": as_of, "question": f"오늘은 {as_of}입니다. " + q,
                        "answer_type": typ, "gold": gold, "temporal": rid in TEMPORAL, "case": c["이름"]})
    # 숙박은 성수기·주말 여부를 날짜에서 스스로 판단해야 한다. 그 판단을 빼고 비교하려고, 구분을 적어 준 판을 따로 만든다.
    explicit = []
    for r in out:
        if r["rule"] == "kr.consumer.lodging.cancel":
            c = next(c for c in json.load(open(os.path.join(ROOT, "cases", "kr.consumer.lodging.cancel.json"), encoding="utf-8"))["cases"]
                     if c["이름"] == r["case"])
            season = core.calculate(r["rule"], c["입력"], r["as_of"]).get("적용구분")
            if season:
                explicit.append({**r, "id": r["id"] + "-explicit",
                                 "question": r["question"].replace("공정위 기준으로", f"이 숙박은 {season}에 해당해요. 공정위 기준으로")})
    epath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions_lodging_explicit.jsonl")
    with open(epath, "w", encoding="utf-8") as fh:
        for row in explicit:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"숙박 구분 명시판 {len(explicit)}개 →", epath)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "questions.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for row in out:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    by = {}
    for r in out:
        by[r["rule"]] = by.get(r["rule"], 0) + 1
    print(f"질문 {len(out)}개 →", path)
    for k, v in sorted(by.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
