"""생활권·단지별 '최근 1년 가격 변화'를 만든다 (지도·리포트의 상승 속도 한 줄과 '1년 전 시세 기준 점수').

사용: python 분석/상승속도.py   (분석/상대가치.py 다음에 실행)
읽는 것: 결과/지도/valuation.js 의 단지별 분기 중위 평당가(series)
산출: 결과/지도/momentum.js  (window.MOMENTUM = {meta, groups, complexes})

계산 (예측이 아니라 지난 1년 사실):
- 기간 고정: 마지막 2개 분기(예: 2026Q3·Q4) vs 1년 전 같은 2개 분기(2025Q3·Q4). 그때그때 기간을 고르지 않는다.
- 단지 변화율 = 최근 2분기 평당가 평균 ÷ 1년 전 2분기 평당가 평균. 네 분기가 다 있는(분기마다 거래 3건 이상) 단지만.
- 생활권 변화율 = 그 생활권 단지 변화율의 평균(같은 단지끼리 비교 → 새 아파트 입주로 평균이 튀는 문제를 피한다).
- 전체 평균 = 9개 생활권 모든 단지 변화율의 평균. 순위 = 생활권 변화율 큰 순.
- 화면은 '평균'으로 말하므로 평균을 쓴다. 한 단지가 평균을 끌고 가지 않게 단지 변화율은 CLIP 범위로 자른다.
shortcut: 분기 평당가는 그 분기에 거래된 평형이 섞인 값이라 단지 하나는 흔들릴 수 있다. 평형별 분기 중위가 생기면 그걸로 바꾼다.
"""
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / "결과/지도"
CLIP = (0.7, 1.6)  # 단지 변화율 −30%~+60% 밖은 평형 섞임 등 튀는 값으로 보고 끝값으로 자른다


def shift(q: str, n: int) -> str:
    """분기 q에서 n분기 이동 (예: 2026Q1, -1 → 2025Q4)."""
    i = int(q[:4]) * 4 + int(q[5]) - 1 + n
    return f"{i // 4}Q{i % 4 + 1}"


def change(series: list, now: list[str], ago: list[str]) -> float | None:
    pp = {s[0]: s[1] for s in series}
    if not all(q in pp for q in now + ago):
        return None
    return statistics.mean(pp[q] for q in now) / statistics.mean(pp[q] for q in ago)


def main() -> None:
    src = (MAP / "valuation.js").read_text(encoding="utf-8")
    v = json.loads(src[src.index("{"): src.rindex("}") + 1])
    last = max(g["to"] for g in v["meta"]["groups"].values())
    now = [shift(last, -1), last]
    ago = [shift(q, -4) for q in now]

    by_group: dict[str, list[float]] = {}
    complexes = {}
    for c in v["complexes"]:
        r = change(c["series"], now, ago)
        if r:
            r = min(max(r, CLIP[0]), CLIP[1])
            complexes[c["address"]] = round(r, 3)
            by_group.setdefault(c["group"], []).append(r)
    groups = {g: {"chg": round(statistics.mean(rs), 3), "n": len(rs)} for g, rs in by_group.items()}
    for i, g in enumerate(sorted(groups, key=lambda g: -groups[g]["chg"]), 1):
        groups[g]["rank"] = i
    meta = {"now": now, "ago": ago, "mean": round(statistics.mean(complexes.values()), 3), "groupsN": len(groups)}

    # 자체 점검
    assert shift("2026Q1", -1) == "2025Q4" and shift("2026Q4", -4) == "2025Q4"
    assert change([["2025Q3", 100, 1], ["2025Q4", 100, 1], ["2026Q3", 120, 1], ["2026Q4", 120, 1]], ["2026Q3", "2026Q4"], ["2025Q3", "2025Q4"]) == 1.2
    assert change([["2026Q4", 120, 1]], ["2026Q3", "2026Q4"], ["2025Q3", "2025Q4"]) is None

    (MAP / "momentum.js").write_text("window.MOMENTUM = " + json.dumps({"meta": meta, "groups": groups, "complexes": complexes},
                                                                       ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"{ago[0]}·{ago[1][-2:]} → {now[0]}·{now[1][-2:]} · 단지 {len(complexes)}개 · 전체 평균 {meta['mean']}")
    for g in sorted(groups, key=lambda g: groups[g]["rank"]):
        print(f"  {groups[g]['rank']}. {g}: {groups[g]['chg']} ({groups[g]['n']}개 단지)")


if __name__ == "__main__":
    main()
