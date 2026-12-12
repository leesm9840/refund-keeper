import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bench", "llm"))
from run_eval import parse  # noqa: E402


def test_parse():
    assert parse("풀이...\n정답: 389,000원", "won") == 389000
    assert parse("정답: 38만 원", "won") == 380000
    assert parse("정답: 16일", "days") == 16
    assert parse("정답: 아니오", "bool") is False
    assert parse("정답: 예", "bool") is True
    assert parse("모르겠어요", "won") is None


def test_questions_and_fake_engine_full_score(tmp_path):
    subprocess.run([sys.executable, os.path.join(ROOT, "bench/llm/make_questions.py")], check=True, capture_output=True)
    qs = [json.loads(x) for x in open(os.path.join(ROOT, "bench/llm/questions.jsonl"), encoding="utf-8")]
    assert len(qs) >= 90 and sum(q["temporal"] for q in qs) >= 15
    out = tmp_path / "r.jsonl"
    subprocess.run([sys.executable, os.path.join(ROOT, "bench/llm/run_eval.py"), "--fake", "engine", "--out", str(out)], check=True, capture_output=True)
    rows = [json.loads(x) for x in open(out, encoding="utf-8")]
    assert all(r["correct"] for r in rows)
