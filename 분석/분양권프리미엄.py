"""분양권 실거래와 청약홈 분양가를 짝지어 단지·주택형별 프리미엄(웃돈)을 계산한다.

사용: python 분석/분양권프리미엄.py 조회설정/지도_지역.json
입력: 지역마다 <history>/raw/rtms_presale_trade.json (분석/분양권조회.py),
      결과/분양가/청약홈_분양가.json (분석/분양가조회.py, 없으면 프리미엄 없이 거래가 추이만),
      조회설정/분양가_매칭.json (자동 매칭이 틀리거나 안 될 때 손으로 지정, 선택)
산출: <output>/presale.js (window.PRESALE)

원칙
- 입주권은 조합원 추가분담금이 거래가에 빠져 있어 프리미엄 계산에서 뺀다(거래 목록에는 표시).
- 분양가 = 청약홈 주택형별 '공급금액 최고가'. 층·동마다 분양가가 달라 실제 웃돈보다 작게(보수적으로) 나온다.
- 최근 12개월에 분양권 거래가 MIN_RECENT건 이상인 단지만 싣는다(이미 입주해 거래가 끊긴 단지 제외).
"""
import json
import re
import statistics
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, load_items  # noqa: E402

MIN_RECENT = 3
MIN_TYPE_N = 3  # 주택형별 최근 3개월 거래가 이보다 적으면 프리미엄을 계산하지 않는다(표본 부족)
AREA_TOL = 0.5  # 거래 전용면적과 주택형 면적 차이 허용(㎡)


def norm(s: str) -> str:
    return re.sub(r"\(.*?\)|\[.*?\]|아파트|[\s·\-_.,]", "", s or "")


def ym(d: dict) -> str:
    return f"{d['dealYear']}-{d['dealMonth'].zfill(2)}"


def date(d: dict) -> str:
    return f"{ym(d)}-{d['dealDay'].zfill(2)}"


def months_back(last_ym: str, n: int) -> str:
    y, m = map(int, last_ym.split("-"))
    i = y * 12 + m - 1 - (n - 1)
    return f"{i // 12}-{i % 12 + 1:02d}"


def price(d: dict) -> int:
    return int(d["dealAmount"].replace(",", ""))  # 만원


def match_notice(name: str, umd: str, city: str, notices: list[dict]) -> dict | None:
    n = norm(name)
    dong = umd.split()[0]
    cands = [x for x in notices if city in x["address"] and dong in x["address"]
             and (n in norm(x["name"]) or norm(x["name"]) in n)]
    # 같은 이름 공고가 여럿이면: 본청약 > 사전청약(확정 분양가 아님), 그다음 세대수 많은 원공고(취소분·잔여 재공급보다), 그다음 최근
    return max(cands, key=lambda x: ("사전청약" not in x["name"], int(x.get("households") or 0), x["noticeDate"])) if cands else None


def cluster_name(umd: str, name: str, deals: list[dict]) -> str:
    """같은 동에서 띄어쓰기·지역명 접두어만 다른 이름(예: '봉담 중흥S-클래스 센트럴에듀' / '중흥S-클래스센트럴에듀')을 하나로 묶는다.
    대표 = 같은 동 이름 중 이 이름을 포함하거나 이 이름에 포함되는 가장 짧은 정규화 이름."""
    n = norm(name)
    related = {norm(d["aptNm"]) for d in deals if d["umdNm"] == umd} 
    related = [x for x in related if x and (x in n or n in x)]
    return min(related, key=len) if related else n


def sale_type(area: float, notice: dict | None) -> dict | None:
    if not notice:
        return None
    near = [t for t in notice["types"] if abs(t["area"] - area) < AREA_TOL]
    return min(near, key=lambda t: abs(t["area"] - area)) if near else None


def main() -> None:
    cfg_path = Path(sys.argv[1])
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg_path.resolve().parent.parent
    price_file = root / "결과/분양가/청약홈_분양가.json"
    notices = json.loads(price_file.read_text(encoding="utf-8"))["complexes"] if price_file.exists() else []
    override_file = root / "조회설정/분양가_매칭.json"
    overrides = json.loads(override_file.read_text(encoding="utf-8")) if override_file.exists() else {}
    by_no = {x["manageNo"]: x for x in notices}

    complexes, groups, unmatched = [], {}, []
    for r in cfg["regions"]:
        deals = clean(load_items(root / r["history"], "rtms_presale_trade"))[0]
        if not deals:
            continue
        period_end = json.loads((root / r["history"] / "source_manifest.json").read_text(encoding="utf-8"))["period"][-1]
        last = f"{period_end[:4]}-{period_end[4:]}"  # 조회 마지막 달 기준(그 생활권 마지막 거래가 아니라)
        recent_from = months_back(last, 12)
        city = r["prefix"].split()[1]  # 예: 화성시
        g_out = {"from": min(ym(d) for d in deals), "to": last, "lastDeal": max(ym(d) for d in deals), "recentFrom": recent_from, "deals": len(deals), "complexes": 0}
        by_key: dict[tuple, list[dict]] = {}
        for d in deals:
            by_key.setdefault((d["umdNm"], cluster_name(d["umdNm"], d["aptNm"], deals)), []).append(d)
        for (umd, _), g in by_key.items():
            names = Counter(d["aptNm"] for d in g)
            name = names.most_common(1)[0][0]
            jibun = Counter(d["jibun"] for d in g).most_common(1)[0][0]
            sale = [d for d in g if d.get("ownershipGbn") != "입"]
            if sum(1 for d in sale if ym(d) >= recent_from) < MIN_RECENT:
                continue
            ov = overrides.get(f"{r['group']}|{name}")
            notice = by_no.get(ov) if ov else next((m for n in names if (m := match_notice(n, umd, city, notices))), None)
            if notices and not notice:
                unmatched.append(f"{r['group']}|{name}")
            types = []
            for area in sorted({round(float(d["excluUseAr"]), 2) for d in sale}):
                td = [d for d in sale if round(float(d["excluUseAr"]), 2) == area]
                st = sale_type(area, notice)
                monthly: dict[str, list[int]] = {}
                for d in td:
                    monthly.setdefault(ym(d), []).append(price(d))
                recent = [price(d) for d in td if ym(d) >= months_back(last, 3)]
                med = statistics.median(recent) if recent else None
                types.append({
                    "area": area, "count": len(td), "saleType": st["type"] if st else None, "salePrice": st["topAmount"] if st else None,
                    "monthly": [[m, round(statistics.median(v)), len(v)] for m, v in sorted(monthly.items())],
                    "recentMedian": round(med) if med else None, "recentN": len(recent),
                    "premium": round(med - st["topAmount"]) if med and st and len(recent) >= MIN_TYPE_N else None,
                    "premiumPct": round((med / st["topAmount"] - 1) * 100, 1) if med and st and len(recent) >= MIN_TYPE_N else None,
                })
            recent_rows = sorted(({"date": date(d), "kind": "입주권" if d.get("ownershipGbn") == "입" else "분양권",
                                   "area": round(float(d["excluUseAr"]), 2), "floor": d.get("floor", ""), "price": price(d),
                                   "premium": (price(d) - st["topAmount"]) if d.get("ownershipGbn") != "입" and (st := sale_type(round(float(d["excluUseAr"]), 2), notice)) else None}
                                  for d in g if ym(d) >= months_back(last, 3)), key=lambda x: x["date"], reverse=True)
            complexes.append({"group": r["group"], "name": name, "aliases": [n for n in names if n != name], "address": f"{r['prefix']} {umd} {jibun}",
                              "saleCount": len(sale), "rightCount": len(g) - len(sale),
                              "notice": {k: notice[k] for k in ("manageNo", "name", "noticeDate", "households")} if notice else None,
                              "types": types, "recent": recent_rows})
            g_out["complexes"] += 1
        groups[r["group"]] = g_out
        print(f"{r['group']}: 분양권·입주권 {len(deals)}건 · 활성 단지 {g_out['complexes']}개 · {g_out['from']}~{g_out['lastDeal']}")

    # 자체 점검
    _t = [{"umdNm": "서동", "aptNm": "봉담 중흥S-클래스 센트럴에듀"}, {"umdNm": "서동", "aptNm": "중흥S-클래스센트럴에듀"}, {"umdNm": "서동", "aptNm": "봉담자이라피네"}]
    assert cluster_name("서동", _t[0]["aptNm"], _t) == cluster_name("서동", _t[1]["aptNm"], _t) != cluster_name("서동", _t[2]["aptNm"], _t)
    _n = [{"name": "롯데캐슬 위너스포레(A-1BL)", "address": "경기도 오산시 양산동 95번지 일원", "noticeDate": "20240601"},
          {"name": "힐스테이트 오산 더클래스", "address": "경기도 오산시 양산동 10-2", "noticeDate": "20240901"}]
    assert match_notice("롯데캐슬 위너스포레", "양산동", "오산시", _n)["noticeDate"] == "20240601"
    assert match_notice("롯데캐슬 위너스포레", "서동", "오산시", _n) is None  # 동이 다르면 매칭하지 않음
    assert norm("오산 세교 우미 린 레이크시티(A-1블록)") == "오산세교우미린레이크시티" and months_back("2026-12", 12) == "2026-01"
    assert sale_type(84.97, {"types": [{"area": 84.98, "type": "084.9800A", "topAmount": 1}, {"area": 59.9, "type": "059", "topAmount": 1}]})["type"] == "084.9800A"
    assert all(t["premium"] is None or (t["salePrice"] and t["recentN"] >= MIN_TYPE_N) for c in complexes for t in c["types"])
    _m = [{"name": "야목역 서희 그랜드힐(조합원 취소분)", "address": "화성시 비봉면 구포리", "noticeDate": "20260702", "households": 83},
          {"name": "야목역 서희 그랜드힐", "address": "화성시 비봉면 구포리", "noticeDate": "20260406", "households": 241},
          {"name": "야목역 서희 그랜드힐(사전청약)", "address": "화성시 비봉면 구포리", "noticeDate": "20250101", "households": 900}]
    assert match_notice("야목역 서희 그랜드힐", "비봉면 구포리", "화성시", _m)["noticeDate"] == "20260406"

    meta = {"groups": groups, "hasSalePrice": bool(notices), "matched": sum(1 for c in complexes if c["notice"]),
            "unmatched": unmatched, "minRecent": MIN_RECENT}
    out = root / cfg["output"] / "presale.js"
    out.write_text("window.PRESALE = " + json.dumps({"meta": meta, "complexes": complexes}, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"단지 {len(complexes)}개 · 분양가 {'있음' if notices else '없음(청약홈 API 승인 대기)'} · 매칭 {meta['matched']}개 · 미매칭 {len(unmatched)}개 → {out}")


if __name__ == "__main__":
    main()
