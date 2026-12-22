"""규칙이 기대는 법령에 새 판이 나왔는지 확인한다.

    python3 tools/law_watch.py --snapshot 파일.json      # 저장한 목록으로 점검(네트워크 없음)
    export LAW_OC=...                                    # 국가법령정보 공동활용(open.law.go.kr) 신청 때 정한 값. 본인이 입력
    python3 tools/law_watch.py [--write]                 # 조회해서 비교. --write면 engine/recheck.json 저장

끝값: 0 변화 없음, 1 재확인할 것이 있음, 2 조회하지 못한 근거가 있음.
주의: 응답 항목 이름은 공개 안내를 따른 것이고, 신청 전이라 실제 응답으로는 아직 확인하지 못했다.
      항목이 다르면 '조회 안 됨'(끝값 2)으로 나오고, '변화 없음'으로 넘어가지 않는다.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.lawwatch import RECHECK_FILE, compare, load_sources  # noqa: E402

API = "https://www.law.go.kr/DRF/lawSearch.do"
# 시행 예정인 판까지 보려고 법령은 '시행일 법령(eflaw)' 목록을 쓴다.
SHAPE = {"law": ("eflaw", "LawSearch", "law", "법령명한글", "공포번호"),
         "admrul": ("admrul", "AdmRulSearch", "admrul", "행정규칙명", "발령번호")}


def parse(kind: str, doc: dict) -> list[dict]:
    _, top, item, name, no = SHAPE[kind]
    rows = (doc.get(top) or {}).get(item) or []
    out = []
    for r in [rows] if isinstance(rows, dict) else rows:
        d = str(r.get("시행일자", "")).replace(".", "").replace("-", "").strip()
        if r.get(name) and len(d) == 8 and d.isdigit():
            out.append({"이름": r[name], "시행일": f"{d[:4]}-{d[4:6]}-{d[6:]}", "번호": str(r.get(no, ""))})
    return out


def fetch(sources: list[dict], oc: str) -> list[dict]:
    out = []
    for s in sources:
        q = urllib.parse.urlencode({"OC": oc, "target": SHAPE[s["종류"]][0], "type": "JSON", "query": s["이름"], "display": 100})
        try:
            with urllib.request.urlopen(f"{API}?{q}", timeout=30) as r:  # noqa: S310
                out += parse(s["종류"], json.loads(r.read().decode("utf-8")))
        except (OSError, ValueError) as e:  # 주소에 OC 값이 있으므로 오류 종류만 보인다
            print(f"조회 실패: {s['이름']} ({type(e).__name__})", file=sys.stderr)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshot")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    sources = load_sources()
    if a.snapshot:
        versions = json.loads(Path(a.snapshot).read_text(encoding="utf-8"))
    elif os.environ.get("LAW_OC"):
        versions = fetch(sources, os.environ["LAW_OC"])
    else:
        sys.exit("LAW_OC 환경 변수나 --snapshot 이 필요합니다.")
    res = compare(sources, versions)
    for c in res["재확인"]:
        print(f"재확인  {c['이름']} {c['볼_곳']}: 대조한 판 {c['대조한_시행일']} → 새 판 {', '.join(v['시행일'] for v in c['새_판'])}")
        print(f"        영향 규칙: {', '.join(c['규칙'])}")
    for n in res["조회_안_됨"]:
        print(f"조회 안 됨  {n} (직접 확인 필요)")
    print(f"그대로 {len(res['그대로'])}건, 재확인 {len(res['재확인'])}건, 조회 안 됨 {len(res['조회_안_됨'])}건")
    if a.write:
        RECHECK_FILE.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("저장:", RECHECK_FILE)
    return 2 if res["조회_안_됨"] else 1 if res["재확인"] else 0


if __name__ == "__main__":
    sys.exit(main())
