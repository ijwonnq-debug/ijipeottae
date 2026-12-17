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


UPCOMING_MONTHS = 24  # 최근 이 기간 안의 공고 중 아직 분양권 거래가 없는 단지를 '거래 전 분양 단지'로 싣는다
SKIP_NOTICE = re.compile(r"사전청약|임대|취소|잔여|공가|자격상실|무순위|추가 입주자")  # 원공고가 아닌 재공급·임대는 뺀다


def notice_group(address: str, dongs: dict[str, str], groups: list[str]) -> str | None:
    """공고 주소 → 생활권. '수원시 영통구'처럼 구가 있으면 그대로, 아니면 동·읍·면 이름(실거래에 나온 것), 그래도 없으면 '동탄' 같은 구 이름 앞부분."""
    toks = address.replace("경기도", "").replace("서울특별시", "서울").split()
    city = next((t for t in toks if t.endswith("시") or t == "서울"), None)
    if not city:
        return None
    nxt = toks[toks.index(city) + 1] if toks.index(city) + 1 < len(toks) else ""
    nxt = nxt.rstrip(",")
    if f"{city} {nxt}" in groups:
        return f"{city} {nxt}"
    if city in groups:
        return city
    if (city, nxt) in dongs:
        return dongs[(city, nxt)]
    hit = [g for g in groups if g.startswith(city) and g.split()[-1].rstrip("구") in address]
    return hit[0] if len(hit) == 1 else None


def sale_type(area: float, notice: dict | None) -> dict | None:
    if not notice:
        return None
    near = [t for t in notice["types"] if abs(t["area"] - area) < AREA_TOL]
    # 면적이 같으면 세대수 많은 일반 주택형을 고른다(P형=펜트하우스·테라스 같은 소수 특수 세대 제외 효과)
    return min(near, key=lambda t: (abs(t["area"] - area), -int(t.get("households") or 0))) if near else None


def main() -> None:
    cfg_path = Path(sys.argv[1])
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg_path.resolve().parent.parent
    price_file = root / "결과/분양가/청약홈_분양가.json"
    notices = json.loads(price_file.read_text(encoding="utf-8"))["complexes"] if price_file.exists() else []
    override_file = root / "조회설정/분양가_매칭.json"
    overrides = json.loads(override_file.read_text(encoding="utf-8")) if override_file.exists() else {}
    by_no = {x["manageNo"]: x for x in notices}

    complexes, groups, unmatched, used_notices = [], {}, [], set()
    dongs: dict[tuple, str] = {}  # (시, 동·읍·면) → 생활권. 공고 주소에 구가 없을 때 쓴다
    for r in cfg["regions"]:
        city0 = r["prefix"].split()[1]
        for kind in ("rtms_apt_trade", "rtms_presale_trade"):
            for d in load_items(root / r["history"], kind):
                dongs.setdefault((city0, d["umdNm"].split()[0]), r["group"])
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
            ov = overrides.get(f"{r['group']}|{name}")
            notice = by_no.get(ov) if ov else next((m for n in names if (m := match_notice(n, umd, city, notices))), None)
            if notice:
                used_notices.add(notice["manageNo"])
            if sum(1 for d in sale if ym(d) >= recent_from) < MIN_RECENT:
                continue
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
    assert sale_type(84.85, {"types": [{"area": 84.8536, "type": "P", "households": 12, "topAmount": 2}, {"area": 84.8536, "type": "A", "households": 93, "topAmount": 1}]})["type"] == "A"
    assert all(t["premium"] is None or (t["salePrice"] and t["recentN"] >= MIN_TYPE_N) for c in complexes for t in c["types"])
    _m = [{"name": "야목역 서희 그랜드힐(조합원 취소분)", "address": "화성시 비봉면 구포리", "noticeDate": "20260702", "households": 83},
          {"name": "야목역 서희 그랜드힐", "address": "화성시 비봉면 구포리", "noticeDate": "20260406", "households": 241},
          {"name": "야목역 서희 그랜드힐(사전청약)", "address": "화성시 비봉면 구포리", "noticeDate": "20250101", "households": 900}]
    assert match_notice("야목역 서희 그랜드힐", "비봉면 구포리", "화성시", _m)["noticeDate"] == "20260406"

    # 거래 전 분양 단지: 최근 공고 중 분양권 거래와 짝지어지지 않은 원공고
    gnames = [r["group"] for r in cfg["regions"]]
    since = months_back(max(g["to"] for g in groups.values()), UPCOMING_MONTHS) if groups else "0000-00"
    upcoming, no_group = [], []
    for x in notices:
        if x["noticeDate"][:7] < since or x["manageNo"] in used_notices or SKIP_NOTICE.search(x["name"]):
            continue
        g = notice_group(x["address"], dongs, gnames)
        if not g:
            no_group.append(x["name"])
            continue
        best: dict[int, dict] = {}  # 평형(정수 ㎡)마다 세대수가 가장 많은 주택형 = 대표 분양가
        for t in x["types"]:
            a = round(t["area"])
            if a not in best or int(t.get("households") or 0) > int(best[a].get("households") or 0):
                best[a] = t
        upcoming.append({"group": g, "name": x["name"], "address": x["address"], "noticeDate": x["noticeDate"],
                         "households": x["households"], "manageNo": x["manageNo"], "types": [[a, t["topAmount"]] for a, t in sorted(best.items())]})
    upcoming.sort(key=lambda u: u["noticeDate"], reverse=True)
    _d = {("화성시", "산척동"): "화성시 동탄구"}
    _g = ["오산시", "화성시 동탄구", "화성시 만세구", "수원시 영통구"]
    assert notice_group("경기도 수원시 영통구 원천동 633", _d, _g) == "수원시 영통구"
    assert notice_group("경기도 화성시 산척동 749번지", _d, _g) == "화성시 동탄구"
    assert notice_group("경기도 화성시 동탄2신도시 택지개발지구 A62블록", _d, _g) == "화성시 동탄구"
    assert notice_group("경기도 오산시 양산동 223번지 일원", _d, _g) == "오산시" and notice_group("경기도 평택시 고덕동", _d, _g) is None
    assert notice_group("서울특별시 강남구 개포동 12", {}, ["서울 강남구", "오산시"]) == "서울 강남구"
    assert SKIP_NOTICE.search("야목역 서희(조합원 취소분)") and not SKIP_NOTICE.search("오산헤리티지자이 1단지")

    meta = {"groups": groups, "upcomingMonths": UPCOMING_MONTHS, "upcomingNoGroup": no_group, "hasSalePrice": bool(notices), "matched": sum(1 for c in complexes if c["notice"]),
            "unmatched": unmatched, "minRecent": MIN_RECENT}
    out = root / cfg["output"] / "presale.js"
    out.write_text("window.PRESALE = " + json.dumps({"meta": meta, "complexes": complexes, "upcoming": upcoming}, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"거래 전 분양 단지 {len(upcoming)}개 (생활권 못 찾음 {len(no_group)}개: {no_group})")
    print(f"단지 {len(complexes)}개 · 분양가 {'있음' if notices else '없음(청약홈 API 승인 대기)'} · 매칭 {meta['matched']}개 · 미매칭 {len(unmatched)}개 → {out}")


if __name__ == "__main__":
    main()
