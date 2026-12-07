"""단지 안 동별 가격 차이: 같은 단지·같은 평형·같은 반기 다른 거래보다 몇 % 비싸게 팔렸는지를 동별로 본다. 층 차이는 먼저 뺀다.

사용: python 분석/동프리미엄.py 조회설정/지도_지역.json   (분석/층프리미엄.py를 먼저 실행 — 층 계수를 읽는다)
산출: 결과/동프리미엄/동프리미엄.json (단지별 동 프리미엄 + 검증), 화면 출력 요약

계산:
- 동 번호(aptDong)는 2023년부터 거의 모든 거래에 있고, 최근 몇 달은 등기 전이라 비어 있는 경우가 많다. 동이 없는 거래는 뺀다.
- 거래 가격을 먼저 '중층이었다면' 가격으로 바꾼다(÷ 생활권 공통 층 계수, 층프리미엄.json).
- 한 거래의 차이 = 그 값 ÷ 같은 단지·평형·반기 다른 거래(층 환산)들 중위 − 1. 다른 거래 3건 미만이면 뺀다.
- 동 프리미엄 = 그 동 거래 차이의 합 ÷ (거래 수 + SHRINK). 거래가 적은 동은 0 쪽으로 줄인다. 동 거래 MIN_DONG건 미만이면 계산 안 함.
- 검증 1(맞혀 보기): 2023~2025로 동 프리미엄을 배우고, 2026 거래마다 같은 반기·단지·평형 다른 거래로 맞혀 보기 — 층만 vs 층+동.
  (최근 3개월만 빼면 동 번호가 등기 전이라 비어 표본이 수십 건뿐이라 1년으로 본다.)
- 검증 2(안정성): 앞 기간(2023~2024)과 뒤 기간(2025~)에서 따로 구한 동 프리미엄이 같은 방향인지.
"""
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, load_items  # noqa: E402
from 층프리미엄 import MIN_CELL, month, pp, prepare  # noqa: E402

SHRINK = 15    # 동 거래가 이만큼 있으면 프리미엄을 절반만 믿는다. 2026 맞혀 보기에서 5·15·30 중 15가 가장 나음
MIN_DONG = 5   # 동 프리미엄을 내보내는 최소 거래 수


def dong_of(d: dict) -> str:
    """'101동' → '101'. 숫자·영문·한 글자(가나다) 동만 인정, 단지 이름이 들어간 값 등은 버린다."""
    s = re.sub(r"\s|동$", "", d.get("aptDong", ""))
    return s if re.fullmatch(r"[0-9A-Za-z]{1,5}|[가-힣]", s) else ""


assert [dong_of({"aptDong": v}) for v in ("101동", " 102 ", "A", "다", "풍림아이원아파트", "")] == ["101", "102", "A", "다", "", ""]


def residuals(deals: list[dict], ff) -> list[tuple[dict, float]]:
    """(거래, 같은 칸 다른 거래 대비 차이), 층 환산 뒤. 칸 = 단지·평형·반기."""
    cells: dict[tuple, list[dict]] = {}
    for d in deals:
        cells.setdefault((d["_key"], round(float(d["excluUseAr"])), d["dealYear"], int(d["dealMonth"]) > 6), []).append(d)
    out = []
    for g in cells.values():
        if len(g) <= MIN_CELL:
            continue
        v = [pp(x) / ff(x) for x in g]
        for i, d in enumerate(g):
            out.append((d, v[i] / statistics.median(v[:i] + v[i + 1:]) - 1))
    return out


def dong_premiums(res: list[tuple[dict, float]]) -> dict[tuple, dict[str, dict]]:
    """{단지키: {동: {n, pct}}}. 거래 MIN_DONG건 이상인 동만, 0 쪽으로 줄인 평균."""
    by: dict[tuple, dict[str, list[float]]] = {}
    for d, r in res:
        by.setdefault(d["_key"], {}).setdefault(d["_dong"], []).append(r)
    return {k: {dg: {"n": len(v), "pct": round(sum(v) / (len(v) + SHRINK) * 100, 1)} for dg, v in ds.items() if len(v) >= MIN_DONG}
            for k, ds in by.items()}


_d = [{"_key": "k", "_dong": "101"}] * 5
assert dong_premiums(list(zip(_d, [0.1] * 5))) == {"k": {"101": {"n": 5, "pct": round(50 / (5 + SHRINK), 1)}}}  # 0.1×5건 ÷ (5+SHRINK)
assert dong_premiums(list(zip(_d[:4], [0.1] * 4))) == {"k": {}}


def validate(deals: list[dict], ff) -> dict:
    """2023~2025로 동 프리미엄을 배우고 2026 거래를 맞혀 보기(같은 반기·단지·평형 다른 거래로): 층만 vs 층+동.
    최근 3개월만 쓰면 동 번호가 등기 전이라 비어 표본이 너무 작아서 1년으로 본다. 동 프리미엄 크기별로도 나눠 본다."""
    prem = dong_premiums(residuals([d for d in deals if d["dealYear"] <= "2025"], ff))

    def fd(d):
        return 1 + prem.get(d["_key"], {}).get(d["_dong"], {"pct": 0})["pct"] / 100

    cells: dict[tuple, list[dict]] = {}
    for d in deals:
        if d["dealYear"] >= "2026":
            cells.setdefault((d["_key"], round(float(d["excluUseAr"])), int(d["dealMonth"]) > 6), []).append(d)
    rows = []
    for g in cells.values():
        if len(g) <= MIN_CELL:
            continue
        for i, d in enumerate(g):
            o = g[:i] + g[i + 1:]
            rows.append((abs(fd(d) - 1),
                         abs(statistics.median(pp(x) / ff(x) for x in o) * ff(d) / pp(d) - 1),
                         abs(statistics.median(pp(x) / ff(x) / fd(x) for x in o) * ff(d) * fd(d) / pp(d) - 1)))
    if not rows:
        return {}
    m = lambda v: round(statistics.median(v) * 100, 2)  # noqa: E731
    big = [r for r in rows if r[0] >= 0.02]
    return {"n": len(rows), "errFloor": m([r[1] for r in rows]), "errFloorDong": m([r[2] for r in rows]),
            "bigN": len(big), "bigErrFloor": m([r[1] for r in big]) if big else None, "bigErrFloorDong": m([r[2] for r in big]) if big else None}


def stability(deals: list[dict], ff) -> dict:
    """앞 기간(2023~2024)·뒤 기간(2025~) 동 프리미엄의 방향 일치율과 상관."""
    a = dong_premiums(residuals([d for d in deals if d["dealYear"] <= "2024"], ff))
    b = dong_premiums(residuals([d for d in deals if d["dealYear"] >= "2025"], ff))
    pairs = [(a[k][dg]["pct"], b[k][dg]["pct"]) for k in a.keys() & b.keys() for dg in a[k].keys() & b[k].keys()]
    big = [(x, y) for x, y in pairs if abs(x) >= 1]  # 앞 기간에 1% 이상 차이 난 동만 방향을 본다
    if len(pairs) < 10:
        return {}
    return {"pairs": len(pairs), "corr": round(statistics.correlation(*zip(*pairs)), 2),
            "bigPairs": len(big), "sameSign": round(sum((x > 0) == (y > 0) for x, y in big) / len(big) * 100) if big else None}


def main() -> None:
    cfg_path = Path(sys.argv[1])
    root = cfg_path.resolve().parent.parent
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    floor = json.loads((root / "결과/층프리미엄/층프리미엄.json").read_text(encoding="utf-8"))["groups"]
    out = {"note": "동 프리미엄 = 같은 단지·평형·반기 다른 거래 대비(층 차이 뺀 뒤), 0 쪽으로 줄인 평균 %. 단지 안 상대값이라 단지끼리 더하거나 비교하지 않는다.", "groups": {}}
    for r in cfg["regions"]:
        fac = {b: 1 + x["pct"] / 100 for b, x in floor[r["group"]]["bands"].items()}

        def ff(d, fac=fac):
            return fac.get(d["_band"], 1.0)

        deals = [d for d in prepare(clean(load_items(root / r["history"]))[0]) if dong_of(d)]
        for d in deals:
            d["_dong"] = dong_of(d)
        prem = dong_premiums(residuals(deals, ff))
        complexes = []
        for k, ds in prem.items():
            if len(ds) < 2:
                continue
            vals = [x["pct"] for x in ds.values()]
            complexes.append({"name": k[0], "address": f"{r['prefix']} {k[1]} {k[2]}", "spread": round(max(vals) - min(vals), 1),
                              "dongs": dict(sorted(ds.items(), key=lambda kv: -kv[1]["pct"]))})
        complexes.sort(key=lambda c: -c["spread"])
        spreads = [c["spread"] for c in complexes]
        g = {"deals": len(deals), "complexes": len(complexes), "validation": validate(deals, ff), "stability": stability(deals, ff),
             "spreadMedian": round(statistics.median(spreads), 1) if spreads else None, "list": complexes}
        out["groups"][r["group"]] = g
        v, s = g["validation"], g["stability"]
        print(f"[{r['group']}] 동 있는 거래 {len(deals):,}건 · 동 2개 이상 계산된 단지 {len(complexes)}곳 · 단지 안 동 차이(최고−최저) 중위 {g['spreadMedian']}%p")
        if v:
            print(f"   맞혀 보기 2026 {v['n']:,}건: 오차 중위 층만 {v['errFloor']}% → 층+동 {v['errFloorDong']}% | 동 차이 2% 이상인 거래 {v['bigN']}건: {v['bigErrFloor']}% → {v['bigErrFloorDong']}%")
        if s:
            print(f"   안정성 앞(~2024)·뒤(2025~) 동 {s['pairs']}쌍: 상관 {s['corr']} · 앞에서 1% 이상 차이 난 동 {s['bigPairs']}개 중 같은 방향 {s['sameSign']}%")
        for c in complexes[:2]:
            top, low = next(iter(c["dongs"].items())), list(c["dongs"].items())[-1]
            print(f"   예) {c['name']}: {top[0]}동 {top[1]['pct']:+}%({top[1]['n']}) ~ {low[0]}동 {low[1]['pct']:+}%({low[1]['n']})")
    dest = root / "결과" / "동프리미엄"
    dest.mkdir(exist_ok=True)
    (dest / "동프리미엄.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {dest / '동프리미엄.json'}")


if __name__ == "__main__":
    main()
