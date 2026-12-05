"""기대값은 모두 손으로 계산한 값이다. 출처가 있는 사례는 주석에 적었다."""
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import (RuleError, academy_refund, check_clauses, check_offer,  # noqa: E402
                    dining_refund, gym_refund, lodging_cancel, lodging_schedule,
                    next_steps, owner_notice, request_message, short_summary,
                    wedding_cancel, wedding_schedule)
from engine.lodging import is_peak  # noqa: E402


# ---------- 체육시설업 ----------
def test_gym_period_after_start():
    # 100만 원, 150일 계약, 30일 이용 → 이용분 20만 + 위약금 10만 공제
    r = gym_refund(1_000_000, "period", total=150, used=30)
    assert r["기준환급액"] == 700_000
    assert r["시점"] == "이용개시일 이후"


def test_gym_count_pt():
    # PT 20회 752,400원, 5회 이용(2016년 소비자원 사례의 계약 조건)
    r = gym_refund(752_400, "count", total=20, used=5)
    assert r["공제내역"][0]["금액"] == 188_100
    assert r["공제내역"][1]["금액"] == 75_240
    assert r["기준환급액"] == 489_060


def test_gym_before_start():
    r = gym_refund(600_000, "period", total=180, used=0)
    assert r["시점"] == "이용개시일 전"
    assert r["기준환급액"] == 540_000


def test_gym_business_fault():
    r = gym_refund(600_000, "period", total=180, used=60, fault="business")
    assert r["기준환급액"] == 600_000 - 200_000 + 60_000


def test_gym_dates_and_hold():
    r = gym_refund(300_000, "period", start_date="2026-09-01", end_date="2026-11-29",
                   cancel_date="2026-09-30")
    assert r["입력"]["계약"] == "90일" and r["입력"]["경과"] == "30일"
    assert r["기준환급액"] == 300_000 - 100_000 - 30_000
    r2 = gym_refund(300_000, "period", start_date="2026-09-01", end_date="2026-11-29",
                    cancel_date="2026-09-30", hold_days=9)
    assert r2["입력"]["경과"] == "21일"
    assert r2["기준환급액"] == 300_000 - 70_000 - 30_000
    r3 = gym_refund(300_000, "period", start_date="2026-09-01", end_date="2026-11-29",
                    cancel_date="2026-08-25")
    assert r3["기준환급액"] == 270_000


def test_gym_no_negative_and_errors():
    r = gym_refund(100_000, "period", total=10, used=10)
    assert r["기준환급액"] == 0
    with pytest.raises(RuleError):
        gym_refund(0, "period", total=10, used=1)
    with pytest.raises(RuleError):
        gym_refund(100_000, "period", total=10, used=11)
    with pytest.raises(RuleError):
        gym_refund(100_000, "weekly", total=10, used=1)


# ---------- 업체 제시액 검증 ----------
def test_check_offer_finds_gap():
    std = gym_refund(300_000, "period", start_date="2026-09-01", end_date="2026-11-29",
                     cancel_date="2026-09-30")
    assert std["기준환급액"] == 170_000
    c = check_offer(std, 120_000, [
        {"name": "이용료 30일분", "amount": 135_000},
        {"name": "위약금", "amount": 30_000},
        {"name": "카드 수수료", "amount": 5_250},
        {"name": "사은품(프로틴)", "amount": 9_750},
    ])
    assert c["차액"] == 50_000 and c["판정"] == "기준보다 적게 제시"
    verdicts = {row["항목"]: row["판정"] for row in c["공제항목점검"]}
    assert verdicts["이용료 30일분"] == "이용분 과다"
    assert verdicts["위약금"] == "위약금 인정"
    assert verdicts["카드 수수료"] == "기준에 없음"
    assert verdicts["사은품(프로틴)"] == "기준에 없음"
    assert c["기준에없는공제합계"] == 50_000  # 차액과 일치


def test_check_offer_equal_and_unknown():
    std = gym_refund(1_000_000, "period", total=150, used=30)
    c = check_offer(std, 700_000, [{"name": "기타 비용", "amount": 0}])
    assert c["판정"] == "기준과 같음"
    assert c["공제항목점검"][0]["판정"] == "확인 필요"


def test_check_clauses():
    t = "특가 상품은 환불 불가이며, 중도 해지 시 위약금 30%와 카드 수수료를 공제합니다. 양도 불가."
    r = check_clauses(t)
    labels = [f["조건"] for f in r["찾은조건"]]
    assert "환불 불가 조항" in labels
    assert "10%를 넘는 위약금" in labels
    assert "카드 수수료 추가 공제" in labels
    assert "양도 불가 조항" in labels
    assert check_clauses("해지 시 위약금 10%를 공제합니다.")["찾은개수"] == 0


# ---------- 학원 ----------
def test_academy_one_month():
    # 4주 20만 원, 1/4 경과 → 2/3 반환 = 133,333원
    assert academy_refund(200_000, sessions_total=8, sessions_elapsed=2)["기준환급액"] == 133_333
    assert academy_refund(200_000, sessions_total=8, sessions_elapsed=3)["기준환급액"] == 100_000
    assert academy_refund(200_000, sessions_total=8, sessions_elapsed=4)["기준환급액"] == 0
    assert academy_refund(200_000, sessions_total=9, sessions_elapsed=3)["기준환급액"] == 100_000  # 정확히 1/3
    assert academy_refund(200_000)["기준환급액"] == 200_000  # 시작 전
    assert academy_refund(200_000, sessions_total=8, sessions_elapsed=0, started=True)["기준환급액"] == 133_333


def test_academy_multi_month_and_deadline():
    r = academy_refund(300_000, months=6, current_month=3, sessions_total=12, sessions_elapsed=5,
                       cancel_date="2026-12-01")
    assert r["납부총액"] == 1_800_000
    assert r["기준환급액"] == 150_000 + 3 * 300_000
    assert r["반환기한"] == "2026-12-06"
    with pytest.raises(RuleError):
        academy_refund(300_000, months=3, current_month=4, sessions_total=8, sessions_elapsed=1)


# ---------- 예식업 ----------
W = date(2027, 5, 23)


def _d(n):
    return (W - timedelta(days=n)).isoformat()


@pytest.mark.parametrize("days,rate", [(200, 0), (150, 0), (149, 10), (60, 10), (59, 20), (30, 20),
                                       (29, 40), (10, 40), (9, 50), (1, 50), (0, 70)])
def test_wedding_bands(days, rate):
    r = wedding_cancel(10_000_000, 1_000_000, W.isoformat(), _d(days))
    assert r["위약금비율"] == rate
    assert r["위약금"] == 10_000_000 * rate // 100


def test_wedding_netting_withdrawal_replacement():
    r = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-01")
    assert r["위약금"] == 4_000_000
    assert r["정산"] == {"돌려받을금액": 0, "추가로낼금액": 3_000_000}
    r0 = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", _d(200))
    assert r0["정산"] == {"돌려받을금액": 1_000_000, "추가로낼금액": 0}
    rw = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-04", contract_date="2027-04-20")
    assert rw["위약금"] == 0 and "청약철회" in rw["시점"]
    rw2 = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-06", contract_date="2027-04-20")
    assert rw2["위약금비율"] == 40  # 16일째는 숙려기간 밖
    rr = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-20", replacement_booked=True)
    assert rr["위약금"] == 0
    with pytest.raises(RuleError):
        wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-24")


def test_wedding_schedule():
    s = wedding_schedule(10_000_000, 1_000_000, "2027-05-23", today="2027-04-01")
    dates = [e["날짜"] for e in s["달력일정"]]
    assert dates == ["2027-04-23", "2027-05-13", "2027-05-22"]
    assert "40% 마지막 날" in s["달력일정"][1]["제목"] and "50%" in s["달력일정"][1]["제목"]
    assert len(s["위약금표"]) == 6
    assert s["위약금표"][3]["구간"] == "2027-04-24 ~ 2027-05-13"


# ---------- 숙박업 ----------
def test_peak_dates():
    assert is_peak(date(2027, 12, 25)) and is_peak(date(2027, 2, 20)) and is_peak(date(2027, 8, 24))
    assert not is_peak(date(2027, 2, 21)) and not is_peak(date(2027, 7, 14)) and not is_peak(date(2027, 8, 25))


@pytest.mark.parametrize("cancel,expected", [("2027-07-24", 300_000), ("2027-07-27", 270_000),
                                             ("2027-07-28", 210_000), ("2027-07-30", 150_000),
                                             ("2027-08-02", 60_000), ("2027-08-03", 60_000)])
def test_lodging_peak_weekday(cancel, expected):
    # 2027-08-03은 화요일, 성수기. 7일 전 취소 시 10% 공제(2012년 보도 사례와 같은 구조)
    r = lodging_cancel(300_000, "2027-08-03", cancel)
    assert r["적용구분"] == "성수기 주중"
    assert r["기준환급액"] == expected


def test_lodging_other_cases():
    assert lodging_cancel(300_000, "2027-08-07", "2027-07-31")["기준환급액"] == 240_000  # 성수기 주말 7일 전 20%
    off = lambda c: lodging_cancel(300_000, "2027-04-14", c)["기준환급액"]  # noqa: E731  수요일, 비수기
    assert off("2027-04-12") == 300_000 and off("2027-04-13") == 270_000 and off("2027-04-14") == 240_000
    r = lodging_cancel(300_000, "2027-08-03", "2027-08-01", booked_at="2027-08-01 10:00",
                       cancelled_at="2027-08-01 20:00")
    assert r["기준환급액"] == 300_000 and "24시간" in r["시점"]
    r = lodging_cancel(300_000, "2027-08-03", "2027-08-03", booked_at="2027-08-02 22:00",
                       cancelled_at="2027-08-03 01:00")
    assert r["기준환급액"] == 60_000  # 24시간 안이지만 사용예정일 0시를 넘김
    assert lodging_cancel(300_000, "2027-08-03", "2027-07-29", fault="business")["기준환급액"] == 390_000
    b = lodging_cancel(300_000, "2027-08-03", "2027-08-02", fault="business")
    assert b["기준환급액"] == 300_000 and any("손해배상" in n for n in b["주의"])
    assert lodging_cancel(300_000, "2027-08-03", "2027-08-03", disaster=True)["기준환급액"] == 300_000
    assert lodging_cancel(300_000, "2027-04-14", "2027-04-13", eve_of_holiday=True)["기준환급액"] == 240_000


def test_lodging_rules_from_notice_text():
    # 천재지변 계약금 환급은 숙박 당일 취소만(고시 별표2 숙박업 5)). 미리 취소하면 일반 구간표 + 안내
    r = lodging_cancel(300_000, "2027-08-03", "2027-07-31", disaster=True)
    assert r["기준환급액"] == 150_000 and r["시점"] == "사용예정일 3일 전 취소"
    assert any("숙박 당일" in n for n in r["주의"])
    # 24시간 이내 취소 규정은 성수기 행에만 있음. 비수기(2027-04-14 수)는 구간표대로
    r = lodging_cancel(300_000, "2027-04-14", "2027-04-13", booked_at="2027-04-13 10:00",
                       cancelled_at="2027-04-13 20:00")
    assert r["기준환급액"] == 270_000 and any("성수기에만" in n for n in r["주의"])
    s = lodging_schedule(300_000, "2027-04-14")
    assert "비수기에는 예약 후 24시간" in s["주의"][0]


@pytest.mark.parametrize("checkin,cancel,expected,season", [
    ("2026-12-24", "2026-12-17", 240_000, "성수기 주말"),  # 크리스마스이브(목), 7일 전 20%
    ("2026-12-31", "2026-12-31", 30_000, "성수기 주말"),   # 1월 1일 전날(목), 당일 90%
    ("2027-05-04", "2027-05-03", 240_000, "비수기 주말"),  # 어린이날 전날(화), 1일 전 20%
    ("2027-09-13", "2027-09-13", 210_000, "비수기 주말"),  # 추석 연휴 전날(월), 당일 30%
    ("2027-10-10", "2027-10-09", 240_000, "비수기 주말"),  # 대체공휴일(한글날) 전날(일)
    ("2027-04-14", "2027-04-13", 270_000, "비수기 주중"),  # 평일(수)은 그대로
])
def test_lodging_holiday_eve_auto(checkin, cancel, expected, season):
    r = lodging_cancel(300_000, checkin, cancel)
    assert r["기준환급액"] == expected and r["적용구분"] == season


def test_lodging_holiday_notes():
    r = lodging_cancel(300_000, "2026-12-24", "2026-12-17")
    assert any("기독탄신일" in n for n in r["주의"])
    assert not any("공휴일(" in n for n in lodging_cancel(300_000, "2027-08-04", "2027-07-28")["주의"])
    assert any("2026~2027년" in n for n in lodging_cancel(300_000, "2028-03-07", "2028-03-01")["주의"])
    # 주말 여부를 직접 넣으면 자동 판정 문구를 붙이지 않음
    r = lodging_cancel(300_000, "2026-12-24", "2026-12-17", weekend=False)
    assert r["기준환급액"] == 270_000 and not any("공휴일(" in n for n in r["주의"])


def test_lodging_schedule():
    s = lodging_schedule(300_000, "2027-08-03", today="2027-07-20")
    assert [e["날짜"] for e in s["달력일정"]] == ["2027-07-24", "2027-07-27", "2027-07-29", "2027-07-31"]
    assert s["달력일정"][0]["제목"].startswith("숙소 무료 취소 마지막 날")
    assert [row["환급액"] for row in s["취소표"]] == [300_000, 270_000, 210_000, 150_000, 60_000]
    assert s["취소표"][1]["구간"] == "2027-07-25 ~ 2027-07-27"


# ---------- 외식서비스업 ----------
def test_dining_reservation_based():
    f = lambda **k: dining_refund(300_000, 120_000, "reservation_based", **k)["기준환급액"]  # noqa: E731
    assert f(hours_before=30) == 120_000
    assert f(hours_before=24) == 120_000
    assert f(hours_before=3) == 60_000
    assert f(hours_before=0.5) == 30_000
    assert f(no_show=True) == 0


def test_dining_general_and_caps():
    # 일주일 전에 취소했는데 예약금 10만 원을 못 받았다는 2025년 보도 사례 → 전액 환급 대상
    assert dining_refund(500_000, 100_000, "general", hours_before=168)["기준환급액"] == 100_000
    assert dining_refund(500_000, 100_000, "general", hours_before=0.5)["기준환급액"] == 25_000
    r = dining_refund(200_000, 100_000, "general", no_show=True)
    assert r["위약금한도"] == 40_000 and r["기준환급액"] == 60_000  # 한도 넘게 낸 6만 원은 돌려받음
    r = dining_refund(300_000, 120_000, "reservation_based", hours_before=3, notified=False)
    assert r["적용유형"] == "일반음식점" and r["기준환급액"] == 120_000
    r = dining_refund(1_000_000, 400_000, "general", no_show=True, bulk_or_group=True)
    assert r["위약금한도비율"] == 40 and r["기준환급액"] == 0
    with pytest.raises(RuleError):
        dining_refund(300_000, 120_000, "general")


def test_owner_notice():
    n = owner_notice("스시 예시", 300_000, "reservation_based", late_minutes=20)
    assert n["예약보증금"] == 120_000 and not n["한도초과"]
    assert "24시간 전까지" in n["고지문구"] and "20분" in n["고지문구"]
    assert owner_notice("김밥 예시", 200_000, "general", deposit=100_000)["한도초과"]


# ---------- 문장·요약·재현성 ----------
def test_messages_and_summary():
    std = gym_refund(1_000_000, "period", total=150, used=30)
    m = request_message(std, shop_name="예시 헬스장", today="2026-12-01")
    assert "700,000원" in m["요청문구"] and m["달력일정"][0]["날짜"] == "2026-12-08"
    assert short_summary(std)["글자수"] <= 200
    w = wedding_cancel(10_000_000, 1_000_000, "2027-05-23", "2027-05-01")
    assert "3,000,000원" in request_message(w)["요청문구"]
    assert short_summary(w)["글자수"] <= 200
    assert len(next_steps("gym", installment=True)["추가안내"]) == 2


def test_determinism():
    a = gym_refund(1_000_000, "period", total=150, used=30)
    b = gym_refund(1_000_000, "period", total=150, used=30)
    c = gym_refund(1_000_000, "period", total=150, used=31)
    assert a == b and a["확인코드"] == b["확인코드"] and a["확인코드"] != c["확인코드"]
    assert len(a["확인코드"]) == 12


# ---------- 국외여행 ----------
from engine import (business_status, closure_help, prepay_check,  # noqa: E402
                    travel_cancel, travel_schedule)
from engine.prepay import add_business_days  # noqa: E402

DEP = date(2027, 2, 10)


@pytest.mark.parametrize("days,rate", [(45, 0), (30, 0), (29, 10), (20, 10), (19, 15), (10, 15),
                                       (9, 20), (8, 20), (7, 30), (1, 30), (0, 50)])
def test_travel_bands(days, rate):
    r = travel_cancel(2_000_000, 2_000_000, DEP.isoformat(), (DEP - timedelta(days=days)).isoformat())
    assert r["위약금비율"] == rate and r["위약금"] == 2_000_000 * rate // 100


def test_travel_published_case_and_schedule():
    # 법률 해설 사례: 출발 12일 전 취소, 기준 15% = 113만 4천 원(여행사는 20% = 151만 2천 원 청구)
    r = travel_cancel(7_560_000, 7_560_000, "2027-02-10", "2027-01-29")
    assert r["위약금"] == 1_134_000 and r["정산"]["돌려받을금액"] == 7_560_000 - 1_134_000
    assert 7_560_000 * 20 // 100 == 1_512_000
    r2 = travel_cancel(2_000_000, 300_000, "2027-02-10", "2027-02-05")
    assert r2["정산"] == {"돌려받을금액": 0, "추가로낼금액": 300_000}
    s = travel_schedule(2_000_000, 2_000_000, "2027-02-10", today="2027-01-01")
    assert [e["날짜"] for e in s["달력일정"]] == ["2027-01-11", "2027-01-21", "2027-01-31", "2027-02-02", "2027-02-09"]
    assert s["달력일정"][0]["제목"].startswith("여행 무료 취소 마지막 날")
    assert any("특별약관" in n for n in travel_cancel(2_000_000, 0, "2027-02-10", "2027-02-01", True)["주의"])


# ---------- 선결제 안전·폐업 대응 ----------
def test_prepay_check():
    assert prepay_check(300_000, "card_installment", 3)["할부항변권대상"] is True
    # 금감원이 소개한 사례: 필라테스 18만 원 3개월 할부 → 20만 원 미만이라 대상 아님
    r = prepay_check(180_000, "card_installment", 3, sector="pilates")
    assert r["할부항변권대상"] is False and "20" in " ".join(r["대상이아닌이유"])
    r = prepay_check(500_000, "card_lump", 0, sector="gym", contract_months=12)
    assert r["할부항변권대상"] is False
    assert any("3개월 이상 할부" in a for a in r["권고"]) and any("6개월 이상" in a for a in r["권고"])
    assert any("보증보험" in q for q in r["가게에물어볼것"]) and any("14일" in q for q in r["가게에물어볼것"])
    assert prepay_check(500_000, "card_installment", 2)["할부항변권대상"] is False
    with pytest.raises(RuleError):
        prepay_check(500_000, "point")


def test_closure_help():
    # 1년 회원권을 6개월 할부로 결제, 2개월 뒤 폐업 → 아직 내지 않은 4회분을 거절할 수 있음
    r = closure_help(1_200_000, "card_installment", 6, 2, notified_date="2026-12-01")
    assert r["할부항변권대상"] and r["거절가능금액"] == 800_000
    assert r["달력일정"][0]["날짜"] == "2026-12-10"
    assert closure_help(1_200_000, "card_installment", 6, 6)["거절가능금액"] == 0
    assert closure_help(1_200_000, "transfer")["할부항변권대상"] is False
    assert add_business_days(date(2026, 12, 4), 1) == date(2026, 12, 7)  # 금요일 다음 영업일은 월요일


def test_business_status_mocked():
    from datetime import datetime
    now = datetime(2026, 12, 1, 10, 0)
    assert business_status("123-45-67890", service_key="", now=now)["조회됨"] is False
    ok = business_status("1234567890", "k", fetch=lambda u, p: {"data": [{"b_stt": "계속사업자", "tax_type": "부가가치세 일반과세자", "end_dt": ""}]}, now=now)
    assert ok["조회됨"] and ok["영업상태"] == "계속사업자" and ok["조회시각"] == "2026-12-01 10:00 (KST)"
    assert ok["사업자번호"] == "123-45-*****" and "보장은 아닙니다" in ok["해석"]
    closed = business_status("1234567890", "k", fetch=lambda u, p: {"data": [{"b_stt": "폐업자", "end_dt": "20261115"}]}, now=now)
    assert closed["영업상태"] == "폐업자" and closed["폐업일"] == "20261115"

    def boom(u, p):
        raise OSError("network")
    assert business_status("1234567890", "k", fetch=boom, now=now)["조회됨"] is False
    with pytest.raises(RuleError):
        business_status("12345")


def test_business_status_key_encoding():
    seen = []

    def fake(url, payload):
        seen.append(url)
        return {"data": [{"b_stt": "계속사업자"}]}
    business_status("1234567890", "ab+c/d==", fetch=fake)      # 디코딩 키 → 인코딩해서 보냄
    business_status("1234567890", "ab%2Bc%2Fd%3D%3D", fetch=fake)  # 인코딩 키 → 그대로 보냄
    assert seen[0].endswith("serviceKey=ab%2Bc%2Fd%3D%3D") and seen[1].endswith("serviceKey=ab%2Bc%2Fd%3D%3D")


# ---- 기획서 5장 '테스트 시나리오' 표와 같은 값 (표를 바꾸면 여기도 바꾼다) ----
def _tool(name):
    import server as S
    t = getattr(S, name)
    return getattr(t, "fn", t)


def test_doc_scenarios_match_proposal_table():
    r = _tool("gym_refund")(fee=600000, contract="period", start_date="2026-09-01",
                            end_date="2027-08-31", cancel_date="2026-11-29", offered_refund=300000,
                            deductions=[{"name": "카드 수수료", "amount": 18000},
                                        {"name": "정상가 차액", "amount": 120000}])
    assert r["계산"]["기준환급액"] == 392055 and r["계산"]["확인코드"] == "e9013052b45a"
    assert r["검증"]["차액"] == 92055 and r["검증"]["기준에없는공제합계"] == 138000

    r = _tool("gym_refund")(fee=752400, contract="count", total=20, used=5)
    assert r["계산"]["기준환급액"] == 489060 and r["계산"]["확인코드"] == "8552341d3b5f"

    r = _tool("academy_refund")(monthly_fee=200000, sessions_total=12, sessions_elapsed=3)
    assert r["계산"]["기준환급액"] == 133333 and r["계산"]["확인코드"] == "5a769b5fe838"

    r = _tool("wedding_cancel")(total_cost=10000000, deposit=1000000, wedding_date="2027-03-20",
                                cancel_date="2027-02-26")
    assert r["계산"]["위약금"] == 4000000 and r["계산"]["정산"]["추가로낼금액"] == 3000000
    assert r["계산"]["확인코드"] == "72b4e116b1cc"

    r = _tool("lodging_cancel")(total_fee=300000, checkin_date="2027-08-04", cancel_date="2027-07-28")
    assert r["계산"]["적용구분"] == "성수기 주중" and r["계산"]["기준환급액"] == 270000
    assert r["계산"]["확인코드"] == "65a0be02d706"

    r = _tool("travel_cancel")(tour_price=7560000, depart_date="2027-01-20", cancel_date="2027-01-08")
    assert r["계산"]["위약금"] == 1134000 and r["계산"]["확인코드"] == "8c0bba4b0e42"

    r = _tool("dining_refund")(total_amount=200000, deposit=80000, shop_type="reservation_based",
                               hours_before=3)
    assert r["계산"]["기준환급액"] == 40000 and r["계산"]["확인코드"] == "5295d00a32c9"

    r = _tool("owner_noshow_notice")(shop_name="OO식당", total_amount=200000,
                                     shop_type="reservation_based")
    assert r["예약보증금한도"] == 80000 and r["확인코드"] == "570f52f8e3a6"

    r = _tool("prepay_safety")(amount=1200000, method="card_installment", installment_months=6,
                               sector="gym", contract_months=12)
    assert r["할부항변권대상"] is True and len(r["가게에물어볼것"]) == 5
    assert r["확인코드"] == "a6477c7905ee"

    r = _tool("prepay_safety")(amount=1200000, method="card_installment", installment_months=6,
                               sector="gym", closed=True, installments_paid=2,
                               notified_date="2026-12-01")
    assert r["거절가능금액"] == 800000 and r["달력일정"][0]["날짜"] == "2026-12-10"
    assert r["확인코드"] == "951f9b26b4ae"

    r = _tool("gym_refund")(fee=0)
    assert "오류" in r and "계산" not in r

    # 12번: 예식장 사정으로 해제(19일 전 통보) → 계약금 환급 + 총비용의 70% 배상
    r = _tool("wedding_cancel")(total_cost=10000000, deposit=1000000, wedding_date="2027-03-20",
                                cancel_date="2027-03-01", fault="business", shop_name="OO웨딩홀")
    assert r["계산"]["배상액"] == 7000000 and r["계산"]["기준환급액"] == 8000000
    assert r["계산"]["확인코드"] == "196653644fe1" and "배상" in r["요청문구"]


# ---- 2026-11-28 공정위 보도참고자료(신·구 대비표) 원문 대조로 추가한 규칙 ----
@pytest.mark.parametrize("days,rate", [(200, 0), (150, 0), (149, 10), (60, 10), (59, 20), (30, 20),
                                       (29, 70), (10, 70), (9, 70), (1, 70), (0, 70)])
def test_wedding_business_fault_bands(days, rate):
    from engine import wedding_cancel as wc
    wd = date(2027, 5, 23)
    r = wc(10_000_000, 1_000_000, wd.isoformat(), (wd - timedelta(days=days)).isoformat(), fault="business")
    assert r["구분"] == "사업자 사정" and r["배상비율"] == rate
    assert r["배상액"] == 10_000_000 * rate // 100
    assert r["기준환급액"] == 1_000_000 + r["배상액"]


def test_wedding_fault_value_checked():
    from engine import wedding_cancel as wc
    with pytest.raises(RuleError):
        wc(10_000_000, 1_000_000, "2027-05-23", "2027-05-01", fault="venue")


def test_dining_deposit_above_cap_counts_only_up_to_cap():
    # 총 10만 원, 일반음식점 한도 20% = 2만 원. 보증금 5만 원을 냈고 30분 전에 취소.
    # 인정되는 보증금 2만 원의 25% = 5천 원 환급 + 한도를 넘은 3만 원 그대로 반환 = 3만 5천 원
    r = dining_refund(100_000, 50_000, "general", hours_before=0.5)
    assert r["기준환급액"] == 35_000 and r["가게가가질수있는금액"] == 15_000
    # 노쇼여도 가게가 가질 수 있는 돈은 한도(2만 원)까지
    r = dining_refund(100_000, 50_000, "general", no_show=True)
    assert r["기준환급액"] == 30_000 and r["가게가가질수있는금액"] == 20_000
    # 한도 안의 보증금은 그대로 비율 적용
    r = dining_refund(200_000, 80_000, "reservation_based", hours_before=24)
    assert r["기준환급액"] == 80_000
    r = dining_refund(200_000, 80_000, "reservation_based", hours_before=23.5)
    assert r["기준환급액"] == 40_000
    r = dining_refund(200_000, 80_000, "reservation_based", hours_before=1)
    assert r["기준환급액"] == 40_000
    r = dining_refund(200_000, 80_000, "reservation_based", hours_before=0.9)
    assert r["기준환급액"] == 20_000
    # 예약기반음식점이라도 미리 알리지 않았으면 일반음식점 기준(한도 20%, 1시간 전까지 전액)
    r = dining_refund(200_000, 80_000, "reservation_based", hours_before=3, notified=False)
    assert r["적용유형"] == "일반음식점" and r["기준환급액"] == 80_000


def test_travel_unavoidable_reason_has_no_penalty():
    from engine import travel_cancel as tc
    r = tc(7_560_000, 7_560_000, "2027-01-20", "2027-01-08", unavoidable=True)
    assert r["위약금"] == 0 and r["정산"]["돌려받을금액"] == 7_560_000
    assert any("여행경보" in n for n in r["주의"])
    r = tc(7_560_000, 7_560_000, "2027-01-20", "2027-01-08")
    assert r["위약금"] == 1_134_000 and any("여행경보" in n for n in r["주의"])


def test_dining_hours_int_and_float_same_code():
    a = dining_refund(200_000, 80_000, "reservation_based", hours_before=3)
    b = dining_refund(200_000, 80_000, "reservation_based", hours_before=3.0)
    assert a["확인코드"] == b["확인코드"] and a["시점"] == "이용 3시간 전 취소"
    c = dining_refund(200_000, 80_000, "reservation_based", hours_before=0.5)
    assert c["시점"] == "이용 0.5시간 전 취소"


def test_server_rejects_unknown_wedding_fault():
    r = _tool("wedding_cancel")(total_cost=1000000, deposit=0, wedding_date="2027-01-01",
                                cancel_date="2026-12-01", fault="venue")
    assert "오류" in r


def test_business_status_time_is_kst_even_on_utc_server():
    from datetime import datetime, timezone, timedelta
    from engine.prepay import business_status
    utc = datetime(2026, 12, 4, 12, 56, tzinfo=timezone.utc)
    r = business_status("1234567890", "k", fetch=lambda u, b: {"data": [{"b_stt": "계속사업자"}]},
                        now=utc.astimezone(timezone(timedelta(hours=9))))
    assert r["조회시각"] == "2026-12-04 21:56 (KST)"
    live = business_status("1234567890", "")          # 키 없음: 실제 현재 시각, 한국 시간 표기
    assert live["조회시각"].endswith("(KST)")


def test_business_status_retries_and_reports_reason_without_key():
    import urllib.error
    from engine.prepay import business_status
    calls = []

    def flaky(url, body):
        calls.append(url)
        if len(calls) < 2:
            raise urllib.error.URLError("temporary failure for SECRETKEY")
        return {"data": [{"b_stt": "계속사업자"}]}
    ok = business_status("1234567890", "SECRETKEY", fetch=flaky, backoff=0)
    assert ok["조회됨"] and len(calls) == 2

    def down(url, body):
        raise urllib.error.HTTPError(url, 503, "Service Unavailable", None, None)
    bad = business_status("1234567890", "SECRETKEY", fetch=down, backoff=0)
    assert not bad["조회됨"] and bad["시도횟수"] == 3 and "503" in bad["실패사유"]
    assert "SECRETKEY" not in str(bad)
