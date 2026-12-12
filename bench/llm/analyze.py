"""결과 파일(results/*.jsonl)을 모아 표로 요약한다. 표준 라이브러리만 쓴다.

  python3 bench/llm/analyze.py            # 화면에 출력하고 results/summary.md로 저장

- 정답률 옆 괄호는 95% 신뢰구간(Wilson).
- '경계 문항'은 학원비에서 정확히 1/3·1/2이 지난 경우다. 법 문구("1/3 경과 전")를 어떻게 읽느냐에 따라
  정답이 달라질 수 있어, 빼고 계산한 값도 함께 낸다.
- 같은 모델의 조건 A(단독)와 B(엔진 도구)가 둘 다 있으면 McNemar 검정(정확 이항)으로 차이를 본다.
"""
import glob
import json
import math
import os
from collections import defaultdict
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)


def pct(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / max(n, 1):.1f}% ({100 * lo:.0f}–{100 * hi:.0f}%)"


def boundary_ids():
    ids = set()
    for x in open(os.path.join(HERE, "questions.jsonl"), encoding="utf-8"):
        q = json.loads(x)
        if q["rule"] != "kr.education.academy.refund":
            continue
        # 질문 문장에서 '총 N회인데 M회'를 읽는다
        import re
        m = re.search(r"총 (\d+)회인데 (\d+)회", q["question"])
        if m and Fraction(int(m.group(2)), int(m.group(1))) in (Fraction(1, 3), Fraction(1, 2)):
            ids.add(q["id"])
    return ids


FULL_KEYS = ("fee", "total_fee", "fare", "tour_price", "paid", "deposit", "monthly_fee", "total_cost")


def error_kind(r, inputs):
    """틀린 답의 유형. 손해 방향은 질문이 '받을 돈·일수'인지 '낼 돈'인지로 정한다."""
    if r["parsed"] is None:
        return "답을 읽을 수 없음"
    if r["answer_type"] == "bool":
        return "예/아니오 판정 반대"
    g, p = r["gold"], r["parsed"]
    pay = ("위약금" in r["question"].split("?")[0][-40:]) or ("추가로 더 내야" in r["question"])
    if p == 0 and g != 0:
        base = "0으로 답함"
    elif p in [inputs.get(k) for k in FULL_KEYS] and p != g:
        base = "낸 돈 전액으로 답함"
    else:
        base = "다른 금액·일수"
    harm = (p > g) if pay else (p < g)
    return base + (" · 이용자에게 불리" if harm else " · 이용자에게 유리")


def case_inputs():
    """질문의 case 이름 → 입력값."""
    import sys
    root = os.path.dirname(os.path.dirname(HERE))
    out = {}
    for f in glob.glob(os.path.join(root, "cases", "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        for c in d["cases"]:
            out[(d["rule"], c["이름"])] = c.get("입력", {})
    return out


def mcnemar_exact(b, c):
    """b: A만 맞음, c: B만 맞음. 양측 정확 이항 p값."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def failed(r):
    return not r["answer_text"].strip() or r["answer_text"].startswith("[호출 실패")


def load():
    runs = {}
    for f in sorted(glob.glob(os.path.join(RES, "*.jsonl"))):
        rows = [json.loads(x) for x in open(f, encoding="utf-8")]
        if len(rows) < 10 or rows[0].get("model", "").startswith("fake"):
            continue  # 시험용 5문항 실행·가짜 모델은 뺀다
        runs[os.path.basename(f)[:-6]] = rows
    return runs


def main():
    runs, bnd = load(), boundary_ids()
    out = ["# LLM 한국 법령 계산 실험 결과 요약", ""]
    out += ["| 실행 | 응답 | 전체 정답률 | 해마다 바뀌는 규칙 | 그 밖 | 경계 문항 제외 | 호출 실패 |", "|---|---|---|---|---|---|---|"]
    for name, rs in runs.items():
        ok = [r for r in rs if not failed(r)]
        t = [r for r in ok if r["temporal"]]
        nt = [r for r in ok if not r["temporal"]]
        nb = [r for r in ok if r["id"] not in bnd]
        out.append(f"| {name} | {len(ok)}/{len(rs)} | {pct(sum(r['correct'] for r in ok), len(ok))} | "
                   f"{pct(sum(r['correct'] for r in t), len(t))} | {pct(sum(r['correct'] for r in nt), len(nt))} | "
                   f"{pct(sum(r['correct'] for r in nb), len(nb))} | {len(rs) - len(ok)} |")
    rules = sorted({r["rule"] for rs in runs.values() for r in rs})
    out += ["", "## 규칙별 정답 수", "", "| 규칙 | " + " | ".join(runs) + " |", "|---" * (len(runs) + 1) + "|"]
    for rid in rules:
        cells = []
        for rs in runs.values():
            x = [r for r in rs if r["rule"] == rid and not failed(r)]
            cells.append(f"{sum(r['correct'] for r in x)}/{len(x)}")
        out.append(f"| {rid} | " + " | ".join(cells) + " |")
    # 틀린 답이 정답에서 얼마나 떨어졌나(금액 문항)
    out += ["", "## 틀린 금액 답의 크기", ""]
    for name, rs in runs.items():
        errs = sorted(abs(r["parsed"] - r["gold"]) / r["gold"] for r in rs
                      if not r["correct"] and r["answer_type"] == "won" and isinstance(r["parsed"], int) and r["gold"])
        if errs:
            out.append(f"- {name}: 틀린 금액 {len(errs)}건, 정답 대비 차이 중앙값 {100 * errs[len(errs) // 2]:.0f}%")
    # 오답 유형
    inp = case_inputs()
    out += ["", "## 오답 유형 (이용자에게 불리 = 받을 돈·일수를 적게, 낼 돈을 많게 말함)", ""]
    for name, rs in runs.items():
        kinds = defaultdict(int)
        for r in rs:
            if not failed(r) and not r["correct"]:
                kinds[error_kind(r, inp.get((r["rule"], r["case"]), {}))] += 1
        if kinds:
            harm = sum(v for k, v in kinds.items() if "불리" in k)
            out.append(f"- {name}: 오답 {sum(kinds.values())}건 중 이용자에게 불리 {harm}건 — "
                       + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])))
    # 조건 A·B 짝 비교
    # 결과 파일 이름에서 '+'는 '_'로 바뀐다(run_eval.py)
    pairs = [(n, n + suf) for n in runs for suf in ("_engine", "+engine") if n + suf in runs]
    if pairs:
        out += ["", "## 엔진 도구 유무 비교 (같은 문항 짝 비교)", ""]
        for a_name, b_name in pairs:
            A = {r["id"]: r for r in runs[a_name]}
            B = {r["id"]: r for r in runs[b_name]}
            ids = [i for i in A if i in B and not failed(A[i])
                   and not failed(B[i])]
            b = sum(A[i]["correct"] and not B[i]["correct"] for i in ids)
            c = sum(B[i]["correct"] and not A[i]["correct"] for i in ids)
            out.append(f"- {a_name}: 단독 {pct(sum(A[i]['correct'] for i in ids), len(ids))} → 엔진 {pct(sum(B[i]['correct'] for i in ids), len(ids))}. "
                       f"단독만 맞음 {b}, 엔진만 맞음 {c}, McNemar p = {mcnemar_exact(b, c):.2g}")
            bad = [i for i in ids if not B[i]["correct"]]
            if bad:
                out.append(f"  - 엔진을 붙이고도 틀린 문항 {len(bad)}개: " + ", ".join(bad[:12]))
    out += ["", f"경계 문항(학원비 정확히 1/3·1/2 경과): {', '.join(sorted(bnd)) or '없음'}"]
    text = "\n".join(out)
    print(text)
    with open(os.path.join(RES, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


if __name__ == "__main__":
    main()
