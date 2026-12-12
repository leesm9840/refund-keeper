"""환불 지킴이 — 공통 도구.

원칙
- 계산은 전부 정수(원)와 분수(Fraction)로 한다. 부동소수점을 쓰지 않는다.
- 같은 입력이면 항상 같은 결과가 나온다. 결과마다 확인 코드(result_hash)를 붙인다.
- 원 미만은 버린다(법령·고시에 끝수 처리 규정이 없어 엔진 규칙으로 정함).
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta
from fractions import Fraction

ENGINE_VERSION = "0.1.2"
RULESET_ID = "KR-2025-12-18"  # 소비자분쟁해결기준 고시 제2025-14호 시행일 기준

SOURCES = {
    "gym_decree": {
        "구분": "법령",
        "이름": "체육시설의 설치·이용에 관한 법률 시행령 [별표 3의2] 이용료의 반환기준",
        "기준일": "2024-08-27 개정",
        "효력": "법정 기준",
        "검증": "법령 원문(국가법령정보센터 별표 파일) 대조",
    },
    "academy_decree": {
        "구분": "법령",
        "이름": "학원의 설립·운영 및 과외교습에 관한 법률 시행령 [별표 4] 교습비등 반환기준, 제18조제3항",
        "기준일": "현행",
        "효력": "법정 기준",
        "검증": "교육청 게시 별표 대조",
    },
    "kftc_wedding": {
        "구분": "고시",
        "이름": "소비자분쟁해결기준(공정거래위원회고시 제2025-14호) 별표Ⅱ 예식업",
        "기준일": "2025-12-18 시행",
        "효력": "합의·권고 기준(당사자 사이에 별도 약정이 없을 때)",
        "검증": "공정위 보도참고자료(2025-12-18) 신·구 대비표 원문 대조(2026-11-28)",
    },
    "kftc_lodging": {
        "구분": "고시",
        "이름": "소비자분쟁해결기준(공정거래위원회고시 제2025-14호) 별표Ⅱ 숙박업",
        "기준일": "2025-12-18 시행",
        "효력": "합의·권고 기준(당사자 사이에 별도 약정이 없을 때)",
        "검증": "구간표는 고시 발췌본·소비자원 보도자료 붙임 교차 확인, 천재지변 비고는 공정위 신·구 대비표 원문 대조(2026-11-28)",
    },
    "kftc_dining": {
        "구분": "고시",
        "이름": "소비자분쟁해결기준(공정거래위원회고시 제2025-14호) 별표Ⅱ 외식서비스업",
        "기준일": "2025-12-18 시행",
        "효력": "합의·권고 기준(사업자가 미리 고지한 경우에 적용)",
        "검증": "공정위 보도참고자료(2025-12-18) 신·구 대비표 원문 대조(2026-11-28)",
    },
}

DISCLAIMER = (
    "이 결과는 공개된 법령·고시 기준을 그대로 계산한 것입니다. 법률 자문이 아니며, "
    "계약서에 더 유리한 약정이 있으면 그 약정이 우선할 수 있습니다."
)


class RuleError(ValueError):
    """입력이 기준을 적용할 수 없는 값일 때."""


def won(x) -> int:
    """원 미만 버림."""
    f = Fraction(x)
    return f.numerator // f.denominator


def fmt(n: int) -> str:
    return f"{n:,}원"


def parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if not isinstance(v, str) or not v.strip():
        raise RuleError("날짜가 비어 있습니다. 예: 2027-05-23")
    s = v.strip().replace(".", "-").replace("/", "-").rstrip("-")
    try:
        y, m, d = [int(p) for p in s.split("-")[:3]]
        return date(y, m, d)
    except Exception as e:  # noqa: BLE001
        raise RuleError(f"날짜 형식을 읽을 수 없습니다: {v!r} (예: 2027-05-23)") from e


def parse_datetime(v) -> datetime:
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    if not isinstance(v, str) or not v.strip():
        raise RuleError("일시가 비어 있습니다. 예: 2027-05-23 18:00")
    s = v.strip().replace("T", " ").replace(".", "-").replace("/", "-")
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    raise RuleError(f"일시 형식을 읽을 수 없습니다: {v!r} (예: 2027-05-23 18:00)")


def positive_int(name: str, v) -> int:
    try:
        n = int(v)
    except Exception as e:  # noqa: BLE001
        raise RuleError(f"{name}: 숫자로 입력해 주세요(입력값 {v!r}).") from e
    if n <= 0:
        raise RuleError(f"{name}: 0보다 큰 숫자여야 합니다(입력값 {n}).")
    return n


def nonneg_int(name: str, v) -> int:
    try:
        n = int(v)
    except Exception as e:  # noqa: BLE001
        raise RuleError(f"{name}: 숫자로 입력해 주세요(입력값 {v!r}).") from e
    if n < 0:
        raise RuleError(f"{name}: 0 이상의 숫자여야 합니다(입력값 {n}).")
    return n


def _canon(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, Fraction):
        return f"{o.numerator}/{o.denominator}"
    raise TypeError(type(o))


def result_hash(payload: dict) -> str:
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=_canon)
    return hashlib.sha256((ENGINE_VERSION + "|" + RULESET_ID + "|" + body).encode()).hexdigest()[:12]


def finish(result: dict, ruleset: str | None = None) -> dict:
    """공통 꼬리표(기준 묶음, 안내문, 확인 코드)를 붙인다. ruleset을 주면 그 이름을 기준 묶음으로 적는다."""
    result["기준묶음"] = ruleset or RULESET_ID
    result["엔진버전"] = ENGINE_VERSION
    result["안내"] = DISCLAIMER
    result["확인코드"] = result_hash({k: v for k, v in result.items() if k != "확인코드"})
    return result


def add_days(d: date, n: int) -> date:
    return d + timedelta(days=n)
