"""단지별 층 프리미엄: 같은 단지·같은 평형·같은 반기에 거래된 다른 집보다 몇 % 비싸게 팔렸는지를 층 구간별로 본다.

사용: python 분석/층프리미엄.py 조회설정/지도_지역.json
산출: 결과/층프리미엄/층프리미엄.json (생활권·단지별 구간 프리미엄 + 검증 + 단지 최고층), 화면 출력 요약
이 파일을 분석/이집어때점수.py가 읽어 점수에 층을 반영한다 → 이집어때점수.py보다 먼저 실행.

계산:
- 최고층은 실거래에 없어서 '그 단지에서 거래된 가장 높은 층'으로 대신한다 (최고층 5층 미만 단지는 뺌).
  shortcut: 실제 최고층보다 낮게 잡힐 수 있음, 건축물대장 층수를 받으면 교체.
- 층 구간: 1층 / 저층(2층~1/3) / 중층(1/3~2/3) / 고층(2/3~) / 최상층(거래된 가장 높은 층).
- 한 거래의 차이 = 그 거래 평당가 ÷ 같은 단지·같은 평형(㎡ 반올림)·같은 반기 '다른' 거래들 중위 평당가 − 1. 다른 거래가 3건 미만이면 뺀다.
- 구간 프리미엄 = 그 구간 거래 차이의 중위값을 '중층' 중위값 기준으로 다시 잰 것 (중층 = 0%). 구간 표본 5건 미만이면 계산 안 함.
- 검증: 최근 3개월 거래마다 같은 3개월·같은 단지·평형 다른 거래로 맞혀 보기 — 층 무시 vs 층 프리미엄(그 전 자료로만 계산) 반영. 시세 흐름이 섞이지 않게 같은 기간끼리 비교한다.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, eok, load_items  # noqa: E402

MIN_TOP = 5      # 최고층이 이보다 낮은 단지는 층 차이가 작아 뺀다
MIN_CELL = 3     # 비교할 '다른 거래' 최소 수
MIN_BAND = 5     # 구간 프리미엄을 인정하는 최소 거래 수
BANDS = ["1층", "저층", "중층", "고층", "최상층"]


def band(floor: int, top: int) -> str:
    if floor == top:
        return "최상층"
    if floor <= 1:
        return "1층"
    r = floor / top
    return "저층" if r < 1 / 3 else "중층" if r < 2 / 3 else "고층"


assert [band(f, 15) for f in (1, 4, 5, 9, 10, 14, 15)] == ["1층", "저층", "중층", "중층", "고층", "고층", "최상층"]
assert band(25, 30) == "고층" and band(9, 30) == "저층"


def pp(d: dict) -> float:
    return eok(d) * 1e4 / (float(d["excluUseAr"]) / 3.3058)


def month(d: dict) -> int:
    return int(d["dealYear"]) * 12 + int(d["dealMonth"]) - 1


def residuals(deals: list[dict]) -> list[tuple[dict, float]]:
    """(거래, 같은 칸 다른 거래 중위 대비 차이). 칸 = 단지·평형·반기."""
    cells: dict[tuple, list[dict]] = {}
    for d in deals:
        cells.setdefault((d["_key"], round(float(d["excluUseAr"])), d["dealYear"], int(d["dealMonth"]) > 6), []).append(d)
    out = []
    for g in cells.values():
        if len(g) <= MIN_CELL:
            continue
        for i, d in enumerate(g):
            others = [pp(x) for j, x in enumerate(g) if j != i]
            out.append((d, pp(d) / statistics.median(others) - 1))
    return out


def premiums(res: list[tuple[dict, float]]) -> dict:
    """구간별 {n, pct}. 중층 중위를 0으로 맞춘다. 중층 표본이 모자라면 빈 dict."""
    by: dict[str, list[float]] = {}
    for d, r in res:
        by.setdefault(d["_band"], []).append(r)
    if len(by.get("중층", [])) < MIN_BAND:
        return {}
    mid = statistics.median(by["중층"])
    return {b: {"n": len(by[b]), "pct": round(((1 + statistics.median(by[b])) / (1 + mid) - 1) * 100, 1)}
            for b in BANDS if len(by.get(b, [])) >= MIN_BAND}


_t = [{"_band": "중층"}] * 5 + [{"_band": "1층"}] * 5
assert premiums(list(zip(_t, [0.0] * 5 + [-0.1] * 5))) == {"1층": {"n": 5, "pct": -10.0}, "중층": {"n": 5, "pct": 0.0}}
assert premiums(list(zip(_t[5:], [-0.1] * 5))) == {}


def prepare(deals: list[dict]) -> list[dict]:
    """단지 키·최상층·층 구간을 붙인다. 최고층 MIN_TOP 미만 단지는 뺀다."""
    for d in deals:
        d["_key"] = (d["aptNm"], d["umdNm"], d["jibun"])
    top: dict[tuple, int] = {}
    for d in deals:
        top[d["_key"]] = max(top.get(d["_key"], 0), int(d["floor"]))
    kept = []
    for d in deals:
        t, f = top[d["_key"]], int(d["floor"])
        if t >= MIN_TOP and f >= 1:
            d["_top"], d["_band"] = t, band(f, t)
            kept.append(d)
    return kept


def validate(deals: list[dict]) -> dict:
    """최근 3개월 거래를 빼 두고 맞혀 보기. 층 프리미엄은 그 전 자료로만 계산한다.
    시세 흐름이 섞이지 않게, 각 거래를 '같은 3개월 안 같은 단지·평형 다른 거래'의 중위로 맞힌다:
    층 무시(그냥 중위) vs 층 반영(다른 거래를 중층 기준으로 환산해 중위 → 이 거래 층 구간 프리미엄 곱하기).
    생활권 공통 프리미엄과 단지별 프리미엄(구간 표본 없으면 생활권 값)을 따로 잰다."""
    last = max(month(d) for d in deals)
    test = [d for d in deals if month(d) > last - 3]
    train = [d for d in deals if month(d) <= last - 3]
    res = residuals(train)
    gp = premiums(res)
    by_c: dict[tuple, list] = {}
    for d, r in res:
        by_c.setdefault(d["_key"], []).append((d, r))
    cp = {k: premiums(v) for k, v in by_c.items()}

    def f_group(d):
        return 1 + gp.get(d["_band"], {"pct": 0})["pct"] / 100

    def f_cx(d):
        return 1 + (cp.get(d["_key"], {}).get(d["_band"]) or gp.get(d["_band"]) or {"pct": 0})["pct"] / 100

    cells: dict[tuple, list[dict]] = {}
    for d in test:
        cells.setdefault((d["_key"], round(float(d["excluUseAr"]))), []).append(d)
    err = {"base": [], "group": [], "cx": []}
    by_band: dict[str, list[tuple[float, float]]] = {}
    for g in cells.values():
        if len(g) <= MIN_CELL:
            continue
        for i, d in enumerate(g):
            o = [x for j, x in enumerate(g) if j != i]
            e0 = abs(statistics.median(pp(x) for x in o) / pp(d) - 1)
            e1 = abs(statistics.median(pp(x) / f_group(x) for x in o) * f_group(d) / pp(d) - 1)
            e2 = abs(statistics.median(pp(x) / f_cx(x) for x in o) * f_cx(d) / pp(d) - 1)
            err["base"].append(e0); err["group"].append(e1); err["cx"].append(e2)
            by_band.setdefault(d["_band"], []).append((e0, e1))
    if not err["base"]:
        return {}
    m = lambda v: round(statistics.median(v) * 100, 2)  # noqa: E731
    return {"n": len(err["base"]), "errBase": m(err["base"]), "errGroup": m(err["group"]), "errComplex": m(err["cx"]),
            "byBand": {b: {"n": len(v), "errBase": m([a for a, _ in v]), "errGroup": m([c for _, c in v])} for b, v in by_band.items()}}


def main() -> None:
    cfg_path = Path(sys.argv[1])
    root = cfg_path.resolve().parent.parent
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out = {"note": "층 프리미엄 = 같은 단지·평형·반기 다른 거래 대비, 중층=0% 기준. 최고층은 거래된 가장 높은 층으로 대신함.", "groups": {}}
    for r in cfg["regions"]:
        deals = prepare(clean(load_items(root / r["history"]))[0])
        res = residuals(deals)
        by_c: dict[tuple, list] = {}
        for d, x in res:
            by_c.setdefault(d["_key"], []).append((d, x))
        complexes = []
        for k, v in by_c.items():
            p = premiums(v)
            if len(p) >= 2:
                complexes.append({"name": k[0], "address": f"{r['prefix']} {k[1]} {k[2]}", "top": v[0][0]["_top"], "n": len(v), "bands": p})
        complexes.sort(key=lambda c: -c["n"])
        tops = {f"{r['prefix']} {d['umdNm']} {d['jibun']}": d["_top"] for d in deals}  # 점수 계산(이집어때점수.py)이 층 구간을 나눌 때 씀
        g = {"deals": len(deals), "compared": len(res), "bands": premiums(res), "validation": validate(deals), "tops": tops, "complexes": complexes}
        out["groups"][r["group"]] = g
        bands = " · ".join(f"{b} {v['pct']:+.1f}%({v['n']})" for b, v in g["bands"].items())
        v = g["validation"]
        print(f"[{r['group']}] 비교 {len(res):,}건 | {bands}")
        if v:
            print(f"   검증 최근3개월 {v['n']}건 오차 중위: 층 무시 {v['errBase']}% → 생활권 공통 {v['errGroup']}% / 단지별 {v['errComplex']}% | 단지별 계산 {len(complexes)}곳")
            print("   구간별(층 무시→생활권 공통): " + " · ".join(f"{b} {x['errBase']}→{x['errGroup']}%({x['n']})" for b, x in v["byBand"].items()))
    dest = root / "결과" / "층프리미엄"
    dest.mkdir(exist_ok=True)
    (dest / "층프리미엄.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {dest / '층프리미엄.json'}")


if __name__ == "__main__":
    main()
