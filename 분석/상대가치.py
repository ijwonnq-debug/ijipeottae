"""여러 해 매매 실거래로 단지별 '상대가치' 자료를 만든다 (리포트 화면 report.html이 읽는다).

사용: python 분석/상대가치.py 조회설정/지도_지역.json
산출: <output>/valuation.js  (window.VALUATION = {...})
지역 목록의 group(생활권)마다 따로 계산한다: 지역 기준가·가격 사다리·조건 비교군 모두 같은 group 안에서만.

계산 원칙 (예측이 아니라 '과거 패턴이 반복되면'의 조건부 숫자):
- 가격 단위: 전용 평당가(만원). 면적이 달라도 비교되게 한다.
- 시세 기준: 분기별 중위값. 분기 안 거래가 MIN_Q건 미만이면 그 분기는 비운다.
- 상대가격 비율 = 단지 분기 중위 평당가 ÷ 같은 생활권(group) 전체 분기 중위 평당가.
- 시나리오 A 전고점: 기간 안 분기 최고가 ÷ 최근 분기 가격.
- 시나리오 B 평균 비율 복귀: (기간 평균 비율 ÷ 최근 비율). 3년·5년 따로 계산.
- 시나리오 C 조건 대비: 준공연도 ±PEER_YEARS 단지들의 최근 12개월 평당가 중위 ÷ 이 단지.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, eok, load_items  # noqa: E402

MIN_Q = 3          # 분기 가격을 인정하는 최소 거래 수
MIN_LADDER = 5     # 가격 사다리(최근 12개월)에 올리는 최소 거래 수
PEER_YEARS = 5     # 조건 비교군: 준공연도 ±5년
MIN_PEERS = 3
WINDOWS = (3, 5)   # 비율 추이 기간(년). shortcut: 10년은 최상위 상품용, 데이터를 받으면 (3, 5, 10)으로 늘린다.


def quarter(d: dict) -> str:
    return f"{d['dealYear']}Q{(int(d['dealMonth']) - 1) // 3 + 1}"


def pyeong_price(d: dict) -> float:
    return eok(d) * 1e4 / (float(d["excluUseAr"]) / 3.3058)


def quarters_back(last: str, n: int) -> str:
    """last 분기를 포함해 n개 분기 전의 첫 분기 (예: 2026Q4, 4 → 2026Q1)."""
    y, q = int(last[:4]), int(last[5])
    idx = y * 4 + (q - 1) - (n - 1)
    return f"{idx // 4}Q{idx % 4 + 1}"


def q_medians(deals: list[dict]) -> dict[str, float]:
    by_q: dict[str, list[float]] = {}
    for d in deals:
        by_q.setdefault(quarter(d), []).append(pyeong_price(d))
    return {q: statistics.median(v) for q, v in sorted(by_q.items()) if len(v) >= MIN_Q}


def pct(x: float) -> float:
    return round((x - 1) * 100, 1)


def analyze(src: Path, prefix: str, group: str) -> tuple[list[dict], list[list], dict]:
    trades, cancelled, dupes = clean(load_items(src))
    city_q = q_medians(trades)
    last_q = max(city_q)
    recent_from = quarters_back(last_q, 4)  # 최근 12개월 = 최근 4개 분기

    groups: dict[tuple, list[dict]] = {}
    for d in trades:
        groups.setdefault((d["aptNm"], d["umdNm"], d["jibun"]), []).append(d)

    # 1) 가격 사다리: 최근 12개월 평당가 중위
    base = {}
    for key, g in groups.items():
        recent = [pyeong_price(d) for d in g if quarter(d) >= recent_from]
        base[key] = {"group": group, "name": key[0], "address": f"{prefix} {key[1]} {key[2]}", "builtYear": g[0].get("buildYear", ""),
                     "recentCount": len(recent), "pp": round(statistics.median(recent)) if recent else None}
    ladder = sorted(([b["name"], b["address"], b["pp"], b["builtYear"]] for b in base.values() if b["recentCount"] >= MIN_LADDER),
                    key=lambda r: -r[2])

    complexes = []
    for key, g in groups.items():
        b, cq = base[key], q_medians(g)
        series = [[q, round(v), round(v / city_q[q], 3)] for q, v in cq.items()]  # [분기, 평당가, 비율]
        latest = series[-1] if series and series[-1][0] >= recent_from else None
        scen: dict = {}
        if latest:
            peak = max(series, key=lambda s: s[1])
            scen["peak"] = {"quarter": peak[0], "pp": peak[1], "upside": pct(peak[1] / latest[1])}
            for years in WINDOWS:
                win = [s for s in series if s[0] >= quarters_back(last_q, years * 4)]
                if len(win) >= 4:
                    avg = statistics.mean(s[2] for s in win)
                    scen[f"ratio{years}"] = {"avg": round(avg, 3), "points": len(win), "upside": pct(avg / latest[2])}
        if b["pp"] and b["recentCount"] >= MIN_LADDER and b["builtYear"]:
            peers = [p for k, p in base.items() if k != key and p["recentCount"] >= MIN_LADDER and p["builtYear"]
                     and abs(int(p["builtYear"]) - int(b["builtYear"])) <= PEER_YEARS]
            if len(peers) >= MIN_PEERS:
                peer_pp = statistics.median(p["pp"] for p in peers)
                scen["peer"] = {"pp": round(peer_pp), "count": len(peers), "upside": pct(peer_pp / b["pp"]),
                                "names": [p["name"] for p in sorted(peers, key=lambda p: -p["pp"])]}
        complexes.append({**b, "tradeCount": len(g), "series": series, "latest": latest, "scenarios": scen})

    # 자체 점검
    assert quarters_back("2026Q4", 4) == "2026Q1" and quarters_back("2026Q1", 2) == "2025Q4"
    assert all(abs(v / city_q[q] - 1) < 1e-9 for q, v in q_medians(trades).items())
    assert len(complexes) == len(groups) and ladder == sorted(ladder, key=lambda r: -r[2])

    meta = {"from": min(city_q), "to": last_q, "recentFrom": recent_from, "trades": len(trades),
            "cancelled": cancelled, "dupes": dupes, "cityQ": [[q, round(v)] for q, v in city_q.items()]}
    print(f"{group}: 거래 {len(trades)}건 (해제 {cancelled}, 중복 {dupes} 제외) · 단지 {len(complexes)}개 · 사다리 {len(ladder)}개 · "
          f"시나리오 있는 단지 {sum(1 for c in complexes if c['scenarios'])}개 · {min(city_q)}~{last_q}")
    return complexes, ladder, meta


def main() -> None:
    cfg_path = Path(sys.argv[1])
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg_path.resolve().parent.parent
    complexes, ladders, groups = [], {}, {}
    for r in cfg["regions"]:
        cs, ladders[r["group"]], groups[r["group"]] = analyze(root / r["history"], r["prefix"], r["group"])
        complexes += cs
    meta = {"windows": list(WINDOWS), "minQ": MIN_Q, "peerYears": PEER_YEARS, "groups": groups}
    out_dir = root / cfg["output"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "valuation.js").write_text(
        "window.VALUATION = " + json.dumps({"meta": meta, "ladders": ladders, "complexes": complexes}, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    print(len(complexes), "complexes →", out_dir / "valuation.js")
    if cfg.get("rules"):  # 갈아타기 규칙표(대출·규제·세금)를 리포트가 읽는 JS로 내보낸다
        rules = json.loads((root / cfg["rules"]).read_text(encoding="utf-8"))
        missing = set(groups) - set(rules["regions"])
        assert not missing, f"규칙표에 지역이 없습니다: {missing}"
        (out_dir / "rules.js").write_text("window.RULES = " + json.dumps(rules, ensure_ascii=False) + ";\n", encoding="utf-8")
        print("rules 기준일", rules["기준일"], "→", out_dir / "rules.js")


if __name__ == "__main__":
    main()
