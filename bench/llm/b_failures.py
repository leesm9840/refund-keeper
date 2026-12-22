"""조건 B(엔진 도구) 오답을 원인별로 나눈다.

- 덮어씀: 마지막 도구 결과의 금액이 정답과 같은데 모델 답이 다르다(모델이 다시 계산).
- 입력 오류: 도구 결과 금액이 정답과 다르다(규칙·입력값을 잘못 골랐거나 지어 넣음).
- 도구 안 씀 / 못 읽음: 도구 호출이 없거나 답을 읽지 못함.
사용: python bench/llm/b_failures.py results/모델_engine.jsonl
"""
import json
import re
import sys

KEYS = ("기준환급액", "위약금", "배상액", "퇴직금", "주휴수당", "해고예고수당", "연차일수", "환급액", "반환액")


def tool_value(res: str):
    for k in KEYS:
        m = re.search(r'"%s": (-?\d+)' % k, res)
        if m:
            return int(m.group(1))
    return None


def classify(r):
    if r["correct"]:
        return None
    if r["parsed"] is None:
        return "못 읽음"
    if not r.get("tool_calls"):
        return "도구 안 씀"
    v = tool_value(r["tool_calls"][-1]["result"])
    if isinstance(r["gold"], bool) or v is None:
        return "판정 확인 필요"
    return "덮어씀" if v == r["gold"] else "입력 오류"


def main(path):
    rows = [json.loads(x) for x in open(path, encoding="utf-8")]
    cnt = {}
    for r in rows:
        c = classify(r)
        if c:
            cnt[c] = cnt.get(c, 0) + 1
            print(f"{c}\t{r['id']}\t정답={r['gold']}\t답={r['parsed']}")
    ok = sum(r["correct"] for r in rows)
    print(f"\n{ok}/{len(rows)} 정답, 오답 원인: {cnt}")


if __name__ == "__main__":
    main(sys.argv[1])
