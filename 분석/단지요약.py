"""원본 실거래 응답(raw/rtms_apt_trade.json)에서 해제 거래와 완전 중복을 빼고 단지별 요약표를 만든다.

사용: python 분석/단지요약.py 결과/오산시_2026_아파트매매
산출: 단지별_요약.csv(엑셀용), 단지별_요약.html
"""
import csv
import html
import json
import statistics
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


MIN_SAMPLE = 3  # 전세가율은 같은 면적에서 매매·신규전세가 각각 이 건수 이상일 때만 계산


def load_items(out_dir: Path, service: str = "rtms_apt_trade") -> list[dict]:
    path = out_dir / "raw" / f"{service}.json"
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for response in raw["responses"]:
        root = ET.fromstring(response["body"].encode("utf-8"))
        items += [{c.tag: (c.text or "").strip() for c in it} for it in root.findall(".//items/item")]
    return items


def clean(items: list[dict]) -> tuple[list[dict], int, int]:
    valid = [i for i in items if i.get("cdealType") != "O"]  # O = 계약 해제
    seen, unique = set(), []
    for i in valid:
        key = tuple(sorted(i.items()))
        if key not in seen:
            seen.add(key)
            unique.append(i)
    return unique, len(items) - len(valid), len(valid) - len(unique)


def eok(i: dict) -> float:
    return int(i["dealAmount"].replace(",", "")) / 10000


def won(value: str) -> float:
    return int(value.replace(",", "") or 0) / 10000


def jeonse_ratio(trades: list[dict], jeonse: list[dict]) -> dict:
    """같은 단지 안에서 전용면적(정수 ㎡)이 같은 매매·신규전세만 짝지어 비율을 낸다."""
    by_area_t: dict[int, list[float]] = {}
    by_area_j: dict[int, list[float]] = {}
    for d in trades:
        by_area_t.setdefault(round(float(d["excluUseAr"])), []).append(eok(d))
    for r in jeonse:
        by_area_j.setdefault(round(float(r["excluUseAr"])), []).append(won(r["deposit"]))
    areas = [a for a in by_area_t if len(by_area_t[a]) >= MIN_SAMPLE and len(by_area_j.get(a, [])) >= MIN_SAMPLE]
    if not areas:
        return {"전세가율 기준면적㎡": "", "기준면적 매매중위(억)": "", "기준면적 신규전세중위(억)": "", "전세가율(%)": ""}
    area = max(areas, key=lambda a: len(by_area_t[a]))  # 매매가 가장 많은 면적 = 대표 평형
    t, j = statistics.median(by_area_t[area]), statistics.median(by_area_j[area])
    return {"전세가율 기준면적㎡": area, "기준면적 매매중위(억)": round(t, 2),
            "기준면적 신규전세중위(억)": round(j, 2), "전세가율(%)": round(j / t * 100, 1)}


def summarize(deals: list[dict], rents: list[dict] | None = None) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for d in deals:
        groups.setdefault((d["aptNm"], d["umdNm"], d["jibun"]), []).append(d)
    rent_groups: dict[tuple, list[dict]] = {}
    for r in rents or []:
        rent_groups.setdefault((r["aptNm"], r["umdNm"], r["jibun"]), []).append(r)
    rows = []
    for (name, dong, jibun), g in groups.items():
        rg = rent_groups.get((name, dong, jibun), [])
        # 갱신계약은 5% 상한 등으로 시세보다 낮게 잡히므로 전세가율에서 뺀다.
        new_jeonse = [r for r in rg if won(r["monthlyRent"]) == 0 and r.get("contractType") != "갱신"]
        g.sort(key=lambda d: (d["dealYear"], d["dealMonth"].zfill(2), d["dealDay"].zfill(2)))
        last = g[-1]
        m84 = [eok(d) for d in g if 80 <= float(d["excluUseAr"]) < 90]  # 국민평형(전용 84㎡ 안팎)
        per_pyeong = [eok(d) * 1e4 / (float(d["excluUseAr"]) / 3.3058) for d in g]
        rows.append({
            "단지명": name, "법정동": dong, "지번": jibun, "준공연도": last.get("buildYear", ""),
            "거래건수": len(g),
            "중위가(억)": round(statistics.median(eok(d) for d in g), 2),
            "최저가(억)": round(min(eok(d) for d in g), 2),
            "최고가(억)": round(max(eok(d) for d in g), 2),
            "전용평당 중위가(만원)": round(statistics.median(per_pyeong)),
            "84㎡대 건수": len(m84),
            "84㎡대 중위가(억)": round(statistics.median(m84), 2) if m84 else "",
            "최근 거래일": f"{last['dealYear']}-{last['dealMonth'].zfill(2)}-{last['dealDay'].zfill(2)}",
            "최근 거래가(억)": round(eok(last), 2),
            "최근 거래 면적㎡": last["excluUseAr"], "최근 거래 층": last["floor"],
            "직거래 건수": sum(d.get("dealingGbn") == "직거래" for d in g),
            **({"전세 건수(신규)": len(new_jeonse),
                "전세 건수(갱신)": sum(won(r["monthlyRent"]) == 0 and r.get("contractType") == "갱신" for r in rg),
                "월세 건수": sum(won(r["monthlyRent"]) > 0 for r in rg),
                **jeonse_ratio(g, new_jeonse)} if rents is not None else {}),
        })
    rows.sort(key=lambda r: -r["거래건수"])
    return rows


def write_html(path: Path, rows: list[dict], title: str, note: str) -> None:
    cols = list(rows[0])
    head = "".join(f"<th>{html.escape(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in cols) + "</tr>" for r in rows)
    path.write_text(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>body{{font-family:'Noto Sans KR',sans-serif;margin:32px;color:#1d2824;background:#f4f1eb}}h1{{margin:0 0 6px}}p{{color:#5f6e68}}
.scroll{{overflow:auto;background:#fff;border-radius:16px;padding:12px}}table{{border-collapse:collapse;font-size:13px;width:100%}}
th,td{{padding:8px 10px;border-bottom:1px solid #e5e8e6;white-space:nowrap;text-align:right}}td:nth-child(-n+3),th:nth-child(-n+3){{text-align:left}}
th{{background:#eef4f1;position:sticky;top:0;cursor:pointer}}</style></head><body>
<h1>{html.escape(title)}</h1><p>{html.escape(note)}</p><div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<script>document.querySelectorAll('th').forEach((th,i)=>th.onclick=()=>{{const tb=th.closest('table').tBodies[0],rs=[...tb.rows],d=th.dataset.d=th.dataset.d==='1'?'-1':'1';
rs.sort((a,b)=>{{const x=a.cells[i].textContent,y=b.cells[i].textContent,nx=parseFloat(x),ny=parseFloat(y);return (isNaN(nx)||isNaN(ny)?x.localeCompare(y,'ko'):nx-ny)*d}});rs.forEach(r=>tb.appendChild(r))}})</script>
</body></html>""", encoding="utf-8")


def main() -> None:
    out_dir = Path(sys.argv[1])
    items = load_items(out_dir)
    deals, cancelled, dupes = clean(items)
    assert len(deals) + cancelled + dupes == len(items)
    rent_items = load_items(out_dir, "rtms_apt_rent")
    rents = None
    if rent_items:
        rents = list({tuple(sorted(i.items())): i for i in rent_items}.values())  # 완전중복 제거
    rows = summarize(deals, rents)
    assert sum(r["거래건수"] for r in rows) == len(deals)
    assert all(r.get("전세가율(%)", "") == "" or 0 < r["전세가율(%)"] < 150 for r in rows)
    with (out_dir / "단지별_요약.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    manifest = json.loads((out_dir / "source_manifest.json").read_text(encoding="utf-8"))
    period = f"{manifest['period'][0]}~{manifest['period'][-1]}"
    note = (f"국토교통부 아파트 매매 실거래가 · {period} · 원본 {len(items)}건 중 해제 {cancelled}건, 완전중복 {dupes}건 제외 → "
            f"{len(deals)}건 / {len(rows)}개 단지")
    if rents is not None:
        note += (f" · 전월세 {len(rents)}건 · 전세가율 = 같은 단지·같은 전용면적의 신규 전세 보증금 중위 ÷ 매매 중위"
                 f"(갱신계약 제외, 각 {MIN_SAMPLE}건 이상일 때만)")
    note += " · 열 제목을 누르면 정렬 · 투자 판단 자료가 아닌 공개 정보 정리"
    write_html(out_dir / "단지별_요약.html", rows, f"{manifest['region']['name']} 아파트 단지별 매매 요약", note)
    print(note)


if __name__ == "__main__":
    main()
