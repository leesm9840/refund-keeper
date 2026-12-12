"""공통 틀 시험."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import engine  # noqa: E402,F401  (규칙 등록)
from engine import RuleError  # noqa: E402
from engine import core  # noqa: E402

CASES = os.path.join(ROOT, "cases")


def _dummy(amount, rate=10):
    return {"금액": amount * rate // 100}


def test_registered_gym_rule_matches_direct_call():
    direct = engine.gym_refund(1_000_000, "period", total=150, used=30)
    via = core.calculate("kr.consumer.gym.refund", {"fee": 1_000_000, "contract": "period", "total": 150, "used": 30})
    assert via["기준환급액"] == direct["기준환급액"] == 700_000
    assert via["확인코드"] == direct["확인코드"]
    assert via["규칙"]["검증"] == "원문 대조 완료"


def test_cases_all_pass():
    r = core.run_cases(CASES)
    assert r["실패"] == []
    assert r["통과"] >= 121
    assert len(r["규칙별_사례수"]) == 13


def test_versions_picked_by_date():
    src = [{"이름": "시험용 근거"}]
    core.register("test.rate", "시험 규칙(옛 판)", "시험", lambda amount: _dummy(amount, 10), src,
                  effective_from="2020-01-01", effective_to="2024-12-31", verified="미확인")
    core.register("test.rate", "시험 규칙(새 판)", "시험", lambda amount: _dummy(amount, 20), src,
                  effective_from="2025-01-01", verified="미확인")
    assert core.calculate("test.rate", {"amount": 1000}, "2023-06-01")["금액"] == 100
    assert core.calculate("test.rate", {"amount": 1000}, "2026-06-01")["금액"] == 200
    with pytest.raises(RuleError):
        core.calculate("test.rate", {"amount": 1000}, "2019-06-01")  # 그 시점 판이 없으면 계산하지 않는다


def test_overlap_and_missing_source_rejected():
    src = [{"이름": "시험용 근거"}]
    core.register("test.overlap", "가", "시험", _dummy, src, effective_from="2020-01-01", effective_to="2022-12-31")
    with pytest.raises(ValueError):
        core.register("test.overlap", "나", "시험", _dummy, src, effective_from="2022-06-01")
    with pytest.raises(ValueError):
        core.register("test.nosrc", "근거 없음", "시험", _dummy, [])


def test_describe_builds_schema():
    d = core.describe("kr.consumer.gym.refund")
    assert d["inputSchema"]["required"] == ["fee"]
    assert d["inputSchema"]["properties"]["contract"]["default"] == "period"


def test_gate_lists_rules_without_enough_cases():
    assert "kr.consumer.gym.refund" not in core.unverified_rules(CASES)


def test_all_rules_have_enough_cases():
    assert [r for r in core.unverified_rules(CASES) if not r.startswith("test.")] == []


def test_refuses_before_effective_date():
    args = {"total_cost": 10_000_000, "deposit": 1_000_000, "wedding_date": "2025-10-01", "cancel_date": "2025-06-01"}
    with pytest.raises(RuleError):
        core.calculate("kr.consumer.wedding.cancel", args, "2025-06-01")  # 고시 제2025-14호 시행 전


def test_server_rule_tools():
    import server as S
    tool = lambda n: getattr(getattr(S, n), "fn", getattr(S, n))  # noqa: E731
    ids = [r["id"] for r in tool("rule_list")()["규칙"]]
    assert "kr.consumer.gym.refund" in ids and "kr.consumer.travel.cancel" in ids
    r = tool("rule_calculate")("kr.consumer.gym.refund", {"fee": 1_000_000, "total": 150, "used": 30})
    assert r["기준환급액"] == 700_000 and r["규칙"]["검증"] == "원문 대조 완료"
    assert "오류" in tool("rule_calculate")("kr.consumer.wedding.cancel", {"total_cost": 1, "deposit": 0, "wedding_date": "2025-10-01", "cancel_date": "2025-06-01"}, "2025-06-01")
    assert "오류" in tool("rule_calculate")("kr.consumer.gym.refund", {"없는입력": 1})


def test_cli(capsys):
    import lawcalc
    assert lawcalc.main(["cases"]) == 0
    assert "통과" in capsys.readouterr().out
    assert lawcalc.main(["calc", "kr.labor.minimum_wage.check", "hourly_wage=10500", "--as-of", "2027-03-01"]) == 0
    assert '"미달": true' in capsys.readouterr().out
    assert lawcalc.main(["calc", "kr.labor.minimum_wage.check", "hourly_wage=10500", "--as-of", "2025-03-01"]) == 2


def test_gym_refuses_before_2024_08_28():
    with pytest.raises(RuleError):
        core.calculate("kr.consumer.gym.refund", {"fee": 600_000, "total": 180, "used": 60}, "2024-08-27")
    assert core.calculate("kr.consumer.gym.refund", {"fee": 600_000, "total": 180, "used": 60}, "2024-08-28")["기준환급액"] == 340_000


def test_business_status_time_budget():
    import time as _t
    from engine.prepay import business_status
    calls = []

    def slow_fail(url, payload):
        calls.append(1)
        _t.sleep(0.4)
        raise OSError("timeout")
    start = _t.monotonic()
    r = business_status("1234567890", "k", fetch=slow_fail, retries=3, backoff=0.7, budget=1.0)
    took = _t.monotonic() - start
    assert r["조회됨"] is False and took < 2.0
    assert r["시도횟수"] == len(calls) < 3  # 시간이 모자라 세 번을 다 시도하지 않는다


def test_severance_and_weekly_holiday_edges():
    from engine import core
    import pytest
    # 평균임금보다 통상임금이 크면 통상임금으로
    r = core.calculate("kr.labor.severance.pay", {"wages_3m": 6000000, "days_3m": 92, "service_days": 730, "daily_ordinary_wage": 80000})
    assert r["퇴직금"] == 4800000
    with pytest.raises(Exception):
        core.calculate("kr.labor.severance.pay", {"wages_3m": 1000000, "days_3m": 120, "service_days": 400})
    r = core.calculate("kr.labor.weekly_holiday.pay", {"hourly_wage": 10320, "weekly_hours": 14.5})
    assert r["주휴수당"] == 0
