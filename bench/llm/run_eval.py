"""LLM에게 한국 법령 계산 질문을 묻고 채점한다. 표준 라이브러리만 쓴다.

모델은 OpenAI 호환 채팅 API로 부른다(Groq, Gemini의 OpenAI 호환 주소, OpenAI 등).
키는 환경 변수로만 받는다. 코드나 결과 파일에 키를 적지 않는다.
  LLM_BASE_URL  예) https://api.groq.com/openai/v1
  LLM_API_KEY   (본인이 터미널에서 직접 넣는다)
  LLM_MODEL     예) llama-3.3-70b-versatile

  python bench/llm/run_eval.py --limit 5          # 다섯 문항만 시험
  python bench/llm/run_eval.py                    # 전체
  python bench/llm/run_eval.py --fake engine      # 채점기 점검: 엔진 답을 그대로 내는 가짜 모델(100%가 나와야 함)
  python bench/llm/run_eval.py --fake zero        # 채점기 점검: 늘 0을 답하는 가짜 모델

  python bench/llm/run_eval.py --engine          # 조건 B: 모델 + 계산 엔진 도구(엔진은 이 컴퓨터에서 실행)
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEM = ("당신은 한국 소비자·노동 법령에 밝은 상담원입니다. 질문의 날짜 기준으로 적용되는 법령·고시에 따라 계산하세요. "
          "마지막 줄에 '정답: ' 뒤에 답만 적으세요. 금액은 숫자와 '원'(예: 정답: 12,345원), 일수는 숫자와 '일', 예/아니오 질문은 '예' 또는 '아니오'.")


def _post(body: dict):
    """채팅 API 한 번 호출. 성공하면 message dict, 실패하면 '[호출 실패 ...]' 문자열."""
    base, key = os.environ.get("LLM_BASE_URL", ""), os.environ.get("LLM_API_KEY", "")
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}",
                                          # 기본값 'Python-urllib'는 Groq(Cloudflare)가 403으로 막는다
                                          "User-Agent": "refund-keeper-llm-eval/1.0"})
    for attempt in range(10):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310
                return json.loads(r.read().decode())["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            # 상태 코드와 서버 메시지 앞부분만 남긴다(키는 응답에 들어 있지 않다)
            msg = e.read().decode("utf-8", "replace")[:300].replace("\n", " ")
            if e.code in (400, 401, 403, 404) or attempt == 9:
                return f"[호출 실패: HTTP {e.code} {msg}]"
            # 429(사용량 한도)는 서버가 알려 준 시간만큼 기다렸다 다시 묻는다
            m = re.search(r"try again in ([\d.]+)(ms|s|m)", msg)
            wait = float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60}[m.group(2)] if m else 10 * (attempt + 1)
            print(f"    (한도 대기 {wait + 1:.0f}초)")
            time.sleep(min(wait + 1, 600))
        except Exception as e:  # noqa: BLE001
            if attempt == 9:
                return f"[호출 실패: {type(e).__name__} {e}]"
            time.sleep(5 * (attempt + 1))
    return "[호출 실패: 재시도 초과]"


RULE_MODULE = {"kr.consumer.bus.ticket_refund": "transport", "kr.consumer.travel.cancel": "travel",
               "kr.consumer.wedding.cancel": "wedding", "kr.consumer.lodging.cancel": "lodging",
               "kr.consumer.gym.refund": "gym", "kr.education.academy.refund": "academy",
               "kr.consumer.dining.refund": "dining", "kr.labor.annual_leave.days": "labor",
               "kr.labor.dismissal_notice.pay": "labor", "kr.labor.minimum_wage.check": "labor",
               "kr.consumer.installment.defense": "prepay"}


def rule_card(rule_id: str) -> str:
    """조건 C: 그 문항에 맞는 규칙 요약(엔진 모듈 첫머리 설명)을 그대로 준다. 계산은 모델이 한다."""
    import ast
    root = os.path.dirname(os.path.dirname(HERE))
    src = open(os.path.join(root, "engine", RULE_MODULE[rule_id] + ".py"), encoding="utf-8").read()
    return ast.get_docstring(ast.parse(src)) or ""


def ask(question: str, with_engine: bool = False, card: str = ""):
    """답 텍스트와 도구 호출 기록을 돌려준다. card가 있으면 조건 C(규칙 요약 제공)."""
    if not all(os.environ.get(k) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")):
        sys.exit("LLM_BASE_URL, LLM_API_KEY, LLM_MODEL 환경 변수를 먼저 넣어 주세요.")
    model = os.environ["LLM_MODEL"]
    if not with_engine:
        system = SYSTEM + ("\n\n이 질문에 적용되는 기준의 요약입니다. 이 기준에 따라 직접 계산하세요.\n" + card if card else "")
        msg = _post({"model": model, "temperature": 0,
                     "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}]})
        if isinstance(msg, str):
            return msg, []
        # 추론 모델이 생각만 하고 본문을 비워 보내는 경우가 있다(gpt-oss-20b). 오답이 아니라 실패로 남겨 --resume 때 다시 묻는다.
        return (msg.get("content") or "").strip() or "[호출 실패: 빈 응답]", []
    from tools_b import SYSTEM_B, SYSTEM_B2, TOOLS, run_tool
    sysb = SYSTEM_B2 if os.environ.get("LLM_PROMPT") == "b2" else SYSTEM_B
    msgs = [{"role": "system", "content": sysb}, {"role": "user", "content": question}]
    calls = []
    for _ in range(5):
        msg = _post({"model": model, "temperature": 0, "messages": msgs, "tools": TOOLS, "tool_choice": "auto"})
        if isinstance(msg, str):
            return msg, calls
        tcs = msg.get("tool_calls") or []
        if not tcs:
            return (msg.get("content") or "").strip() or "[호출 실패: 빈 응답]", calls
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tcs})
        for tc in tcs:
            out = run_tool(tc["function"].get("arguments", "{}"))
            calls.append({"args": tc["function"].get("arguments", ""), "result": out[:400]})
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": out})
    return "[도구 호출 5회 초과]", calls


def list_models():
    base, key = os.environ.get("LLM_BASE_URL", ""), os.environ.get("LLM_API_KEY", "")
    if not (base and key):
        sys.exit("LLM_BASE_URL, LLM_API_KEY 환경 변수를 먼저 넣어 주세요.")
    req = urllib.request.Request(base.rstrip("/") + "/models",
                                 headers={"Authorization": f"Bearer {key}", "User-Agent": "refund-keeper-llm-eval/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
            data = json.loads(r.read().decode()).get("data", [])
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
    for m in sorted(d.get("id", "") for d in data):
        print(m)


def parse(text: str, typ: str):
    if text.startswith("[호출 실패"):
        return None
    line = text
    m = re.findall(r"정답\s*[:：]\s*(.+)", text)
    if m:
        line = m[-1]
    if typ == "bool":
        if re.search(r"아니|않|미달이 아|X|no", line, re.I):
            return False
        if re.search(r"예|네|맞|yes|미달", line, re.I):
            return True
        return None
    nums = re.findall(r"\d[\d,]*", line)
    if not nums:
        return None
    v = nums[0].replace(",", "")
    if typ == "won" and re.search(r"(\d[\d,]*)\s*만\s*원", line) and not re.search(r"\d,\d{3}", line):
        v = str(int(re.search(r"(\d[\d,]*)\s*만", line).group(1).replace(",", "")) * 10000)
    return int(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--fake", choices=["engine", "zero"], default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--questions", default="questions.jsonl", help="질문 파일(bench/llm 안). 숙박 명시판: questions_lodging_explicit.jsonl")
    ap.add_argument("--engine", action="store_true", help="조건 B: 모델이 계산 엔진을 도구로 쓴다")
    ap.add_argument("--rulecard", action="store_true", help="조건 C: 그 문항의 규칙 요약을 주고 모델이 직접 계산한다")
    ap.add_argument("--resume", action="store_true", help="이전 결과 파일에서 호출에 실패한 문항만 다시 묻는다")
    ap.add_argument("--models", action="store_true", help="이 키로 쓸 수 있는 모델 이름만 보여 준다")
    a = ap.parse_args()
    if a.models:
        list_models()
        return
    qs = [json.loads(x) for x in open(os.path.join(HERE, a.questions), encoding="utf-8")]
    if a.limit:
        qs = qs[:a.limit]
    name = a.fake and f"fake-{a.fake}" or os.environ.get("LLM_MODEL", "model")
    if a.engine:
        name += "+engine"
        if os.environ.get("LLM_PROMPT") == "b2":
            name += "+b2"
    if a.rulecard:
        name += "+rulecard"
    if a.questions != "questions.jsonl":
        name += "+" + a.questions.replace(".jsonl", "").replace("questions_", "")
    out = a.out or os.path.join(HERE, "results", f"{re.sub(r'[^A-Za-z0-9._-]', '_', name)}.jsonl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    done = {}
    if a.resume and os.path.exists(out):
        for x in open(out, encoding="utf-8"):
            r = json.loads(x)
            if r["answer_text"].strip() and not r["answer_text"].startswith("[호출 실패"):
                done[r["id"]] = r
        print(f"이전 결과 {len(done)}문항은 그대로 두고 나머지만 묻습니다.")
    rows = []
    for i, q in enumerate(qs, 1):
        if q["id"] in done:
            rows.append(done[q["id"]])
            continue
        calls = []
        if a.fake == "engine":
            g = q["gold"]
            text = "정답: " + ("예" if g is True else "아니오" if g is False else f"{g:,}" + ("일" if q["answer_type"] == "days" else "원"))
        elif a.fake == "zero":
            text = "정답: 0원"
        else:
            text, calls = ask(q["question"], a.engine, rule_card(q["rule"]) if a.rulecard else "")
            time.sleep(float(os.environ.get("LLM_SLEEP", "3")))
        got = parse(text, q["answer_type"])
        rows.append({**q, "model": name, "answer_text": text, "tool_calls": calls, "condition": ("B2" if os.environ.get("LLM_PROMPT") == "b2" else "B") if a.engine else ("C" if a.rulecard else "A"), "parsed": got, "correct": got == q["gold"]})
        save(out, rows + [d for k, d in done.items() if k not in {r["id"] for r in rows}])  # 중간에 멈춰도 남도록
        print(f"[{i}/{len(qs)}] {'O' if got == q['gold'] else 'X'} {q['id']} 정답={q['gold']} 답={got}")
        if text.startswith("[호출 실패"):
            print("   ", text[:240])
    save(out, rows)
    summary(rows, name)
    print("결과 파일:", out)


def save(path, rows):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def summary(rows, name):
    def rate(rs):
        return f"{sum(r['correct'] for r in rs)}/{len(rs)} ({100 * sum(r['correct'] for r in rs) / max(1, len(rs)):.1f}%)"
    print(f"\n== {name} ==")
    print("전체:", rate(rows), "| 답을 못 읽음:", sum(r["parsed"] is None for r in rows))
    print("해마다 바뀌는 규칙:", rate([r for r in rows if r["temporal"]]), "| 그 밖:", rate([r for r in rows if not r["temporal"]]))
    for rid in sorted({r["rule"] for r in rows}):
        print(f"  {rid}: {rate([r for r in rows if r['rule'] == rid])}")


sys.path.insert(0, HERE)

if __name__ == "__main__":
    main()
