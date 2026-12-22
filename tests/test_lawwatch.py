import json

import pytest

import engine  # noqa: F401
from engine import core, lawwatch
from tools import law_watch

SRC = lawwatch.load_sources()


def current():
    return [{"이름": s["이름"], "시행일": s["대조한_시행일"], "번호": ""} for s in SRC]


def test_every_registered_rule_has_a_source():
    assert {r for s in SRC for r in s["규칙"]} == {r["id"] for r in core.list_rules() if r["id"].startswith("kr.")}


def test_same_versions_report_no_change():
    r = lawwatch.compare(SRC, current())
    assert not r["재확인"] and not r["조회_안_됨"] and len(r["그대로"]) == len(SRC)


def test_missing_source_is_never_reported_as_unchanged():
    r = lawwatch.compare(SRC, current()[1:])
    assert r["조회_안_됨"] == [SRC[0]["이름"]] and SRC[0]["이름"] not in r["그대로"]


# 실제로 있었던 개정 3건을, 개정 전에 대조를 마친 상태로 되돌려 본다(시행일은 docs/rules_sources.md 기록).
@pytest.mark.parametrize("name,before,after,rule", [
    ("체육시설의 설치·이용에 관한 법률 시행령", "2024-08-27", "2024-08-28", "kr.consumer.gym.refund"),
    ("소비자분쟁해결기준", "2025-12-17", "2025-12-18", "kr.consumer.lodging.cancel"),
    ("최저임금 고시", "2026-01-01", "2027-01-01", "kr.labor.minimum_wage.check"),
])
def test_replay_of_real_amendments(name, before, after, rule):
    src = [dict(s, 대조한_시행일=before) for s in SRC if lawwatch.key(s["이름"]) == lawwatch.key(name)]
    r = lawwatch.compare(src, [{"이름": name, "시행일": after, "번호": ""}])
    assert rule in r["재확인"][0]["규칙"] and r["재확인"][0]["새_판"][0]["시행일"] == after


def test_warning_only_from_the_new_effective_date(tmp_path, monkeypatch):
    v = current() + [{"이름": "근로기준법", "시행일": "2027-06-01", "번호": ""}]
    f = tmp_path / "recheck.json"
    f.write_text(json.dumps(lawwatch.compare(SRC, v), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(core, "warnings_for", lambda rid, d: lawwatch.warnings_for(rid, d, f))
    args = ("kr.labor.dismissal_notice.pay", {"daily_ordinary_wage": 80000})
    before, after = core.calculate(*args, "2027-05-31"), core.calculate(*args, "2027-06-01")
    assert "재확인_필요" not in before and "2027-06-01" in after["재확인_필요"][0]
    assert before["해고예고수당"] == after["해고예고수당"] and before["확인코드"] == after["확인코드"]
    assert "재확인_필요" not in core.calculate("kr.consumer.gym.refund", {"fee": 1000, "total": 10}, "2027-06-01")


def test_api_parsing_and_unknown_shape():
    doc = {"LawSearch": {"law": {"법령명한글": "근로기준법", "시행일자": "20270601", "공포번호": "1"}}}
    assert law_watch.parse("law", doc) == [{"이름": "근로기준법", "시행일": "2027-06-01", "번호": "1"}]
    assert law_watch.parse("law", {"다른꼴": {}}) == []
