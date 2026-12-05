"""교차 검증: 고시·법령 표를 그대로 옮긴 '단순 계산기'(오라클)와 엔진 결과를 무작위 입력으로 비교한다.
오라클은 엔진 코드를 쓰지 않고 표만 보고 따로 짰다. 무작위 시드는 고정(재실행하면 같은 입력)."""
import random, sys, os, json, time
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import gym_refund, academy_refund, wedding_cancel, lodging_cancel, travel_cancel, dining_refund

rng = random.Random(20261128)
N = 10000
res = {}

def run(name, gen, check):
    ok = bad = 0; fails = []
    for _ in range(N):
        args = gen()
        try:
            good = check(args)
        except Exception as e:
            good = False; args = (args, repr(e))
        if good: ok += 1
        else:
            bad += 1
            if len(fails) < 3: fails.append(str(args)[:200])
    res[name] = {"케이스": N, "일치": ok, "불일치": bad, "예": fails}

# 체육시설: 이용료 - 이용료*경과/전체 - 이용료/10 (원 미만 버림, 음수면 0)
def g_gym():
    fee = rng.randint(1, 3_000_000); total = rng.randint(1, 400); used = rng.randint(0, total)
    return fee, total, used, rng.choice(["consumer", "business"])
def c_gym(a):
    fee, total, used, fault = a
    r = gym_refund(fee, "count", total=total, used=used, fault=fault)
    use = fee * used // total if True else 0
    pen = fee // 10
    # 엔진은 항목별로 원 미만 버림 후 합산 → 오라클도 동일 규칙
    exp = fee - use - pen if fault == "consumer" else fee - use + pen
    return r["기준환급액"] == max(exp, 0)

# 예식(소비자/사업자)
W_C = [(150, 999, 0), (60, 149, 10), (30, 59, 20), (10, 29, 40), (1, 9, 50), (0, 0, 70)]
W_B = [(150, 999, 0), (60, 149, 10), (30, 59, 20), (0, 29, 70)]
def g_wed():
    return rng.randint(1, 50_000_000), rng.randint(0, 5_000_000), rng.randint(0, 400), rng.choice(["consumer", "business"])
def c_wed(a):
    cost, dep, d, fault = a
    wd = date(2027, 6, 1)
    r = wedding_cancel(cost, dep, wd.isoformat(), (wd - timedelta(days=d)).isoformat(), fault=fault)
    t = W_C if fault == "consumer" else W_B
    rate = next(p for lo, hi, p in t if lo <= d <= hi)
    amt = cost * rate // 100
    if fault == "consumer":
        return r["위약금"] == amt and r["정산"]["돌려받을금액"] == max(dep - amt, 0) and r["정산"]["추가로낼금액"] == max(amt - dep, 0)
    return r["배상액"] == amt and r["기준환급액"] == dep + amt

# 국외여행
T = [(30, 999, 0), (20, 29, 10), (10, 19, 15), (8, 9, 20), (1, 7, 30), (0, 0, 50)]
def g_tr():
    return rng.randint(1, 20_000_000), rng.randint(0, 120)
def c_tr(a):
    p, d = a; dep = date(2027, 3, 1)
    r = travel_cancel(p, p, dep.isoformat(), (dep - timedelta(days=d)).isoformat())
    rate = next(x for lo, hi, x in T if lo <= d <= hi)
    return r["위약금"] == p * rate // 100

# 숙박(소비자, 성수기/비수기 × 주중/주말)
PEAK = {"wd": [(10, 999, 0), (7, 9, 10), (5, 6, 30), (3, 4, 50), (0, 2, 80)],
        "we": [(10, 999, 0), (7, 9, 20), (5, 6, 40), (3, 4, 60), (0, 2, 90)]}
OFF = {"wd": [(2, 999, 0), (1, 1, 10), (0, 0, 20)], "we": [(2, 999, 0), (1, 1, 20), (0, 0, 30)]}
def is_peak(d):
    md = (d.month, d.day)
    return (7, 15) <= md <= (8, 24) or md >= (12, 20) or md <= (2, 20)
# 공휴일(월력요항 기준, 엔진 표와 따로 적음): 주말 판정 = 금·토 숙박 또는 다음 날이 공휴일
HOL = {(2026, 12, 25), (2027, 1, 1), (2027, 2, 6), (2027, 2, 7), (2027, 2, 8), (2027, 2, 9), (2027, 3, 1),
       (2027, 5, 1), (2027, 5, 3), (2027, 5, 5), (2027, 5, 13), (2027, 6, 6), (2027, 7, 17), (2027, 7, 19),
       (2027, 8, 15), (2027, 8, 16), (2027, 9, 14), (2027, 9, 15), (2027, 9, 16), (2027, 10, 3), (2027, 10, 4),
       (2027, 10, 9), (2027, 10, 11), (2027, 12, 25), (2027, 12, 27), (2028, 1, 1)}
def g_lo():
    ci = date(2026, 12, 6) + timedelta(days=rng.randint(0, 390))
    return rng.randint(1, 2_000_000), ci, rng.randint(0, 30)
def c_lo(a):
    fee, ci, d = a
    r = lodging_cancel(fee, ci.isoformat(), (ci - timedelta(days=d)).isoformat())
    nxt = ci + timedelta(days=1)
    we = ci.weekday() in (4, 5) or (nxt.year, nxt.month, nxt.day) in HOL
    tab = (PEAK if is_peak(ci) else OFF)["we" if we else "wd"]
    rate = next(x for lo, hi, x in tab if lo <= d <= hi)
    return r["기준환급액"] == fee - fee * rate // 100

# 음식점(한도 초과분 반환 포함)
def g_di():
    total = rng.randint(1000, 2_000_000)
    return total, rng.randint(0, total), rng.choice(["general", "reservation_based"]), rng.choice([None, round(rng.uniform(0, 72), 2)])
def c_di(a):
    total, dep, typ, h = a
    r = dining_refund(total, dep, typ, hours_before=h, no_show=h is None)
    cap = total * (20 if typ == "general" else 40) // 100
    cnt = min(dep, cap); ex = dep - cnt
    if h is None: rate = 0
    elif typ == "general": rate = 100 if h >= 1 else 25
    else: rate = 100 if h >= 24 else (50 if h >= 1 else 25)
    return r["기준환급액"] == cnt * rate // 100 + ex

# 학원(1개월 이내, 시작 후)
def g_ac():
    fee = rng.randint(1, 2_000_000); tot = rng.randint(1, 40); el = rng.randint(1, tot)
    return fee, tot, el
def c_ac(a):
    fee, tot, el = a
    r = academy_refund(fee, sessions_total=tot, sessions_elapsed=el)
    if 3 * el < tot: exp = fee * 2 // 3
    elif 2 * el < tot: exp = fee // 2
    else: exp = 0
    return r["기준환급액"] == exp

t0 = time.perf_counter()
run("체육시설(헬스장·PT)", g_gym, c_gym)
run("예식장(소비자·예식장 사정)", g_wed, c_wed)
run("국외여행", g_tr, c_tr)
run("숙박", g_lo, c_lo)
run("음식점 예약", g_di, c_di)
run("학원", g_ac, c_ac)
res["_소요초"] = round(time.perf_counter() - t0, 2)
print(json.dumps(res, ensure_ascii=False, indent=1))
