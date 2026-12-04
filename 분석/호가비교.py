"""스크린샷에서 옮긴 호가(호가_추출.csv)를 같은 단지·같은 전용면적의 분양권/입주권 실거래 중위값과 비교한다.

사용: python 분석/호가비교.py <결과폴더> <호가_추출.csv> <단지명 키워드> <기준 시작일 YYYYMMDD>
산출: <결과폴더>/호가_실거래_비교.csv, 호가_실거래_비교.html
원칙: 호가와 실거래를 섞어 평균내지 않는다. '실거래 대비 몇 % 높다/낮다'만 표시한다.
"""
import csv
import html
import json
import statistics
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MIN_SAMPLE = 3
KIND = {"": "분양권", "분": "분양권", "입": "입주권"}


def load_presale(out_dir: Path, keyword: str, since: str) -> list[dict]:
    raw = json.loads((out_dir / "raw" / "rtms_presale_trade.json").read_text(encoding="utf-8"))
    rows = []
    for response in raw["responses"]:
        for it in ET.fromstring(response["body"].encode("utf-8")).findall(".//items/item"):
            d = {c.tag: (c.text or "").strip() for c in it}
            date = d["dealYear"] + d["dealMonth"].zfill(2) + d["dealDay"].zfill(2)
            if keyword in d["aptNm"].replace(" ", "") and d.get("cdealType") != "O" and date >= since:
                d["date"] = date
                rows.append(d)
    return list({tuple(sorted(r.items())): r for r in rows}.values())


def benchmark(deals: list[dict], area: float, kind: str) -> dict:
    sample = [d for d in deals if round(float(d["excluUseAr"])) == round(area) and KIND.get(d.get("ownershipGbn", ""), "기타") == kind]
    prices = sorted(int(d["dealAmount"].replace(",", "")) for d in sample)
    last = max(sample, key=lambda d: d["date"]) if sample else None
    return {
        "n": len(prices),
        "median": statistics.median(prices) if prices else None,
        "range": f"{prices[0]:,}~{prices[-1]:,}" if prices else "",
        "last": f"{last['date'][:4]}-{last['date'][4:6]}-{last['date'][6:]} {int(last['dealAmount'].replace(',', '')):,} ({last['floor']}층)" if last else "",
    }


def main() -> None:
    out_dir, listing_csv, keyword, since = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    deals = load_presale(out_dir, keyword.replace(" ", ""), since)
    listings = list(csv.DictReader(listing_csv.open(encoding="utf-8")))
    rows = []
    for l in listings:
        area, low, high = float(l["전용㎡"]), int(l["호가하한(만원)"]), int(l["호가상한(만원)"])
        kind = "입주권" if l["조합원표시"] == "Y" else "분양권"
        b = benchmark(deals, area, kind)
        enough = b["n"] >= MIN_SAMPLE
        rows.append({
            "번호": l["번호"], "동": l["동"], "전용㎡": f"{area}{l['타입']}", "층": f"{l['층']}/{l['총층']}", "향": l["향"],
            "구분(호가)": kind, "호가(만원)": f"{low:,}" if low == high else f"{low:,}~{high:,}",
            "비교 기준": f"{kind} 실거래 · 전용 {round(area)}㎡대",
            "실거래 건수": b["n"], "실거래 중위(만원)": f"{b['median']:,.0f}" if b["median"] else "",
            "실거래 범위(만원)": b["range"], "가장 최근 실거래": b["last"],
            "실거래 대비 호가 하한(%)": f"{(low / b['median'] - 1) * 100:+.1f}" if enough else "표본 부족",
            "확인매물일": l["확인매물일"], "메모": l["메모"], "출처": f"{l['출처']} 캡처({l['캡처파일']})",
        })
    assert len(rows) == len(listings)
    fields = list(rows[0])
    target = out_dir / "호가_실거래_비교.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    period = f"{since[:4]}-{since[4:6]}-{since[6:]} 이후"
    note = (f"호가: 사용자가 캡처한 포털 화면 {len(rows)}건 · 실거래: 국토교통부 아파트 분양권전매 실거래가, {period}, 해제 거래 제외, "
            f"같은 전용면적대 {MIN_SAMPLE}건 이상일 때만 % 계산 · 조합원 표시 매물은 입주권 실거래와 비교 · "
            "호가 범위는 하한으로 계산 · 싸다/비싸다 판단이 아닌 차이 표시")
    head = "".join(f"<th>{html.escape(c)}</th>" for c in fields)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c]))}</td>" for c in fields) + "</tr>" for r in rows)
    (out_dir / "호가_실거래_비교.html").write_text(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(keyword)} 호가·실거래 비교</title>
<style>body{{font-family:'Noto Sans KR',sans-serif;margin:32px;color:#1d2824;background:#f4f1eb}}p{{color:#5f6e68;max-width:1100px}}
.scroll{{overflow:auto;background:#fff;border-radius:16px;padding:12px}}table{{border-collapse:collapse;font-size:13px}}
th,td{{padding:8px 10px;border-bottom:1px solid #e5e8e6;white-space:nowrap;text-align:left}}th{{background:#eef4f1;cursor:pointer;position:sticky;top:0}}</style></head><body>
<h1>{html.escape(keyword)} 호가·실거래 비교</h1><p>{html.escape(note)}</p><div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<script>document.querySelectorAll('th').forEach((th,i)=>th.onclick=()=>{{const tb=th.closest('table').tBodies[0],rs=[...tb.rows],d=th.dataset.d=th.dataset.d==='1'?'-1':'1';
rs.sort((a,b)=>{{const x=a.cells[i].textContent.replace(/,/g,''),y=b.cells[i].textContent.replace(/,/g,''),nx=parseFloat(x),ny=parseFloat(y);return (isNaN(nx)||isNaN(ny)?x.localeCompare(y,'ko'):nx-ny)*d}});rs.forEach(r=>tb.appendChild(r))}})</script>
</body></html>""", encoding="utf-8")
    print(note)
    for r in rows:
        print(r["번호"], r["전용㎡"], r["층"], r["구분(호가)"], r["호가(만원)"], r["실거래 건수"], r["실거래 중위(만원)"], r["실거래 대비 호가 하한(%)"])


if __name__ == "__main__":
    main()
