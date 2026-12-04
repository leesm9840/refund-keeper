"""업체가 제시한 환불액·공제 항목·약관 문구 점검.

- check_offer : 기준 환급액과 업체 제시액의 차이를 계산하고, 업체가 뺀 항목을 규칙표로 분류한다.
- check_clauses : 계약서·안내문 문구에서 분쟁이 잦은 조건을 찾아 표시한다.

분류 규칙은 고정된 표(정규식)다. 표에 없는 문구는 '확인 필요'로만 돌려주고 판단하지 않는다.
분쟁이 잦은 조건 목록은 서울시가 헬스장 계약 전 확인하라고 안내한 예시를 따랐다.
"""
from __future__ import annotations

import re

from .common import RuleError, finish, fmt, nonneg_int

# (정규식, 판정, 이유)
DEDUCTION_RULES = [
    (r"카드\s*(취소)?\s*수수료|결제\s*수수료|PG\s*수수료", "기준에 없음",
     "카드 수수료는 반환기준의 공제 항목이 아닙니다."),
    (r"부가세|부가가치세|VAT|세금", "기준에 없음",
     "부가세를 따로 빼는 것은 반환기준에 없습니다. 이용료는 결제한 총 금액 그대로 계산합니다."),
    (r"정상가|정가|할인\s*(전|회수|차액|반환)|이벤트\s*(가|할인)\s*(차액|회수)", "기준에 없음",
     "이용분은 실제 결제한 금액으로 계산합니다. 정상가로 다시 계산하는 방식은 기준에 없습니다."),
    (r"사은품|프로틴|운동복|수건|락커|라커|증정", "기준에 없음",
     "무료로 준다고 한 사은품·부가서비스 값을 빼는 것은 기준에 없습니다."),
    (r"OT|오티|인바디|체형\s*분석|체성분", "기준에 없음",
     "OT·인바디 비용을 따로 빼는 것은 기준에 없습니다."),
    (r"정지|홀딩|휴회|연기", "기준에 없음",
     "이용을 멈춘 기간의 이용료를 빼는 것은 기준에 없습니다."),
    (r"가입비|입회비|입회금|등록비", "기준에 없음",
     "가입비·입회금은 이용료에 포함해 함께 계산합니다. 통째로 떼는 방식은 기준에 없습니다."),
    (r"서비스\s*기간|무료\s*(기간|개월)|추가\s*(기간|개월)", "기준에 없음",
     "무료로 더해 준 기간을 계약 기간에서 빼 일할 금액을 높이는 방식은 기준에 없습니다."),
    (r"행정|처리비|수수료", "기준에 없음",
     "처리 수수료는 반환기준의 공제 항목이 아닙니다. 위약금(이용료의 1/10) 안에 포함된 것으로 봅니다."),
    (r"위약금|해지\s*수수료|해약금", "위약금", ""),
    (r"이용(료|분|일수|금액)|사용(료|분)|수강료|수업료|진행분|PT\s*\d*\s*회", "이용분", ""),
]

CLAUSE_RULES = [
    (r"환불\s*(이\s*)?(불가|안\s*됨|되지\s*않|없)|환불\s*X", "환불 불가 조항",
     "계속 이용하는 계약은 중도 해지와 환불이 가능합니다. 특가·이벤트 상품도 같습니다."),
    (r"위약금[^0-9]{0,12}(1[1-9]|[2-9]\d|100)\s*%", "10%를 넘는 위약금",
     "체육시설 이용료 반환기준의 위약금은 이용료의 1/10입니다."),
    (r"정상가|정가\s*기준|할인\s*전\s*(금액|가격)", "정상가 기준 공제",
     "이용분은 실제 결제 금액으로 계산합니다."),
    (r"카드\s*(취소)?\s*수수료", "카드 수수료 추가 공제",
     "카드 수수료는 공제 항목이 아닙니다."),
    (r"(하루|1\s*일)[^.\n]{0,15}(한\s*달|1\s*개월)[^.\n]{0,10}(간주|공제|차감)|1\s*개월\s*미만[^.\n]{0,10}1\s*개월", "하루만 이용해도 한 달로 계산",
     "이용분은 경과 일수(횟수)만큼만 계산합니다."),
    (r"(정지|홀딩)[^.\n]{0,15}(이용료|공제|차감)", "정지 기간 이용료 공제",
     "이용을 멈춘 기간의 이용료를 빼는 조건은 분쟁이 잦습니다."),
    (r"(사은품|OT|인바디|프로틴)[^.\n]{0,15}(공제|차감|비용)", "사은품·OT 비용 공제",
     "무료 제공 항목의 값을 빼는 조건은 분쟁이 잦습니다."),
    (r"\d+\s*일\s*(경과|지나)[^.\n]{0,15}(자동\s*차감|1\s*회\s*차감)", "기간 경과 시 PT 자동 차감",
     "이용하지 않은 횟수를 자동으로 줄이는 조건은 분쟁이 잦습니다."),
    (r"양도\s*(불가|금지)", "양도 불가 조항", "양도를 막는 조항은 불공정 약관으로 다툴 여지가 있습니다."),
]


def _classify(name: str):
    for pat, verdict, reason in DEDUCTION_RULES:
        if re.search(pat, name, flags=re.I):
            return verdict, reason
    return "확인 필요", "규칙표에 없는 항목입니다. 계약서의 근거 조항을 업체에 요청하세요."


def check_offer(standard: dict, offered_refund, deductions=None) -> dict:
    """standard: gym_refund 등 계산 결과. deductions: [{'name': '카드수수료', 'amount': 5250}, ...]"""
    if "기준환급액" not in standard:
        raise RuleError("기준 계산 결과에 '기준환급액'이 없습니다.")
    offered = nonneg_int("업체 제시 환불액", offered_refund)
    std = standard["기준환급액"]
    diff = std - offered

    allowed = {"이용분": 0, "위약금": 0}
    for it in standard.get("공제내역", []):
        if it["항목"].startswith("이용분"):
            allowed["이용분"] = it["금액"]
        if it["항목"].startswith("위약금"):
            allowed["위약금"] = abs(it["금액"])

    rows, over_total = [], 0
    for d in deductions or []:
        name = str(d.get("name", "")).strip()
        amt = nonneg_int(f"공제 금액({name})", d.get("amount", 0))
        verdict, reason = _classify(name)
        over = 0
        if verdict in allowed:
            cap = allowed[verdict]
            if amt > cap:
                over = amt - cap
                reason = f"기준 금액은 {fmt(cap)}입니다. {fmt(over)} 더 뺐습니다."
                verdict = f"{verdict} 과다"
            else:
                reason = f"기준 금액 {fmt(cap)} 이내입니다."
                verdict = f"{verdict} 인정"
        elif verdict == "기준에 없음":
            over = amt
        over_total += over
        rows.append({"항목": name, "금액": amt, "판정": verdict, "이유": reason, "더뺀금액": over})

    if diff > 0:
        verdict = "기준보다 적게 제시"
        summary = f"기준 환급액은 {fmt(std)}인데 업체는 {fmt(offered)}을 제시했습니다. {fmt(diff)} 부족합니다."
    elif diff == 0:
        verdict = "기준과 같음"
        summary = f"업체 제시액 {fmt(offered)}은 기준 환급액과 같습니다."
    else:
        verdict = "기준보다 많이 제시"
        summary = f"업체 제시액 {fmt(offered)}이 기준 환급액 {fmt(std)}보다 {fmt(-diff)} 많습니다."

    return finish({
        "업종": standard.get("업종"),
        "기준환급액": std,
        "업체제시액": offered,
        "차액": diff,
        "판정": verdict,
        "요약": summary,
        "공제항목점검": rows,
        "기준에없는공제합계": over_total,
        "기준확인코드": standard.get("확인코드"),
        "근거": standard.get("근거", []),
        "주의": ["항목 분류는 고정된 규칙표로 합니다. '확인 필요'는 판단하지 않은 항목입니다.",
                "업체에는 계산 근거를 문자·이메일처럼 기록이 남는 방법으로 요청하세요."],
    })


def check_clauses(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise RuleError("점검할 약관·안내 문구를 넣어 주세요.")
    found = []
    for pat, label, reason in CLAUSE_RULES:
        m = re.search(pat, text, flags=re.I)
        if m:
            s, e = max(m.start() - 15, 0), min(m.end() + 15, len(text))
            found.append({"조건": label, "찾은문구": text[s:e].replace("\n", " ").strip(), "설명": reason})
    return finish({
        "점검문장수": len([x for x in re.split(r"[.\n]", text) if x.strip()]),
        "찾은조건": found,
        "찾은개수": len(found),
        "주의": ["정해진 표현만 찾습니다. 찾지 못했다고 해서 문제가 없다는 뜻은 아닙니다.",
                "분쟁이 잦은 조건 목록은 서울시의 헬스장 계약 전 확인 안내를 따랐습니다."],
    })
