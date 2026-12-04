"""계산 결과를 사람이 쓸 문장으로 바꾼다(정해진 틀만 사용, 계산은 하지 않음)."""
from __future__ import annotations

from .common import RuleError, add_days, finish, fmt, parse_date


def _basis(result: dict) -> str:
    return "; ".join(f"{b['이름']}({b['기준일']})" for b in result.get("근거", []))


def request_message(result: dict, shop_name: str = "", my_name: str = "", reply_days: int = 7,
                    today=None) -> dict:
    """업체에 보낼 환불 요청 문구 초안. 계좌번호 같은 개인정보는 넣지 않는다."""
    if "기준환급액" not in result and "정산" not in result:
        raise RuleError("환급액이 들어 있는 계산 결과가 필요합니다.")
    if "배상액" in result:
        ask = (f"기준에 따라 돌려받을 금액은 계약금과 배상액 {fmt(result['배상액'])}을 더한 "
               f"{fmt(result['기준환급액'])}입니다.")
    elif "기준환급액" in result:
        ask = f"기준에 따른 환급액은 {fmt(result['기준환급액'])}입니다."
    else:
        s = result["정산"]
        ask = (f"기준에 따른 위약금은 {fmt(result['위약금'])}이며, 계약금과 상계하면 "
               + (f"{fmt(s['돌려받을금액'])}을 돌려받아야 합니다." if s["돌려받을금액"] or not s["추가로낼금액"]
                  else f"제가 추가로 낼 금액은 {fmt(s['추가로낼금액'])}입니다."))
    lines = [
        f"{shop_name or '담당자'}님께,",
        (f"{result.get('업종', '')} 계약 해제에 따른 환급과 배상을 요청드립니다." if "배상액" in result
         else f"{result.get('업종', '')} 계약의 해지(취소)와 환불을 요청드립니다."),
        ask,
        f"근거: {_basis(result)}",
    ]
    items = result.get("공제내역") or result.get("계산내역")
    if items:
        parts = [f"{it['항목']} {fmt(abs(it['금액']))}" for it in items]
        lines.append("계산 내역: " + ", ".join(parts))
    deadline = None
    if today:
        deadline = add_days(parse_date(today), int(reply_days)).isoformat()
        lines.append(f"{deadline}까지 환불 일정이나 다른 계산 근거를 문자로 알려 주시기 바랍니다.")
    else:
        lines.append(f"{int(reply_days)}일 안에 환불 일정이나 다른 계산 근거를 문자로 알려 주시기 바랍니다.")
    if my_name:
        lines.append(f"{my_name} 드림")
    events = []
    if deadline:
        events.append({"날짜": deadline, "제목": "환불 요청 회신 기한(내가 정한 날)",
                       "메모": "회신이 없으면 1372 소비자상담센터 상담 → 한국소비자원 피해구제 신청"})
    if result.get("반환기한"):
        events.append({"날짜": result["반환기한"], "제목": "학원 교습비 반환 법정 기한(사유 발생 5일 이내)",
                       "메모": "기한이 지나면 관할 교육지원청에 문의"})
    return finish({
        "요청문구": "\n".join(lines),
        "달력일정": events,
        "기준확인코드": result.get("확인코드"),
        "주의": ["계좌번호는 업체와 직접 주고받으세요. 이 문구에는 넣지 않았습니다.",
                "회신 기한은 법으로 정해진 날이 아니라 직접 정한 날입니다."],
    })


def short_summary(result: dict, limit: int = 200) -> dict:
    """카카오톡 '나와의 채팅'에 보낼 200자 이내 요약."""
    head = result.get("업종", "환불")
    if "기준환급액" in result:
        body = f"기준 환급액 {fmt(result['기준환급액'])}"
    elif "위약금" in result:
        body = f"위약금 {fmt(result['위약금'])}({result.get('위약금비율', 0)}%)"
    elif "달력일정" in result:
        body = "취소 기한 " + ", ".join(e["날짜"] for e in result["달력일정"][:3])
    else:
        body = result.get("요약", "")
    if result.get("차액"):
        body = f"기준 {fmt(result['기준환급액'])} / 업체 제시 {fmt(result['업체제시액'])} / 차액 {fmt(result['차액'])}"
    basis = result.get("근거", [{}])[0].get("구분", "")
    text = f"[환불 지킴이] {head} · {result.get('시점', '')}\n{body}\n근거: {basis} · 확인코드 {result.get('확인코드', '')}"
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return {"요약": text, "글자수": len(text)}


NEXT_STEPS = [
    {"순서": 1, "할일": "업체에 해지 의사와 환불 요청을 문자·이메일로 남긴다",
     "설명": "통보한 날짜가 계산 기준이 됩니다. 말로만 하면 증거가 약합니다."},
    {"순서": 2, "할일": "계약서·영수증·주고받은 메시지를 모아 둔다",
     "설명": "상담과 피해구제 신청에 그대로 쓰입니다."},
    {"순서": 3, "할일": "1372 소비자상담센터(국번 없이 1372) 또는 소비자24에 상담을 신청한다",
     "설명": "업체가 응하지 않거나 계산이 다를 때."},
    {"순서": 4, "할일": "한국소비자원에 피해구제를 신청한다",
     "설명": "합의가 안 되면 소비자분쟁조정위원회 조정으로 이어집니다."},
]


def next_steps(sector: str = "", installment: bool = False) -> dict:
    steps = [dict(s) for s in NEXT_STEPS]
    extra = []
    if installment:
        extra.append("할부로 결제했다면 카드사에 남은 할부금 지급을 거절하는 권리(항변권)를 쓸 수 있는지 카드사에 문의하세요.")
    if sector in ("academy", "학원"):
        extra.append("학원이 5일 안에 돌려주지 않으면 관할 교육지원청에 문의할 수 있습니다.")
    if sector in ("gym", "헬스장"):
        extra.append("체육시설업자가 반환기준을 지키지 않으면 시·군·구청 체육시설 담당 부서에 신고할 수 있습니다.")
    return finish({"순서": steps, "추가안내": extra,
                   "주의": ["이 순서는 일반적인 절차 안내입니다. 개별 사건의 결과를 보장하지 않습니다."]})
