#!/usr/bin/env python3
"""서울 25개 구 아파트 실거래 비교와 카카오맵 대시보드를 만든다.

국토교통부 아파트 매매 API 하나만 사용한다. 최근 기간과 직전 기간의
구별 ㎡당 거래금액 중위값을 비교하고, 비교군보다 낮게 거래된 사례를
별도로 표시한다. 카카오맵 JavaScript 키는 결과 파일에 저장하지 않고
대시보드를 연 브라우저 세션에서만 입력한다.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import regional_briefing as briefing


COMPARISON_FIELDS = (
    "region_code",
    "region_name",
    "previous_transactions",
    "recent_transactions",
    "previous_median_10k_per_m2",
    "recent_median_10k_per_m2",
    "change_pct",
    "comparison_status",
)

BELOW_BENCHMARK_FIELDS = (
    "region_name",
    "contract_date",
    "name",
    "address",
    "area_m2",
    "amount_10k_krw",
    "unit_price_10k_per_m2",
    "benchmark_10k_per_m2",
    "gap_pct",
    "benchmark_group",
    "comparable_transactions",
)


def parse_month(value: str) -> str:
    digits = re.sub(r"[^0-9]", "", value)
    if len(digits) < 6:
        return ""
    return digits[:6]


def number(value: Any) -> float:
    try:
        return float(str(value or "").replace(",", "").strip())
    except ValueError:
        return 0.0


def unit_price(row: dict[str, Any]) -> float:
    amount = number(row.get("amount_10k_krw"))
    area = number(row.get("area_m2"))
    return amount / area if amount > 0 and area > 0 else 0.0


def area_band(area: float) -> str:
    if area < 40:
        return "40㎡ 미만"
    if area < 60:
        return "40~59㎡"
    if area < 85:
        return "60~84㎡"
    return "85㎡ 이상"


def full_address(row: dict[str, Any]) -> str:
    region = str(row.get("region_name", "")).strip()
    address = str(row.get("address", "")).strip()
    if not address:
        return region
    if address.startswith("서울"):
        return address
    return f"{region} {address}".strip()


def summarize_districts(
    rows: Iterable[dict[str, Any]],
    previous_months: set[str],
    recent_months: set[str],
    min_transactions: int = 10,
    expected_regions: Iterable[dict[str, Any]] = (),
) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"previous": [], "recent": []})
    codes: dict[str, str] = {}
    for region in expected_regions:
        name = str(region.get("region_name") or region.get("name") or "")
        if name:
            grouped[name]
            codes[name] = str(region.get("region_code") or region.get("code") or "")
    for row in rows:
        price = unit_price(row)
        if not price:
            continue
        region = str(row.get("region_name", ""))
        codes[region] = str(row.get("region_code", ""))
        month = parse_month(str(row.get("contract_date", "")))
        if month in previous_months:
            grouped[region]["previous"].append(price)
        elif month in recent_months:
            grouped[region]["recent"].append(price)

    summaries = []
    for region, periods in grouped.items():
        previous = periods["previous"]
        recent = periods["recent"]
        previous_median = statistics.median(previous) if previous else 0.0
        recent_median = statistics.median(recent) if recent else 0.0
        enough = len(previous) >= min_transactions and len(recent) >= min_transactions
        change = ((recent_median / previous_median) - 1) * 100 if enough and previous_median else None
        summaries.append(
            {
                "region_code": codes[region],
                "region_name": region,
                "previous_transactions": len(previous),
                "recent_transactions": len(recent),
                "previous_median_10k_per_m2": round(previous_median, 1) if previous_median else "",
                "recent_median_10k_per_m2": round(recent_median, 1) if recent_median else "",
                "change_pct": round(change, 1) if change is not None else "",
                "comparison_status": "비교 가능" if enough else "표본 부족",
            }
        )
    return sorted(
        summaries,
        key=lambda item: (
            item["comparison_status"] != "비교 가능",
            -(float(item["change_pct"]) if item["change_pct"] != "" else -9999),
            item["region_name"],
        ),
    )


def find_below_benchmark(
    rows: Iterable[dict[str, Any]],
    recent_months: set[str],
    threshold_pct: float = -10.0,
    min_complex_comparables: int = 3,
    min_district_comparables: int = 10,
) -> list[dict[str, Any]]:
    valid = [dict(row) for row in rows if unit_price(row)]
    by_complex: dict[tuple[str, str, int], list[float]] = defaultdict(list)
    by_district_band: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in valid:
        region = str(row.get("region_name", ""))
        name = re.sub(r"\s+", "", str(row.get("name", "")))
        area = number(row.get("area_m2"))
        rounded_area = int(round(area / 5.0) * 5)
        price = unit_price(row)
        if name:
            by_complex[(region, name, rounded_area)].append(price)
        by_district_band[(region, area_band(area))].append(price)

    candidates = []
    for row in valid:
        if parse_month(str(row.get("contract_date", ""))) not in recent_months:
            continue
        region = str(row.get("region_name", ""))
        name = re.sub(r"\s+", "", str(row.get("name", "")))
        area = number(row.get("area_m2"))
        rounded_area = int(round(area / 5.0) * 5)
        complex_values = by_complex.get((region, name, rounded_area), [])
        district_values = by_district_band.get((region, area_band(area)), [])
        if len(complex_values) >= min_complex_comparables:
            values = complex_values
            benchmark_group = "같은 단지·유사 면적"
        elif len(district_values) >= min_district_comparables:
            values = district_values
            benchmark_group = f"같은 구·{area_band(area)}"
        else:
            continue
        benchmark = statistics.median(values)
        price = unit_price(row)
        gap = ((price / benchmark) - 1) * 100 if benchmark else 0.0
        if gap > threshold_pct:
            continue
        candidates.append(
            {
                "region_name": region,
                "contract_date": row.get("contract_date", ""),
                "name": row.get("name", ""),
                "address": full_address(row),
                "area_m2": row.get("area_m2", ""),
                "amount_10k_krw": row.get("amount_10k_krw", ""),
                "unit_price_10k_per_m2": round(price, 1),
                "benchmark_10k_per_m2": round(benchmark, 1),
                "gap_pct": round(gap, 1),
                "benchmark_group": benchmark_group,
                "comparable_transactions": len(values),
            }
        )
    return sorted(candidates, key=lambda item: (item["gap_pct"], item["contract_date"]))[:100]


def write_csv(path: Path, fields: tuple[str, ...], rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def script_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def render_dashboard(
    summaries: list[dict[str, Any]],
    below: list[dict[str, Any]],
    previous_label: str,
    recent_label: str,
    min_transactions: int,
    threshold_pct: float,
    generated_at: str,
) -> str:
    comparable = [row for row in summaries if row["comparison_status"] == "비교 가능"]
    rising = sorted(comparable, key=lambda row: float(row["change_pct"]), reverse=True)[:5]
    ranking_rows = "".join(
        f"<tr><td>{index}</td><td>{html.escape(row['region_name'])}</td><td>{row['recent_transactions']}건</td><td>{row['recent_median_10k_per_m2']}</td><td class='{'up' if float(row['change_pct']) > 0 else 'down'}'>{float(row['change_pct']):+.1f}%</td></tr>"
        for index, row in enumerate(rising, 1)
    ) or "<tr><td colspan='5'>거래량 기준을 통과한 구가 없습니다.</td></tr>"
    district_rows = "".join(
        f"<tr><td>{html.escape(row['region_name'])}</td><td>{row['previous_transactions']}</td><td>{row['recent_transactions']}</td><td>{row['previous_median_10k_per_m2'] or '-'}</td><td>{row['recent_median_10k_per_m2'] or '-'}</td><td>{('%.1f%%' % row['change_pct']) if row['change_pct'] != '' else '-'}</td><td>{row['comparison_status']}</td></tr>"
        for row in summaries
    )
    below_rows = "".join(
        f"<tr data-address='{html.escape(row['address'], quote=True)}'><td>{html.escape(row['region_name'])}</td><td>{html.escape(str(row['name']))}</td><td>{row['area_m2']}</td><td>{row['amount_10k_krw']}</td><td>{row['unit_price_10k_per_m2']}</td><td>{row['benchmark_10k_per_m2']}</td><td class='down'>{row['gap_pct']:.1f}%</td><td>{html.escape(row['benchmark_group'])} · {row['comparable_transactions']}건</td><td><button class='locate'>지도</button></td></tr>"
        for row in below[:50]
    ) or "<tr><td colspan='9'>조건을 충족한 거래가 없습니다.</td></tr>"
    return f"""<!doctype html>
<html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>서울 25개 구 아파트 실거래 비교</title><style>
body{{margin:0;background:#f3f1ec;color:#17231f;font-family:-apple-system,BlinkMacSystemFont,'Noto Sans KR',sans-serif}}main{{max-width:1440px;margin:auto;padding:32px}}header{{background:#183f35;color:#fff;border-radius:28px;padding:34px}}h1{{margin:0 0 10px;font-size:40px}}.meta{{color:#cfe2da}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}section{{background:#fff;border-radius:22px;padding:22px;margin:18px 0;box-shadow:0 8px 30px #14382a12}}#map{{height:520px;border-radius:16px;background:#e6ece9;display:flex;align-items:center;justify-content:center}}.map-tools{{display:flex;gap:8px;margin-bottom:12px}}input{{flex:1;padding:12px;border:1px solid #ccd7d2;border-radius:10px}}button{{border:0;border-radius:10px;background:#e96f38;color:#fff;padding:10px 14px;font-weight:700;cursor:pointer}}table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{padding:10px;border-bottom:1px solid #e7eae8;text-align:left}}th{{background:#eef4f1;position:sticky;top:0}}.scroll{{max-height:520px;overflow:auto}}.up{{color:#d84f31;font-weight:800}}.down{{color:#176f9d;font-weight:800}}.marker{{background:#183f35;color:#fff;border-radius:12px;padding:7px 9px;font-size:12px;white-space:nowrap;box-shadow:0 3px 12px #0003}}.marker.up{{background:#d84f31}}.marker.down{{background:#176f9d}}.note{{color:#5c6b65;font-size:13px;line-height:1.6}}@media(max-width:900px){{main{{padding:16px}}.grid{{grid-template-columns:1fr}}h1{{font-size:30px}}}}
</style></head><body><main><header><h1>서울 25개 구 아파트 실거래 비교</h1><div class='meta'>{html.escape(previous_label)} ↔ {html.escape(recent_label)} · ㎡당 거래금액 중위값 · 생성 {html.escape(generated_at)}</div></header>
<div class='grid'><section><h2>어느 구의 거래 중위값이 가장 많이 변했나</h2><table><thead><tr><th>순위</th><th>지역</th><th>최근 거래</th><th>최근 중위값<br>(만원/㎡)</th><th>변화율</th></tr></thead><tbody>{ranking_rows}</tbody></table><p class='note'>각 기간 거래가 {min_transactions}건 이상인 구만 순위를 계산합니다. 상승률은 과거 거래의 변화이며 미래 가격 예측이 아닙니다.</p></section>
<section><h2>카카오맵으로 위치 확인</h2><div class='map-tools'><input id='kakaoKey' type='password' placeholder='카카오 JavaScript 키 — 파일에 저장되지 않음'><button id='loadMap'>지도 불러오기</button></div><div id='map'>키를 입력하면 구별 변화율을 지도에 표시합니다.</div><p class='note'>카카오디벨로퍼스 JavaScript SDK 도메인에 이 화면을 여는 localhost 주소를 먼저 등록해야 합니다.</p></section></div>
<section><h2>서울 구별 전체 비교</h2><div class='scroll'><table><thead><tr><th>지역</th><th>직전 거래</th><th>최근 거래</th><th>직전 중위값</th><th>최근 중위값</th><th>변화율</th><th>판정</th></tr></thead><tbody>{district_rows}</tbody></table></div></section>
<section><h2>비교군 중위값보다 낮게 거래된 사례</h2><div class='scroll'><table><thead><tr><th>지역</th><th>단지</th><th>면적㎡</th><th>거래금액<br>(만원)</th><th>만원/㎡</th><th>비교군 중위값</th><th>차이</th><th>비교 기준</th><th>위치</th></tr></thead><tbody>{below_rows}</tbody></table></div><p class='note'>표시는 비교군 중위값보다 {abs(threshold_pct):.0f}% 이상 낮은 실제 거래입니다. 층·향·상태·특수관계 거래 등 가격 차이의 원인을 반영하지 못하므로 ‘저평가’나 매수 추천으로 해석하지 않습니다.</p></section>
<section><h2>계산 기준</h2><p class='note'>구별 비교는 아파트 매매 실거래의 거래금액을 전용면적으로 나눈 ㎡당 금액의 중위값을 사용합니다. 개별 거래는 우선 같은 단지·5㎡ 단위 유사 면적 거래와 비교하고, 표본이 부족하면 같은 구·면적대 거래와 비교합니다. 원본과 거래일, 비교군 수를 함께 보존합니다.</p></section>
</main><script>
const districts={script_json(comparable)};let map=null,geocoder=null,dealMarker=null;
function loadSdk(key){{const old=document.getElementById('kakaoSdk');if(old) old.remove();const script=document.createElement('script');script.id='kakaoSdk';script.src='https://dapi.kakao.com/v2/maps/sdk.js?appkey='+encodeURIComponent(key)+'&autoload=false&libraries=services';script.onload=()=>kakao.maps.load(initMap);script.onerror=()=>document.getElementById('map').textContent='지도를 불러오지 못했습니다. JavaScript 키와 localhost 도메인 등록을 확인하세요.';document.head.appendChild(script)}}
function initMap(){{const el=document.getElementById('map');el.textContent='';map=new kakao.maps.Map(el,{{center:new kakao.maps.LatLng(37.5665,126.9780),level:9}});geocoder=new kakao.maps.services.Geocoder();districts.forEach(row=>geocoder.addressSearch(row.region_name,(result,status)=>{{if(status!==kakao.maps.services.Status.OK)return;const pos=new kakao.maps.LatLng(result[0].y,result[0].x);const change=Number(row.change_pct);const cls=change>0?'up':change<0?'down':'';new kakao.maps.CustomOverlay({{map,position:pos,content:`<div class="marker ${{cls}}">${{row.region_name.replace('서울특별시 ','')}} ${{change>0?'+':''}}${{change.toFixed(1)}}%</div>`,yAnchor:1}})}}))}}
document.getElementById('loadMap').addEventListener('click',()=>{{const key=document.getElementById('kakaoKey').value.trim();if(!key)return;sessionStorage.setItem('f16KakaoJsKey',key);loadSdk(key)}});const saved=sessionStorage.getItem('f16KakaoJsKey');if(saved)document.getElementById('kakaoKey').value=saved;
document.querySelectorAll('.locate').forEach(button=>button.addEventListener('click',()=>{{if(!map||!geocoder){{alert('카카오맵을 먼저 불러오세요.');return}}const address=button.closest('tr').dataset.address;geocoder.addressSearch(address,(result,status)=>{{if(status!==kakao.maps.services.Status.OK){{alert('주소의 지도 위치를 찾지 못했습니다.');return}}const pos=new kakao.maps.LatLng(result[0].y,result[0].x);if(dealMarker)dealMarker.setMap(null);dealMarker=new kakao.maps.Marker({{map,position:pos}});map.setLevel(4);map.panTo(pos)}})}}));
</script></body></html>"""


def collect_seoul_rows(
    region_file: Path,
    months: list[str],
    output_dir: Path,
    live_ack: str | None,
    environ: dict[str, str] | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    if live_ack != briefing.LIVE_ACK:
        raise briefing.LiveGateError(f"실응답 확인에는 --live-ack {briefing.LIVE_ACK}가 필요합니다.")
    key = briefing.environment_key(environ or dict(os.environ))
    regions = [region for region in briefing.load_json(region_file).get("regions", []) if str(region.get("name", "")).startswith("서울")]
    if len(regions) != 25:
        raise briefing.ConfigError(f"서울 25개 구가 필요하지만 {len(regions)}개를 찾았습니다.")
    service = briefing.SERVICE_BY_ID["rtms_apt_trade"]
    raw_dir = output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    normalized: list[dict[str, str]] = []
    sources: list[dict[str, Any]] = []
    for region in regions:
        try:
            rows, raw = briefing.fetch_rtms(service, key, str(region["code"]), months)
            normalized.extend(briefing.normalize_row(service, row, region) for row in rows)
            status, error = "ok", ""
        except Exception as exc:
            raw = {"error": briefing.sanitize_error(exc)}
            status, error = "error", briefing.sanitize_error(exc)
        (raw_dir / f"{region['code']}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        sources.append({"region_code": region["code"], "region_name": region["name"], "status": status, "error": error})
    return normalized, sources


def run(args: argparse.Namespace) -> dict[str, Any]:
    previous_months = set(briefing.month_range(args.previous_start, args.previous_end))
    recent_months = set(briefing.month_range(args.recent_start, args.recent_end))
    if previous_months & recent_months:
        raise briefing.ConfigError("직전 기간과 최근 기간은 겹치지 않아야 합니다.")
    months = sorted(previous_months | recent_months)
    args.output.mkdir(parents=True, exist_ok=True)
    rows, sources = collect_seoul_rows(args.region_file, months, args.output, args.live_ack)
    if not rows:
        raise briefing.BriefingError("사용 가능한 아파트 매매 응답이 없어 비교를 만들 수 없습니다.")
    summaries = summarize_districts(rows, previous_months, recent_months, args.min_transactions, sources)
    below = find_below_benchmark(rows, recent_months, args.threshold_pct)
    generated_at = datetime.now(timezone.utc).isoformat()
    write_csv(args.output / "seoul_transactions.csv", briefing.CSV_FIELDS, rows)
    write_csv(args.output / "district_comparison.csv", COMPARISON_FIELDS, summaries)
    write_csv(args.output / "below_benchmark.csv", BELOW_BENCHMARK_FIELDS, below)
    service = briefing.SERVICE_BY_ID["rtms_apt_trade"]
    (args.output / "source_manifest.json").write_text(json.dumps({"service": service.service_id, "label": service.label, "product_url": service.product_url, "months": months, "sources": sources, "generated_at": generated_at}, ensure_ascii=False, indent=2), encoding="utf-8")
    dashboard = render_dashboard(summaries, below, f"{args.previous_start}~{args.previous_end}", f"{args.recent_start}~{args.recent_end}", args.min_transactions, args.threshold_pct, generated_at)
    (args.output / "comparison_dashboard.html").write_text(dashboard, encoding="utf-8")
    return {
        "status": "pass" if all(source["status"] == "ok" for source in sources) else "review",
        "successful_districts": sum(source["status"] == "ok" for source in sources),
        "comparable_districts": sum(row["comparison_status"] == "비교 가능" for row in summaries),
        "below_benchmark_deals": len(below),
        "output": str(args.output),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="서울 25개 구 아파트 실거래 비교")
    parser.add_argument("--region-file", type=Path, required=True)
    parser.add_argument("--previous-start", required=True, help="직전 기간 시작월 YYYYMM")
    parser.add_argument("--previous-end", required=True, help="직전 기간 종료월 YYYYMM")
    parser.add_argument("--recent-start", required=True, help="최근 기간 시작월 YYYYMM")
    parser.add_argument("--recent-end", required=True, help="최근 기간 종료월 YYYYMM")
    parser.add_argument("--min-transactions", type=int, default=10)
    parser.add_argument("--threshold-pct", type=float, default=-10.0)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--live-ack")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        summary = run(build_parser().parse_args(argv))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["status"] == "pass" else 2
    except briefing.BriefingError as exc:
        print(f"ERROR: {briefing.sanitize_error(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
