"""선결제 안전 점검(계약 전)과 폐업 대응(돈을 못 받았을 때).

1) 할부항변권 대상 여부 — 할부거래에 관한 법률 제16조
   - 신용카드 할부, 할부가격 20만 원 이상, 3개월 이상 할부(2개월 이상에 걸쳐 3회 이상 분할)
   - 거절할 수 있는 금액은 '아직 내지 않은 나머지 할부금'
   - 카드사는 항변을 받은 날부터 7영업일 안에 서면으로 답해야 하고, 답이 없으면 받아들인 것으로 봄
2) 사업자가 표시·통지해야 하는 것
   - 체육시설업자: 1개월 이상 휴업·폐업 시 예정일 14일 전까지 이용자에게 통지(체육시설법, 2025. 4. 23. 시행)
   - 헬스장·요가·필라테스: 보증보험 등 피해보상 수단 가입 여부와 보장기관·기간·금액 표시
     (중요한 표시·광고사항 고시, 2025. 11. 12. 시행)
3) 사업자 상태 조회 — 국세청 사업자등록정보 상태조회 API(실시간, 조회 시각을 함께 돌려줌)

사업자 상태 조회만 실시간 값이다. 나머지는 입력이 같으면 결과가 같다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

from .common import RuleError, finish, fmt, nonneg_int, parse_date, positive_int

INSTALLMENT_MIN_AMOUNT = 200_000
INSTALLMENT_MIN_MONTHS = 3
CARD_REPLY_BUSINESS_DAYS = 7

SRC_INSTALLMENT = {"구분": "법령", "이름": "할부거래에 관한 법률 제16조(소비자의 항변권)", "기준일": "현행",
                   "효력": "법정 권리", "검증": "할부거래법 제16조·시행령 제11조 조문 대조(2026-11-28)"}
SRC_NOTICE = {"구분": "법령", "이름": "체육시설의 설치·이용에 관한 법률 제29조제3항(휴업·폐업 14일 전 통지)",
              "기준일": "2025-04-23 시행", "효력": "법정 의무", "검증": "시행령 과태료 별표와 공정위 발표 대조"}
SRC_DISPLAY = {"구분": "고시", "이름": "중요한 표시·광고사항 고시(헬스장·요가·필라테스 피해보상 수단 표시)",
               "기준일": "2025-11-12 시행", "효력": "사업자 표시 의무", "검증": "공정위 발표를 다룬 보도 대조"}

FITNESS = ("gym", "yoga", "pilates", "헬스장", "요가", "필라테스")


def add_business_days(d: date, n: int) -> date:
    """토·일만 건너뛴다. 공휴일은 반영하지 않는다."""
    cur = d
    while n > 0:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            n -= 1
    return cur


def _installment_ok(amount: int, method: str, months: int) -> tuple[bool, list[str]]:
    reasons = []
    if method != "card_installment":
        reasons.append("신용카드 할부 결제가 아닙니다.")
    if amount < INSTALLMENT_MIN_AMOUNT:
        reasons.append(f"결제 금액이 {fmt(INSTALLMENT_MIN_AMOUNT)} 미만입니다.")
    if months < INSTALLMENT_MIN_MONTHS:
        reasons.append(f"할부 기간이 {INSTALLMENT_MIN_MONTHS}개월 미만입니다.")
    return (not reasons), reasons


def prepay_check(amount, method: str = "card_lump", installment_months=0, sector: str = "gym",
                 contract_months=0) -> dict:
    """계약 전: 이 결제가 폐업에 대비되는지, 가게에 무엇을 물어봐야 하는지."""
    amount = positive_int("결제할 금액", amount)
    months = nonneg_int("할부 개월 수", installment_months)
    contract_months = nonneg_int("계약 기간(개월)", contract_months)
    if method not in ("card_installment", "card_lump", "cash", "transfer"):
        raise RuleError("method는 card_installment(카드 할부), card_lump(카드 일시불), cash(현금), transfer(계좌이체) 중 하나입니다.")
    ok, reasons = _installment_ok(amount, method, months)
    advice = []
    if ok:
        advice.append("가게가 문을 닫아도 아직 내지 않은 할부금은 카드사에 지급을 거절할 수 있는 결제입니다.")
    else:
        advice.append("이 결제는 폐업 시 카드사에 남은 대금 지급을 거절할 수 있는 조건에 맞지 않습니다: " + " ".join(reasons))
        if amount >= INSTALLMENT_MIN_AMOUNT:
            advice.append(f"{fmt(INSTALLMENT_MIN_AMOUNT)} 이상이므로 신용카드 {INSTALLMENT_MIN_MONTHS}개월 이상 할부로 바꾸면 조건에 맞습니다.")
        else:
            advice.append(f"{fmt(INSTALLMENT_MIN_AMOUNT)} 미만 결제는 할부로 해도 이 권리가 생기지 않습니다. 선결제 기간을 짧게 잡는 편이 안전합니다.")
    if method in ("cash", "transfer"):
        advice.append("현금·계좌이체는 폐업하면 돌려받을 수단이 가장 적습니다.")
    if contract_months >= 6:
        advice.append("계약 기간이 6개월 이상입니다. 기간이 길수록 폐업 때 못 돌려받는 금액이 커집니다.")

    ask, basis = [], [SRC_INSTALLMENT]
    if sector in FITNESS:
        ask += ["보증보험이나 안심결제 같은 피해보상 수단에 가입했는지, 가입했다면 보장기관·보장기간·보장금액",
                "요금표와 환불기준이 매장과 계약서에 적혀 있는지",
                "중도 해지 때 위약금이 이용료의 10%를 넘지 않는지"]
        basis.append(SRC_DISPLAY)
        if sector in ("gym", "헬스장"):
            ask.append("휴업·폐업할 때 14일 전에 알려 주는 연락 방법(문자·전화)")
            basis.append(SRC_NOTICE)
    ask.append("사업자등록번호(국세청에서 영업 상태를 조회할 수 있습니다)")

    return finish({
        "구분": "계약 전 선결제 안전 점검",
        "입력": {"결제금액": amount, "결제방법": method, "할부개월": months, "업종": sector,
                "계약개월": contract_months},
        "할부항변권대상": ok,
        "대상이아닌이유": reasons,
        "권고": advice,
        "가게에물어볼것": ask,
        "근거": basis,
        "주의": ["사업 목적으로 결제한 경우에는 이 권리가 적용되지 않습니다.",
                "보증보험 표시는 2025년 11월부터 의무이지만, 가입 자체가 의무인 것은 아닙니다."],
    })


def closure_help(amount, method: str = "card_installment", installment_months=0,
                 installments_paid=0, notified_date=None, sector: str = "gym") -> dict:
    """가게가 문을 닫았을 때: 남은 할부금 지급을 거절할 수 있는지와 할 일."""
    amount = positive_int("결제 금액", amount)
    months = nonneg_int("할부 개월 수", installment_months)
    paid_n = nonneg_int("이미 낸 할부 회차", installments_paid)
    if months and paid_n > months:
        raise RuleError("이미 낸 회차가 할부 개월 수보다 많습니다.")
    ok, reasons = _installment_ok(amount, method, months)
    remaining = 0
    if ok:
        per = amount // months
        remaining = amount - per * paid_n
    steps = []
    events = []
    if ok and remaining > 0:
        steps.append(f"카드사에 할부항변권을 서면(앱·홈페이지·내용증명)으로 신청합니다. 거절할 수 있는 금액은 아직 내지 않은 약 {fmt(remaining)}입니다.")
        steps.append("이미 낸 할부금은 이 권리로 돌려받을 수 없습니다. 그 부분은 피해구제 신청으로 다툽니다.")
        if notified_date:
            due = add_business_days(parse_date(notified_date), CARD_REPLY_BUSINESS_DAYS)
            events.append({"날짜": due.isoformat(), "제목": "카드사 할부항변 회신 기한(7영업일)",
                           "메모": "이날까지 서면 답이 없으면 지급 거절을 받아들인 것으로 봅니다. 공휴일이 끼면 더 늦어질 수 있습니다."})
    elif ok:
        steps.append("할부금을 이미 다 냈습니다. 남은 할부금이 없어 지급 거절로 막을 금액이 없습니다.")
    else:
        steps.append("할부항변권 조건에 맞지 않습니다: " + " ".join(reasons))
        if method.startswith("card"):
            steps.append("카드사에 이의 신청서를 서면으로 내 볼 수 있습니다. 받아들여질지는 카드사 판단입니다.")
    steps += ["계약서·영수증·폐업 안내문 사진·주고받은 메시지를 모읍니다.",
              "보증보험이나 안심결제에 가입한 가게였다면 보장기관에 보상을 청구합니다.",
              "1372 소비자상담센터에 상담을 신청하고, 한국소비자원 피해구제를 신청합니다."]
    basis = [SRC_INSTALLMENT]
    notes = ["남은 할부금은 균등 분할로 어림한 금액입니다. 정확한 금액은 카드사 청구 내역을 확인하세요."]
    if sector in ("gym", "헬스장"):
        steps.append("14일 전 통지를 받지 못했다면 시·군·구청 체육시설 담당 부서에 알릴 수 있습니다(통지 의무 위반은 과태료 대상).")
        basis.append(SRC_NOTICE)
    return finish({
        "구분": "폐업 대응",
        "입력": {"결제금액": amount, "결제방법": method, "할부개월": months, "낸회차": paid_n, "업종": sector},
        "할부항변권대상": ok,
        "거절가능금액": remaining,
        "할일": steps,
        "달력일정": events,
        "근거": basis,
        "주의": notes,
    })


# ---- 국세청 사업자 상태 조회(실시간) ----
def _safe_reason(e: Exception, secrets: tuple) -> str:
    """실패 원인을 짧게 남긴다. 서비스키가 섞이지 않게 지운다."""
    code = getattr(e, "code", None)
    msg = f"{type(e).__name__}" + (f" {code}" if code else "") + f": {getattr(e, 'reason', '') or e}"
    for sec in secrets:
        if sec:
            msg = msg.replace(sec, "***")
    return msg[:160]


NTS_URL = "https://api.odcloud.kr/api/nts-businessman/v1/status"


def _http_post(url: str, payload: dict, timeout: float = 8.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode())


def business_status(biz_no: str, service_key: str | None = None, fetch=None, now: datetime | None = None,
                    retries: int = 3, backoff: float = 0.7, budget: float = 6.0) -> dict:
    """사업자등록번호 10자리로 영업 상태를 조회한다. 실시간 값이라 조회 시각을 함께 돌려준다.

    budget: 재시도를 포함해 이 조회에 쓸 전체 시간(초). 2026-12-12 Be My Agent 모니터링에서
    prepay_safety의 응답 시간 p95가 10,372ms로 나와(다른 도구는 2~4ms) 상한을 두었다.
    시간이 모자라면 더 기다리지 않고 '조회 실패'로 돌려준다.
    """
    digits = re.sub(r"\D", "", str(biz_no or ""))
    if len(digits) != 10:
        raise RuleError("사업자등록번호는 숫자 10자리입니다.")
    key = service_key or os.environ.get("NTS_SERVICE_KEY", "")
    stamp = (now or datetime.now(KST)).strftime("%Y-%m-%d %H:%M") + " (KST)"
    masked = f"{digits[:3]}-{digits[3:5]}-*****"
    if not key:
        return {"구분": "사업자 상태 조회", "사업자번호": masked, "조회됨": False, "조회시각": stamp,
                "안내": "조회 키가 설정되지 않았습니다. 국세청 홈택스의 '사업자상태 조회'에서 직접 확인할 수 있습니다."}
    # 포털은 인코딩 키와 디코딩 키를 함께 준다. 어느 쪽을 넣어도 되게 한다.
    key = key.strip()
    enc = key if "%" in key else urllib.parse.quote(key, safe="")
    row, reason, tried = None, "", 0
    start = time.monotonic()
    for attempt in range(retries):
        left = budget - (time.monotonic() - start)
        if attempt and left <= 0.5:
            break
        tried += 1
        try:
            if fetch:
                data = fetch(f"{NTS_URL}?serviceKey={enc}", {"b_no": [digits]})
            else:
                data = _http_post(f"{NTS_URL}?serviceKey={enc}", {"b_no": [digits]}, timeout=max(0.5, min(8.0, left)))
            row = (data.get("data") or [{}])[0]
            break
        except Exception as e:  # noqa: BLE001
            reason = _safe_reason(e, (key, enc))
            if attempt + 1 < retries:
                time.sleep(min(backoff * (attempt + 1), max(0.0, budget - (time.monotonic() - start))))
    if row is None:
        return {"구분": "사업자 상태 조회", "사업자번호": masked, "조회됨": False, "조회시각": stamp,
                "시도횟수": tried, "실패사유": reason,
                "안내": "국세청 조회에 실패했습니다. 등록되지 않은 번호라는 뜻이 아닙니다. 잠시 뒤 다시 시도하거나 홈택스에서 확인하세요."}
    state = (row.get("b_stt") or "").strip()
    out = {"구분": "사업자 상태 조회", "사업자번호": masked, "조회됨": True, "조회시각": stamp,
           "영업상태": state or "국세청에 등록되지 않은 사업자등록번호",
           "과세유형": (row.get("tax_type") or "").strip(),
           "폐업일": (row.get("end_dt") or "").strip() or None,
           "출처": "국세청 사업자등록정보 진위확인 및 상태조회 서비스(공공데이터포털)"}
    if state == "계속사업자":
        out["해석"] = "조회 시각 기준으로 영업 중인 사업자입니다. 앞으로도 계속 영업한다는 보장은 아닙니다."
    elif state in ("휴업자", "폐업자"):
        out["해석"] = f"{state}로 조회됩니다. 선결제하지 마세요."
    else:
        out["해석"] = "번호를 다시 확인하세요. 새로 개업한 곳은 반영까지 1~2일 걸릴 수 있습니다."
    return out
