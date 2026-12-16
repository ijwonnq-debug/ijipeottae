"""이집어때 스코어 1단계: '이 단지 이 평형은 얼마면 합리적인가'를 같은 평형 최근 중위가 + 반경 1km 주변 단지 + 연식·평형으로 계산한다.

사용: python 분석/이집어때점수.py 조회설정/지도_지역.json
산출: 결과/지도/score.js  (window.SCORE = {주소: {"84": 합리적 가격(만원), ...}}, window.SCORE_META = {...})

계산 방법 (설명 가능한 단순 통계, AI 호출 없음)
1. 최근 1년 실거래 평당가(로그)를 '거래 월 + 연식 구간 + 평형 구간 + 생활권'으로 설명하는 회귀식을 만든다.
2. 회귀식으로 설명 안 되는 나머지(입지 프리미엄)를 반경 1km 안 거래들의 평균으로 잡는다. 거래가 적으면 0 쪽으로 줄인다.
3. 주변 1km 식 값 = 가장 최근 달 기준 회귀식 값 + 입지 프리미엄.
4. 합리적 가격 = 같은 단지·같은 평형 최근 3개월 거래 n건의 중위가와 주변 1km 식 값을 n:1로 섞은 값(거래 없으면 식 값).
   점수 = 100 × 합리적 가격 ÷ 사려는 가격.
5. 층: 모든 거래 가격을 '중층이었다면' 가격으로 바꿔(÷ 층 구간 계수) 위 계산을 하고, 화면에서 사려는 층의 계수를 곱한다.
   층 구간 계수는 분석/층프리미엄.py가 만든 생활권 공통값(결과/층프리미엄/층프리미엄.json, 이 스크립트보다 먼저 실행). 최고층을 모르는 단지는 계수 1.
6. 동: 분석/동프리미엄.py(결과/동프리미엄/동프리미엄.json)에서 단지 평균과 DONG_MIN% 이상 차이 나는 동만 score.js에 싣는다.
   합리적 가격에는 섞지 않고(동 평균 ≈ 단지 평균), 화면에서 사용자가 그 동을 고를 때만 곱한다. 2% 미만 동은 2026 맞혀 보기에서 나아지지 않았다.
검증: 마지막 3개월 거래를 빼고 같은 방법으로 만든 뒤, 빠진 거래의 실제 가격과 비교한 오차를 SCORE_META에 남긴다.
"""
import json
import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, load_items  # noqa: E402
from 층프리미엄 import MIN_TOP, band  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RADIUS_KM = 1.0
SHRINK = 3        # 반경 안 거래(가중)가 이 정도 수면 입지 프리미엄을 절반만 믿는다
OWN_WEIGHT = 30   # 같은 단지 거래 1건 = 주변 단지 거래 30건. 검증에서 2배일 때 오차 11.8% → 30배 9.4%
HALF_LIFE = 1     # 개월. 검증 오차: 반감 없음 9.4% · 3개월 8.7% · 1개월 7.8%
MIN_MONTH_DEALS = 500
RECENT_MONTHS = 3  # 같은 단지·같은 평형의 최근 3개월 중위가가 점수의 중심(6개월이면 그사이 시세 변화로 오차 9.6%)
MODEL_K = 1        # 최근 거래 n건 중위가와 주변 1km 식을 n:1로 섞는다. 거래 1건뿐일 때 그 한 건에 휘둘리지 않게  # 기준 달은 거래가 이만큼 있는 가장 최근 달(막 시작된 달은 표본이 적어 흔들림)
HOLDOUT_MONTHS = 3
AGE_BINS = [0, 5, 10, 15, 20, 25, 30]           # 준공 후 햇수 구간 시작값
AREA_BINS = [0, 50, 60, 75, 90, 110, 135]       # 전용㎡ 구간 시작값. 같은 단지 안 평당가(84=100): 59㎡ 117 · 74㎡ 105 · 90~109㎡ 91 · 110~134㎡ 79 · 135㎡~ 65


def bin_of(v: float, bins: list) -> int:
    return max(i for i, b in enumerate(bins) if v >= b)


assert bin_of(84.9, AREA_BINS) == 3 and bin_of(0, AGE_BINS) == 0 and bin_of(42, AGE_BINS) == 6


def km(a: list, b: list) -> float:
    dy = (a[0] - b[0]) * 111.0
    dx = (a[1] - b[1]) * 111.0 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


assert 0.9 < km([37.15, 127.07], [37.159, 127.07]) < 1.1


def solve(A: list[list[float]], b: list[float]) -> list[float]:
    """가우스 소거(작은 연립방정식, 표준 라이브러리만)."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-12:
            raise ValueError(f"회귀식을 풀 수 없습니다(열 {c}에 자료 없음)")
        for r in range(n):
            if r != c and M[r][c]:
                f = M[r][c] / M[c][c]
                M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


assert [round(x, 6) for x in solve([[2, 1], [1, 3]], [3, 5])] == [0.8, 1.4]


def features(d: dict, levels: dict) -> list[int]:
    """이 거래가 켜는 열 번호(더미 변수). 각 범주의 첫 값은 기준이라 뺀다."""
    cols, off = [0], 1  # 0 = 절편
    for name in ("month", "age", "area", "group"):
        i = levels[name].index(d[name])
        if i:
            cols.append(off + i - 1)
        off += len(levels[name]) - 1
    return cols


def fit(deals: list[dict], levels: dict) -> list[float]:
    n = 1 + sum(len(v) - 1 for v in levels.values())
    A = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for d in deals:
        f = features(d, levels)
        for i in f:
            b[i] += d["y"]
            for j in f:
                A[i][j] += 1
    for i in range(n):
        A[i][i] += 1e-6  # 아주 작은 보정: 빈 칸이 있어도 풀리게
    return solve(A, b)


def predict(d: dict, levels: dict, beta: list[float]) -> float:
    return sum(beta[i] for i in features(d, levels))


def location(deals: list[dict], coords: dict, addrs) -> dict:
    """주소마다 반경 1km 거래들의 회귀 나머지 가중 평균(같은 단지 30배, 한 달 지날 때마다 절반), 거래가 적으면 0 쪽으로 줄임."""
    months = sorted({d["month"] for d in deals})
    age = {m: len(months) - 1 - i for i, m in enumerate(months)}
    stats: dict[str, list[float]] = {}
    for d in deals:
        w = 0.5 ** (age[d["month"]] / HALF_LIFE)
        s = stats.setdefault(d["addr"], [0.0, 0.0])
        s[0] += w * d["r"]
        s[1] += w
    out = {}
    for a in addrs:
        if a not in coords:
            continue
        s = n = 0.0
        for b, (rs, rn) in stats.items():
            if b in coords and km(coords[a], coords[b]) <= RADIUS_KM:
                w = OWN_WEIGHT if a == b else 1
                s, n = s + w * rs, n + w * rn
        out[a] = (s / (n + SHRINK), n)
    return out


def floor_info() -> tuple[dict, dict]:
    """({생활권: {구간: 계수}}, {주소: 최고층}). 층프리미엄.json이 없으면 층을 반영하지 않는다(계수 1)."""
    p = ROOT / "결과/층프리미엄/층프리미엄.json"
    if not p.exists():
        print("주의: 결과/층프리미엄/층프리미엄.json 없음 → 층 반영 없이 계산 (먼저 분석/층프리미엄.py 실행)")
        return {}, {}
    g = json.loads(p.read_text(encoding="utf-8"))["groups"]
    return ({k: {b: 1 + x["pct"] / 100 for b, x in v["bands"].items()} for k, v in g.items()},
            {a: t for v in g.values() for a, t in v["tops"].items()})


DONG_MIN = 2.0  # %. 이보다 작은 동 차이는 맞혀 보기에서 효과가 없어 화면에 내지 않는다


def notable_dongs() -> dict[str, dict[str, float]]:
    """{주소: {동: %}} — 단지 평균과 DONG_MIN% 이상 차이 나는 동만. 파일이 없으면 빈 dict."""
    p = ROOT / "결과/동프리미엄/동프리미엄.json"
    if not p.exists():
        return {}
    out: dict[str, dict[str, float]] = {}
    for g in json.loads(p.read_text(encoding="utf-8"))["groups"].values():
        for c in g["list"]:
            ds = {k: v["pct"] for k, v in c["dongs"].items() if abs(v["pct"]) >= DONG_MIN}
            if ds:
                out[c["address"]] = ds
    return out


def floor_factor(factors: dict, tops: dict, group: str, addr: str, floor: int) -> float:
    t = tops.get(addr, 0)
    if t < MIN_TOP or floor < 1:
        return 1.0
    return factors.get(group, {}).get(band(min(floor, t), t), 1.0)


assert floor_factor({"g": {"1층": 0.9}}, {"a": 15}, "g", "a", 1) == 0.9 and floor_factor({"g": {"1층": 0.9}}, {"a": 4}, "g", "a", 1) == 1.0


def load(cfg_path: Path, coords: dict) -> list[dict]:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    factors, tops = floor_info()
    deals = []
    for r in cfg["regions"]:
        for d in clean(load_items(ROOT / r["summary"]))[0]:
            area, by = float(d["excluUseAr"]), int(d["buildYear"] or 0)
            addr = f"{r['prefix']} {d['umdNm']} {d['jibun']}"
            if not by or addr not in coords:
                continue
            ff = floor_factor(factors, tops, r["group"], addr, int(d["floor"] or 0))
            price = int(d["dealAmount"].replace(",", "")) / ff  # 중층이었다면의 가격
            deals.append({"addr": addr, "group": r["group"], "area": bin_of(area, AREA_BINS), "areaInt": int(area),
                          "age": bin_of(max(0, int(d["dealYear"]) - by), AGE_BINS),
                          "month": f"{d['dealYear']}{d['dealMonth'].zfill(2)}", "price": price, "m2": area,
                          "y": math.log(price / (area / 3.3058))})
    return deals


def run(train: list[dict], months: list[str], coords: dict) -> tuple:
    levels = {"month": months, "age": list(range(len(AGE_BINS))), "area": list(range(len(AREA_BINS))),
              "group": sorted({d["group"] for d in train})}
    beta = fit(train, levels)
    for d in train:
        d["r"] = d["y"] - predict(d, levels, beta)
    return levels, beta


def fair(d: dict, levels: dict, beta: list[float], loc: dict, month: str) -> float:
    """이 거래 조건(단지·평형·연식)으로 month에 사면 합리적인 가격(만원)."""
    y = predict({**d, "month": month}, levels, beta) + loc[d["addr"]][0]
    return math.exp(y) * d["m2"] / 3.3058


def blend(d: dict, own: list[dict], model: float) -> tuple[float, int]:
    """같은 단지·같은 평형 최근 거래 중위가(면적 차이는 평당으로 보정)와 주변 1km 식 값을 거래 수:MODEL_K로 섞는다."""
    if not own:
        return model, 0
    med = statistics.median(x["price"] * d["m2"] / x["m2"] for x in own)
    return (len(own) * med + MODEL_K * model) / (len(own) + MODEL_K), len(own)


assert blend({"m2": 84}, [], 9e4) == (9e4, 0) and blend({"m2": 84}, [{"price": 10e4, "m2": 84}] * 3, 6e4) == (9e4, 3)


def own_recent(deals: list[dict], months: list[str]) -> dict:
    out: dict[tuple, list[dict]] = {}
    for d in deals:
        if d["month"] in months[-RECENT_MONTHS:]:
            out.setdefault((d["addr"], d["areaInt"]), []).append(d)
    return out


def main() -> None:
    coords = json.loads((ROOT / "결과/지도/coords.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
    deals = load(Path(sys.argv[1]), coords)
    months = sorted({d["month"] for d in deals})
    last = max(m for m in months if sum(d["month"] == m for d in deals) >= MIN_MONTH_DEALS)

    # 검증: 마지막 3개월을 빼고 만든 식으로 그 3개월 거래를 맞혀 본다
    cut = months[-HOLDOUT_MONTHS]
    train = [dict(d) for d in deals if d["month"] < cut]
    test = [d for d in deals if d["month"] >= cut]
    levels, beta = run(train, [m for m in months if m < cut], coords)
    loc = location(train, coords, {d["addr"] for d in test})
    own: dict[str, list[float]] = {}
    for d in train:
        own.setdefault(d["addr"], []).append(d["price"] / d["m2"])
    recent = own_recent(train, levels["month"])
    errs, errs_noloc, errs_own, errs_model, signed = [], [], [], [], []
    for d in test:
        if d["addr"] not in loc:
            continue
        # 시험 달 효과는 모르므로 학습 마지막 달 기준으로 맞힌다(보수적으로)
        m = fair(d, levels, beta, loc, levels["month"][-1])
        f = blend(d, recent.get((d["addr"], d["areaInt"]), []), m)[0]
        errs_model.append(abs(m / d["price"] - 1))
        errs.append(abs(f / d["price"] - 1))  # 중층 환산끼리 비교 = 실제 가격과 (합리적 가격 × 그 층 계수) 비교와 같다
        signed.append(f / d["price"] - 1)
        errs_noloc.append(abs(math.exp(predict({**d, "month": levels["month"][-1]}, levels, beta)) * d["m2"] / 3.3058 / d["price"] - 1))
        if d["addr"] in own:
            errs_own.append(abs(statistics.median(own[d["addr"]]) * d["m2"] / d["price"] - 1))
    check = {"testDeals": len(errs), "errMedian": round(statistics.median(errs) * 100, 1),
             "errNoLocation": round(statistics.median(errs_noloc) * 100, 1),
             "errOwnOnly": round(statistics.median(errs_own) * 100, 1),
             "errModelOnly": round(statistics.median(errs_model) * 100, 1),
             "within10": round(sum(e <= 0.10 for e in errs) / len(errs) * 100),
             "bias": round(statistics.median(signed) * 100, 1)}  # -면 시험 기간에 시장이 올라 낮게 맞힘
    assert check["errMedian"] < min(check["errNoLocation"], check["errOwnOnly"], check["errModelOnly"]), f"단순한 방법보다 낫지 않습니다: {check}"

    # 실제 점수: 1년 전체로 다시 만든다
    levels, beta = run(deals, months, coords)
    loc = location(deals, coords, {d["addr"] for d in deals})
    recent = own_recent(deals, months)
    score: dict[str, dict] = {}
    for d in deals:  # 단지·평형(전용㎡ 정수)마다 그 평형 평균 면적 기준 합리적 가격
        score.setdefault(d["addr"], {}).setdefault(str(d["areaInt"]), []).append(d)
    factors, tops = floor_info()
    dongs = notable_dongs()
    out = {}
    for addr, areas in score.items():
        out[addr] = {"areas": {}, "n": {}}
        for a, ds in areas.items():
            rep = {**ds[0], "m2": statistics.mean(x["m2"] for x in ds)}
            f, n = blend(rep, recent.get((addr, int(a)), []), fair(rep, levels, beta, loc, last))
            out[addr]["areas"][a] = round(f / 100) * 100  # 백만 원 단위
            out[addr]["n"][a] = n  # 최근 3개월 같은 평형 거래 수(0이면 주변 1km 식만으로 계산)
        if tops.get(addr, 0) >= MIN_TOP:
            out[addr]["top"] = tops[addr]  # 화면이 층 구간을 나눌 때 쓰는 최고층(거래된 가장 높은 층)
        if addr in dongs:
            out[addr]["dongs"] = dongs[addr]  # 단지 평균 대비 %, 사용자가 그 동을 고를 때만 곱한다
    meta = {"floor": {g: {b: round(f, 3) for b, f in v.items()} for g, v in factors.items()},  # 생활권별 층 구간 계수(중층=1)
            "month": last, "recentFrom": months[-RECENT_MONTHS], "recentTo": months[-1], "radiusKm": RADIUS_KM, "deals": len(deals), "complexes": len(out), "check": check,
            "bands": [[110, "100점 가격보다 9% 넘게 낮아요"], [100, "100점 가격과 같거나 9% 안쪽으로 낮아요"], [90, "100점 가격보다 1~11% 높아요"],
                      [80, "100점 가격보다 11~25% 높아요"], [0, "100점 가격보다 25% 넘게 높아요"]]}  # 판단 말 대신 사실(2026-12-16, 감정평가법·원칙)
    (ROOT / "결과/지도/score.js").write_text(
        "window.SCORE = " + json.dumps(out, ensure_ascii=False) + ";\nwindow.SCORE_META = " + json.dumps(meta, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    print(f"단지 {len(out)}곳 · 거래 {len(deals)}건 · 기준 {last}")
    print(f"검증(마지막 {HOLDOUT_MONTHS}개월 {check['testDeals']}건): 오차 중간값 {check['errMedian']}% "
          f"(주변 1km 식만 {check['errModelOnly']}%, 입지 보정 없이 {check['errNoLocation']}%, 같은 단지 과거값만 {check['errOwnOnly']}%), 10% 안에 맞힌 비율 {check['within10']}%, 치우침 {check['bias']}%")


if __name__ == "__main__":
    main()
