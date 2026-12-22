"""법령 변경 감지: 규칙이 기대는 법령에 '대조한 판'보다 나중에 시행되는 판이 있는지 본다.

감지는 "다시 봐야 한다"까지만 말한다. 바뀐 판이 우리가 쓰는 조문을 건드렸는지는 사람이 원문을 보고 정한다.
그래서 계산을 막지 않고, 새 판의 시행일 이후를 기준일로 계산할 때 경고만 붙인다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
SOURCES_FILE = HERE / "law_sources.json"
RECHECK_FILE = HERE / "recheck.json"      # tools/law_watch.py --write 가 만든다. 없으면 아무 일도 하지 않는다.


def load_sources(path=SOURCES_FILE) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["근거"]


def key(name: str) -> str:
    """가운뎃점 종류와 띄어쓰기 차이를 없앤 이름."""
    return re.sub(r"[\s·ㆍ・‧]", "", name)


def compare(sources: list[dict], versions: list[dict]) -> dict:
    """versions: [{"이름", "시행일"(YYYY-MM-DD), "번호"}]. 조회에 안 잡힌 근거는 '이상 없음'으로 넘기지 않고 따로 알린다."""
    by_name: dict[str, list[dict]] = {}
    for v in versions:
        by_name.setdefault(key(v["이름"]), []).append(v)
    changed, missing, same = [], [], []
    for s in sources:
        found = by_name.get(key(s["이름"]))
        if not found:
            missing.append(s["이름"])
            continue
        newer = sorted((v for v in found if v["시행일"] > s["대조한_시행일"]), key=lambda v: v["시행일"])
        if newer:
            changed.append({"이름": s["이름"], "대조한_시행일": s["대조한_시행일"], "볼_곳": s["볼_곳"], "규칙": s["규칙"],
                            "새_판": [{"시행일": v["시행일"], "번호": v.get("번호", "")} for v in newer]})
        else:
            same.append(s["이름"])
    return {"재확인": changed, "조회_안_됨": missing, "그대로": same}


def warnings_for(rule_id: str, as_of: str, path=RECHECK_FILE) -> list[str]:
    path = Path(path)
    if not path.exists():
        return []
    out = []
    for c in json.loads(path.read_text(encoding="utf-8")).get("재확인", []):
        first = c["새_판"][0]["시행일"]
        if rule_id in c["규칙"] and as_of >= first:
            out.append(f"{c['이름']}에 {first} 시행된 새 판이 있습니다. 이 계산은 {c['대조한_시행일']} 시행 판까지 대조한 것이라 "
                       f"{c['볼_곳']}이(가) 바뀌었는지 원문을 확인해야 합니다.")
    return out
