#!/usr/bin/env python3
"""명령줄 도구. 표준 라이브러리만 쓴다.

  python lawcalc.py list                         등록된 규칙과 검증 상태
  python lawcalc.py describe <규칙>               입력 형식
  python lawcalc.py calc <규칙> 이름=값 ... [--as-of YYYY-MM-DD]
  python lawcalc.py cases                        손계산 검증 사례 전부 실행
"""
import argparse
import json
import os
import sys

import engine  # noqa: F401  (규칙 등록)
from engine import RuleError, core

HERE = os.path.dirname(os.path.abspath(__file__))


def _value(text: str):
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return text


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="한국 법령 계산 엔진")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    d = sub.add_parser("describe"); d.add_argument("rule"); d.add_argument("--as-of", default=None)
    c = sub.add_parser("calc"); c.add_argument("rule"); c.add_argument("inputs", nargs="*"); c.add_argument("--as-of", default=None)
    k = sub.add_parser("cases"); k.add_argument("--dir", default=os.path.join(HERE, "cases"))
    a = p.parse_args(argv)
    show = lambda o: print(json.dumps(o, ensure_ascii=False, indent=2, default=str))  # noqa: E731
    try:
        if a.cmd == "list":
            for r in core.list_rules():
                print(f"{r['id']:36} {r['검증']:14} 시행일 {r['시행일']:10} {r['이름']}")
        elif a.cmd == "describe":
            show(core.describe(a.rule, a.as_of))
        elif a.cmd == "calc":
            bad = [x for x in a.inputs if "=" not in x]
            if bad:
                raise RuleError(f"입력은 이름=값 꼴이어야 합니다: {bad}")
            show(core.calculate(a.rule, {x.split('=', 1)[0]: _value(x.split('=', 1)[1]) for x in a.inputs}, a.as_of))
        elif a.cmd == "cases":
            r = core.run_cases(a.dir)
            print(f"통과 {r['통과']}건, 실패 {len(r['실패'])}건, 규칙 {len(r['규칙별_사례수'])}개")
            for f in r["실패"]:
                print("실패:", f)
            lacking = [x for x in core.unverified_rules(a.dir) if not x.startswith("test.")]
            if lacking:
                print("검증 사례가 3건 미만인 규칙:", lacking)
            return 1 if r["실패"] or lacking else 0
    except RuleError as e:
        print("계산하지 않았습니다:", e, file=sys.stderr)
        return 2
    except TypeError as e:
        print("입력 이름이 규칙과 맞지 않습니다:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
