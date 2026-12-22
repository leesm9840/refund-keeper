"""법령 계산 엔진 — 공통 틀(시제품).

목표: 업종마다 따로 짠 계산 함수를 하나의 등록부로 묶는다.
- 규칙(rule)마다 근거(조문·고시), 시행 기간, 검증 상태를 함께 적는다.
- 같은 규칙의 여러 시점 판(개정 전·후)을 두고, 기준일(as_of)로 고른다.
- 손으로 계산한 검증 사례를 자료 파일(JSON)로 두고, 한 번에 돌려 본다.
- 입력 형식을 함수에서 읽어 내어 도구 설명(JSON 스키마)을 만든다.
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

from .common import RuleError, parse_date
from .lawwatch import warnings_for

VERIFY_LEVELS = ("원문 대조 완료", "2차 자료 교차 확인", "미확인")


@dataclass(frozen=True)
class RuleVersion:
    """한 규칙의 한 시점 판."""
    rule_id: str
    title: str
    domain: str
    func: Callable[..., dict]
    sources: tuple            # 근거 목록(dict). common.SOURCES 항목을 그대로 쓴다.
    effective_from: date | None = None   # None = 시행일 미확인(원문 확인 필요)
    effective_to: date | None = None     # None = 현행
    verified: str = "미확인"
    notes: tuple = field(default_factory=tuple)

    def covers(self, d: date) -> bool:
        if self.effective_from and d < self.effective_from:
            return False
        if self.effective_to and d > self.effective_to:
            return False
        return True


_REGISTRY: dict[str, list[RuleVersion]] = {}


def register(rule_id: str, title: str, domain: str, func: Callable[..., dict], sources,
             effective_from=None, effective_to=None, verified: str = "미확인", notes=()) -> RuleVersion:
    if verified not in VERIFY_LEVELS:
        raise ValueError(f"verified는 {VERIFY_LEVELS} 중 하나여야 합니다.")
    if not sources:
        raise ValueError(f"{rule_id}: 근거 없는 규칙은 등록할 수 없습니다.")
    ef = parse_date(effective_from) if effective_from else None
    et = parse_date(effective_to) if effective_to else None
    if ef and et and et < ef:
        raise ValueError(f"{rule_id}: 종료일이 시행일보다 빠릅니다.")
    v = RuleVersion(rule_id, title, domain, func, tuple(sources), ef, et, verified, tuple(notes))
    for old in _REGISTRY.get(rule_id, []):
        lo1, hi1 = old.effective_from or date.min, old.effective_to or date.max
        lo2, hi2 = ef or date.min, et or date.max
        if lo1 <= hi2 and lo2 <= hi1:
            raise ValueError(f"{rule_id}: 시행 기간이 기존 판과 겹칩니다.")
    _REGISTRY.setdefault(rule_id, []).append(v)
    return v


def rule(rule_id: str, title: str, domain: str, sources, **kw):
    """등록용 꾸미개. 함수 자체는 바꾸지 않는다."""
    def deco(f):
        register(rule_id, title, domain, f, sources, **kw)
        return f
    return deco


def pick(rule_id: str, as_of=None) -> RuleVersion:
    versions = _REGISTRY.get(rule_id)
    if not versions:
        raise RuleError(f"등록되지 않은 규칙입니다: {rule_id}")
    d = parse_date(as_of) if as_of else date.today()
    for v in versions:
        if v.covers(d):
            return v
    raise RuleError(f"{rule_id}: {d.isoformat()} 시점에 적용할 판이 없습니다. 틀린 답을 내지 않기 위해 계산하지 않습니다.")


def calculate(rule_id: str, inputs: dict, as_of=None) -> dict:
    """규칙을 골라 계산한다. as_of는 '어느 시점의 법으로 계산할지'이다."""
    v = pick(rule_id, as_of)
    out = v.func(**inputs)
    out["규칙"] = {"id": v.rule_id, "이름": v.title, "검증": v.verified,
                  "시행일": v.effective_from.isoformat() if v.effective_from else "미확인",
                  "종료일": v.effective_to.isoformat() if v.effective_to else "현행"}
    stale = warnings_for(v.rule_id, (parse_date(as_of) if as_of else date.today()).isoformat())
    if stale:
        out["재확인_필요"] = stale
    return out


def list_rules() -> list[dict]:
    rows = []
    for rid in sorted(_REGISTRY):
        for v in _REGISTRY[rid]:
            rows.append({"id": rid, "이름": v.title, "분야": v.domain, "검증": v.verified,
                         "시행일": v.effective_from.isoformat() if v.effective_from else "미확인",
                         "근거": [s.get("이름", "") for s in v.sources]})
    return rows


_JSON_TYPES = {int: "integer", str: "string", bool: "boolean", float: "number"}


def describe(rule_id: str, as_of=None) -> dict:
    """함수 서명에서 입력 형식을 읽어 도구 설명을 만든다(MCP·CLI에서 그대로 쓸 수 있다)."""
    v = pick(rule_id, as_of)
    props, required = {}, []
    for name, p in inspect.signature(v.func).parameters.items():
        t = _JSON_TYPES.get(type(p.default)) if p.default not in (inspect._empty, None) else None
        props[name] = {"type": t} if t else {}
        if p.default is inspect._empty:
            required.append(name)
        else:
            props[name]["default"] = p.default
    return {"name": rule_id, "description": v.title,
            "inputSchema": {"type": "object", "properties": props, "required": required}}


def _dig(obj, path: str):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def run_cases(case_dir) -> dict:
    """검증 사례 파일을 모두 돌린다. 기대값은 사람이 손으로 계산한 값이어야 한다."""
    passed, failed, per_rule = 0, [], {}
    for path in sorted(Path(case_dir).glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        rid = doc["rule"]
        for c in doc["cases"]:
            per_rule[rid] = per_rule.get(rid, 0) + 1
            try:
                out = calculate(rid, c["입력"], c.get("기준일"))
                if "오류" in c:
                    failed.append((rid, c["이름"], "오류가 나야 하는데 계산됨"))
                    continue
                bad = [(k, _dig(out, k), want) for k, want in c["기대"].items() if _dig(out, k) != want]
                if bad:
                    failed.append((rid, c["이름"], bad))
                else:
                    passed += 1
            except RuleError as e:
                if "오류" in c:
                    passed += 1
                else:
                    failed.append((rid, c["이름"], f"RuleError: {e}"))
    return {"통과": passed, "실패": failed, "규칙별_사례수": per_rule}


def unverified_rules(case_dir, min_cases: int = 3) -> list[str]:
    """검증 사례가 모자란 규칙 목록. 기여 심사에서 문지기로 쓴다."""
    counts = run_cases(case_dir)["규칙별_사례수"]
    return [rid for rid in sorted(_REGISTRY) if counts.get(rid, 0) < min_cases]
