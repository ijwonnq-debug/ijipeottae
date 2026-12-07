"""단지별_요약.csv와 원본 실거래를 지도 대시보드용 complexes.js로 바꾼다.

사용: python 분석/지도데이터.py 조회설정/지도_지역.json
산출: <output>/complexes.js  (window.COMPLEXES = [...], window.META = {...})
- 지역 목록의 지역마다 summary 폴더(단지별_요약.csv + 원본)를 읽고, 단지에 group(비교 생활권)을 붙인다.
- 단지마다 최근 3개월(데이터의 마지막 계약일 기준) 거래 목록을 넣는다. 해제 거래·완전중복 제외.
- 분양권 단지 키워드를 주면 분양권전매 실거래(raw/rtms_presale_trade.json)로 그 단지를 추가한다.
file:// 에서도 읽히도록 JSON 대신 JS 파일로 만든다.
"""
import csv
import json
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from 단지요약 import clean, eok, load_items  # noqa: E402
from 동프리미엄 import dong_of  # noqa: E402

RECENT_MONTHS = 3



def deal_date(d: dict) -> str:
    return f"{d['dealYear']}-{d['dealMonth'].zfill(2)}-{d['dealDay'].zfill(2)}"


def months_before(iso: str, months: int) -> str:
    y, m, d = map(int, iso.split("-"))
    m -= months
    while m < 1:
        y, m = y - 1, m + 12
    return date(y, m, min(d, 28)).isoformat()  # shortcut: 29~31일은 28일로 맞춤, 하루 이틀 차이는 무시


def recent_rows(deals: list[dict], since: str, with_kind: bool = False) -> list[dict]:
    rows = [{
        "date": deal_date(d), "area": round(float(d["excluUseAr"]), 2), "floor": d["floor"],
        "price": round(eok(d), 2), "direct": d.get("dealingGbn") == "직거래",
        **({"dong": dong_of(d)} if dong_of(d) else {}),  # 동 번호(등기 전 거래는 비어 있음). 점수에 동 차이를 곱할 때 씀
        **({"kind": "입주권" if d.get("ownershipGbn") == "입" else "분양권"} if with_kind else {}),
    } for d in deals if deal_date(d) >= since]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


ODD = 0.2  # 같은 평형 중간 가격보다 20% 넘게 싸거나 비싼 거래 = 이상거래(가족 간·급매·특수 층 등). 화면의 느낌표 기준과 같다.


def area_stats(deals: list[dict]) -> list[list]:
    """평형별 [전용㎡(소수 버림, 예: 84.98 → 84), 거래 건수, 평균가(만원, 이상거래 뺌), 뺀 건수], 큰 평형부터. 조회 기간(최근 1년) 거래 기준."""
    by: dict[int, list[int]] = {}
    for d in deals:
        by.setdefault(int(float(d["excluUseAr"])), []).append(int(d["dealAmount"].replace(",", "")))
    out = []
    for a, v in sorted(by.items(), reverse=True):
        mid = statistics.median(v)
        kept = [x for x in v if abs(x / mid - 1) <= ODD] or v  # 둘뿐이고 둘 다 멀면 그냥 다 쓴다
        out.append([a, len(v), round(sum(kept) / len(kept)), len(v) - len(kept)])
    return out


def fill_households(complexes: list[dict], info: dict) -> int:
    """세대수조회.py가 받은 기본정보(kaptAddr = '경기도 오산시 원동 830 단지명')에서 '법정동 지번'이 같은 단지의 세대수를 넣는다."""
    by_addr: dict[str, int] = {}
    for v in info.values():
        toks = v["addr"].split()
        for a, b in zip(toks, toks[1:]):
            if v["households"] and b[:1].isdigit():
                by_addr[f"{a} {b}"] = max(by_addr.get(f"{a} {b}", 0), v["households"])  # 같은 지번 단지가 둘이면 큰 쪽
    squash = lambda t: "".join(t.split())
    by_name: dict[tuple, list[int]] = {}  # (시, 띄어쓰기 뺀 이름) → 세대수. 주소가 다르게 적힌 단지용(예: 실거래 부산동 830 ↔ 공동주택 오산동 11-1)
    for v in info.values():
        if v["households"]:
            by_name.setdefault((v["addr"].split()[1], squash(v["name"])), []).append(v["households"])
    n = 0
    for c in complexes:
        hit = by_addr.get(" ".join(c["address"].split()[-2:]))
        named = by_name.get((c["address"].split()[1], squash(c["name"])), [])
        hit = hit or (named[0] if len(named) == 1 else None)  # 이름이 같은 단지가 둘 이상이면 넣지 않는다
        if hit:
            c["households"], n = hit, n + 1
    return n


def build(out_dir: Path, prefix: str, group: str, presale_keywords: list[str]) -> tuple[list[dict], dict]:
    rows = list(csv.DictReader((out_dir / "단지별_요약.csv").open(encoding="utf-8-sig")))
    manifest = json.loads((out_dir / "source_manifest.json").read_text(encoding="utf-8"))

    trades, _, _ = clean(load_items(out_dir))
    last = max(deal_date(d) for d in trades)
    since = months_before(last, RECENT_MONTHS)
    by_key: dict[tuple, list[dict]] = {}
    for d in trades:
        by_key.setdefault((d["aptNm"], d["umdNm"], d["jibun"]), []).append(d)

    complexes = [{
        "type": "아파트", "group": group,
        "name": r["단지명"],
        "address": f"{prefix} {r['법정동']} {r['지번']}",
        "builtYear": r["준공연도"],
        "households": None,  # 공동주택 기본정보 API 승인 후 채움
        "tradeCount": int(r["거래건수"]),
        "median": r["중위가(억)"],
        "median84": r["84㎡대 중위가(억)"],
        "perPyeong": r["전용평당 중위가(만원)"],
        "jeonseRatio": r.get("전세가율(%)", ""), "jeonseArea": r.get("전세가율 기준면적㎡", ""),
        "jeonseNew": r.get("전세 건수(신규)", ""),
        "recent": recent_rows(by_key.get((r["단지명"], r["법정동"], r["지번"]), []), since),
        "areas": area_stats(by_key.get((r["단지명"], r["법정동"], r["지번"]), [])),
    } for r in rows]
    assert all(sum(a[1] for a in c["areas"]) == c["tradeCount"] for c in complexes), "평형별 건수 합이 거래 건수와 다릅니다"
    assert sum(1 for c in complexes for _ in c["recent"]) == sum(1 for d in trades if deal_date(d) >= since)

    presale = clean(load_items(out_dir, "rtms_presale_trade"))[0] if presale_keywords else []
    for keyword in presale_keywords:
        kw_deals = [d for d in presale if keyword.replace(" ", "") in d["aptNm"].replace(" ", "")]
        assert kw_deals, f"분양권 실거래에서 '{keyword}'를 찾지 못했습니다."
        sale = [d for d in kw_deals if d.get("ownershipGbn") != "입"]
        m84 = [eok(d) for d in sale if 80 <= float(d["excluUseAr"]) < 90]
        first = kw_deals[0]
        address = f"{prefix} {first['umdNm']} {first['jibun']}"
        existing = next((c for c in complexes if c["address"] == address), None)
        if existing:  # 이미 준공돼 아파트 매매 자료에 있는 단지: 마커를 겹치지 않고 분양권 거래만 덧붙인다
            existing["presale"] = {"count": len(kw_deals), "median": round(statistics.median(eok(d) for d in sale), 2) if sale else "",
                                   "recent": recent_rows(kw_deals, since, with_kind=True)}
            continue
        complexes.append({
            "type": "분양권", "group": group,
            "name": first["aptNm"],
            "address": f"{prefix} {first['umdNm']} {first['jibun']}",
            "builtYear": "", "households": None,
            "tradeCount": len(kw_deals),
            "saleCount": len(sale), "rightCount": len(kw_deals) - len(sale),
            "median": round(statistics.median(eok(d) for d in sale), 2) if sale else "",
            "median84": round(statistics.median(m84), 2) if m84 else "",
            "perPyeong": round(statistics.median(eok(d) * 1e4 / (float(d["excluUseAr"]) / 3.3058) for d in sale)) if sale else "",
            "jeonseRatio": "", "jeonseArea": "", "jeonseNew": "",
            "recent": recent_rows(kw_deals, since, with_kind=True),
            "areas": area_stats([d for d in sale if deal_date(d) >= months_before(last, 12)]),  # 입주권 제외, 최근 1년
        })

    t = [{"address": "경기도 오산시 원동 830", "name": "x"}, {"address": "경기도 오산시 원동 83", "name": "x"}, {"address": "경기도 오산시 부산동 830", "name": "오산센트럴푸르지오"}]
    assert fill_households(t, {"A": {"addr": "경기도 오산시 원동 830 푸르지오", "name": "푸르지오", "households": 1000},
                               "B": {"addr": "경기도 오산시 오산동 11-1 오산 센트럴푸르지오", "name": "오산 센트럴푸르지오", "households": 920}}) == 2
    assert t[0]["households"] == 1000 and "households" not in t[1] and t[2]["households"] == 920
    assert area_stats([{"excluUseAr": "84.98", "dealAmount": "50,000"}, {"excluUseAr": "84.6", "dealAmount": "60,000"}, {"excluUseAr": "59.9", "dealAmount": "40,000"}]) == [[84, 2, 55000, 0], [59, 1, 40000, 0]]
    assert area_stats([{"excluUseAr": "84", "dealAmount": x} for x in ("50,000", "52,000", "51,000", "30,000")]) == [[84, 4, 51000, 1]]  # 3억 직거래는 평균에서 뺌
    assert complexes and all(c["address"].strip() and c["group"] == group for c in complexes)
    return complexes, {"period": f"{manifest['period'][0]}~{manifest['period'][-1]}", "recentFrom": since, "recentTo": last,
                       "generatedAt": manifest["generated_at"][:10]}


def main() -> None:
    cfg_path = Path(sys.argv[1])
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    root = cfg_path.resolve().parent.parent
    complexes, groups = [], {}
    for r in cfg["regions"]:
        cs, groups[r["group"]] = build(root / r["summary"], r["prefix"], r["group"], r.get("presale", []))
        complexes += cs
        print(f"{r['group']}: {len(cs)}개 단지 · 최근 {groups[r['group']]['recentFrom']}~{groups[r['group']]['recentTo']}")
    info_path = root / "결과/세대수/단지기본정보.json"
    if info_path.exists():
        print("세대수 채움:", fill_households(complexes, json.loads(info_path.read_text(encoding="utf-8"))), "/", len(complexes))
    target = root / cfg["output"]
    target.mkdir(parents=True, exist_ok=True)
    (target / "complexes.js").write_text(
        "window.COMPLEXES = " + json.dumps(complexes, ensure_ascii=False) + ";\nwindow.META = " + json.dumps({"groups": groups}, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    print(len(complexes), "complexes →", target / "complexes.js")


if __name__ == "__main__":
    main()
