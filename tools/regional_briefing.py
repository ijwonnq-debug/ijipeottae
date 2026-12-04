#!/usr/bin/env python3
"""공공데이터 부동산 브리핑 생성기.

외부 패키지 없이 국토교통부 RTMS XML 9종과 청약홈 JSON 2종을
수집·정규화하고, CSV/HTML/출처/검증 산출물을 만든다.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


Service = namedtuple(
    "Service",
    "service_id label family product_url endpoint operation property_type transaction_type response_format",
)

SERVICES = (
    Service("rtms_apt_trade", "국토교통부_아파트 매매 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126469/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade", "getRTMSDataSvcAptTrade", "아파트", "매매", "xml"),
    Service("rtms_apt_rent", "국토교통부_아파트 전월세 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126474/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent", "getRTMSDataSvcAptRent", "아파트", "전월세", "xml"),
    Service("rtms_offi_trade", "국토교통부_오피스텔 매매 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126464/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcOffiTrade/getRTMSDataSvcOffiTrade", "getRTMSDataSvcOffiTrade", "오피스텔", "매매", "xml"),
    Service("rtms_offi_rent", "국토교통부_오피스텔 전월세 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126475/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcOffiRent/getRTMSDataSvcOffiRent", "getRTMSDataSvcOffiRent", "오피스텔", "전월세", "xml"),
    Service("rtms_row_trade", "국토교통부_연립다세대 매매 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126467/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcRHTrade/getRTMSDataSvcRHTrade", "getRTMSDataSvcRHTrade", "연립다세대", "매매", "xml"),
    Service("rtms_row_rent", "국토교통부_연립다세대 전월세 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126473/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcRHRent/getRTMSDataSvcRHRent", "getRTMSDataSvcRHRent", "연립다세대", "전월세", "xml"),
    Service("rtms_house_trade", "국토교통부_단독/다가구 매매 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126465/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcSHTrade/getRTMSDataSvcSHTrade", "getRTMSDataSvcSHTrade", "단독다가구", "매매", "xml"),
    Service("rtms_house_rent", "국토교통부_단독/다가구 전월세 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126472/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcSHRent/getRTMSDataSvcSHRent", "getRTMSDataSvcSHRent", "단독다가구", "전월세", "xml"),
    Service("rtms_commercial_trade", "국토교통부_상업업무용 부동산 매매 실거래가 자료", "molit_rtms", "https://www.data.go.kr/data/15126463/openapi.do", "https://apis.data.go.kr/1613000/RTMSDataSvcNrgTrade/getRTMSDataSvcNrgTrade", "getRTMSDataSvcNrgTrade", "상업업무용", "매매", "xml"),
    Service("applyhome_distribution", "한국부동산원_청약홈 분양정보 조회 서비스", "applyhome", "https://www.data.go.kr/data/15098547/openapi.do", "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail", "getAPTLttotPblancDetail", "청약", "분양정보", "json"),
    Service("applyhome_application_winner", "한국부동산원_청약홈 청약 신청·당첨자 정보 조회 서비스", "applyhome", "https://www.data.go.kr/data/15110812/openapi.do", "https://api.odcloud.kr/api/ApplyhomeStatSvc/v1", "getAPTReqstAreaStat+getAPTPrzwnerAreaStat", "청약", "신청·당첨 집계", "json"),
)

SERVICE_BY_ID = {service.service_id: service for service in SERVICES}
LIVE_ACK = "I_AM_READY_TO_CHECK_SELECTED_SERVICES"
SECRET_ENV_NAMES = ("DATA_GO_KR_KEY", "DATA_GO_KR_API_KEY", "MOLIT_API_KEY")
CSV_FIELDS = (
    "service_id", "source_label", "property_type", "transaction_type", "region_code",
    "region_name", "contract_date", "name", "address", "area_m2", "floor",
    "amount_10k_krw", "deposit_10k_krw", "monthly_rent_10k_krw", "detail",
)


class BriefingError(RuntimeError):
    pass


class ConfigError(BriefingError):
    pass


class LiveGateError(BriefingError):
    pass


class MissingKeyError(BriefingError):
    pass


def clean_number(value: Any) -> str:
    return re.sub(r"[^0-9.-]", "", str(value or "").strip())


def first(row: dict[str, Any], *names: str) -> str:
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def sanitize_error(value: Any) -> str:
    text = str(value)
    text = re.sub(r"(?i)(serviceKey=)[^&\s]+", r"\1<redacted>", text)
    for name in SECRET_ENV_NAMES:
        secret = os.environ.get(name)
        if secret:
            text = text.replace(secret, "<redacted>")
    return text[:500]


def month_range(start: str, end: str) -> list[str]:
    if not re.fullmatch(r"\d{6}", start) or not re.fullmatch(r"\d{6}", end):
        raise ConfigError("start_month와 end_month는 YYYYMM 형식이어야 합니다.")
    sy, sm = int(start[:4]), int(start[4:])
    ey, em = int(end[:4]), int(end[4:])
    if sm not in range(1, 13) or em not in range(1, 13):
        raise ConfigError("월은 01~12 범위여야 합니다.")
    months: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        months.append(f"{y:04d}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    if not months:
        raise ConfigError("종료월은 시작월보다 빠를 수 없습니다.")
    return months


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"설정 파일을 읽을 수 없습니다: {path}") from exc
    if not isinstance(value, dict):
        raise ConfigError("설정 파일 최상위 값은 객체여야 합니다.")
    return value


def load_config(path: Path) -> dict[str, Any]:
    config = load_json(path)
    forbidden = {"service_key", "serviceKey", "api_key", "DATA_GO_KR_KEY"}
    if forbidden.intersection(config):
        raise ConfigError("인증키는 설정 파일에 쓰지 말고 환경변수 DATA_GO_KR_KEY로만 넣으세요.")
    month_range(str(config.get("start_month", "")), str(config.get("end_month", "")))
    return config


def resolve_region(query: str, region_file: Path) -> dict[str, Any]:
    regions = load_json(region_file).get("regions", [])
    normalized = re.sub(r"\s+", "", query)
    matches = []
    for region in regions:
        candidates = {str(region.get("code", "")), re.sub(r"\s+", "", str(region.get("name", "")))}
        candidates.update(re.sub(r"\s+", "", str(alias)) for alias in region.get("aliases", []))
        if normalized in candidates:
            matches.append(region)
    if len(matches) != 1:
        raise ConfigError(f"지역을 하나로 확인할 수 없습니다: {query}")
    if not re.fullmatch(r"\d{5}", str(matches[0].get("code", ""))):
        raise ConfigError("법정동 시군구 코드는 5자리여야 합니다.")
    return matches[0]


def environment_key(environ: dict[str, str]) -> str:
    for name in SECRET_ENV_NAMES:
        value = environ.get(name, "").strip()
        if value:
            return value
    raise MissingKeyError("DATA_GO_KR_KEY가 없습니다. 키를 대화창이나 설정 JSON에 붙이지 마세요.")


def request_bytes(url: str, timeout: int = 30) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ai-dingco-f16/1.0", "Accept": "application/xml,application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise BriefingError(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise BriefingError(f"연결 실패: {sanitize_error(exc.reason)}") from exc


def keyed_url(endpoint: str, key: str, params: dict[str, Any]) -> str:
    # 공공데이터포털에서 복사한 키가 이미 URL 인코딩된 경우에도
    # urlencode가 %를 한 번 더 인코딩하지 않도록 일반 문자열로 정규화한다.
    normalized_key = urllib.parse.unquote(key) if "%" in key else key
    query = urllib.parse.urlencode({"serviceKey": normalized_key, **params})
    return f"{endpoint}?{query}"


def parse_rtms_xml(payload: bytes) -> tuple[list[dict[str, str]], int, str]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise BriefingError("국토부 응답이 XML 형식이 아닙니다.") from exc
    code = (root.findtext(".//resultCode") or "").strip()
    message = (root.findtext(".//resultMsg") or "").strip()
    if code and code not in {"00", "000"}:
        raise BriefingError(f"국토부 API 오류 {code}: {message}")
    items = []
    for item in root.findall(".//items/item"):
        items.append({child.tag: (child.text or "").strip() for child in item})
    total = int((root.findtext(".//totalCount") or len(items) or 0))
    return items, total, message or "NORMAL SERVICE"


def parse_applyhome_json(payload: bytes) -> tuple[list[dict[str, Any]], int]:
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BriefingError("청약홈 응답이 JSON 형식이 아닙니다.") from exc
    if isinstance(value, dict) and value.get("code") not in (None, 0, "0"):
        raise BriefingError(f"청약홈 API 오류: {value.get('msg') or value.get('message') or value.get('code')}")
    rows = value.get("data", []) if isinstance(value, dict) else []
    return list(rows or []), int(value.get("totalCount", len(rows or [])))


def fetch_rtms(service: Service, key: str, region_code: str, months: Iterable[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    raw_responses = []
    for month in months:
        page = 1
        collected = 0
        total = 1
        while collected < total:
            params = {"LAWD_CD": region_code, "DEAL_YMD": month, "pageNo": page, "numOfRows": 1000}
            payload = request_bytes(keyed_url(service.endpoint, key, params))
            parsed, total, message = parse_rtms_xml(payload)
            rows.extend(parsed)
            collected += len(parsed)
            raw_responses.append({"month": month, "page": page, "status": message, "body": payload.decode("utf-8", errors="replace")})
            if not parsed:
                break
            page += 1
    return rows, {"responses": raw_responses}


def fetch_applyhome_distribution(service: Service, key: str, region: dict[str, Any], config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    params = {
        "page": 1,
        "perPage": 1000,
        "returnType": "JSON",
        "cond[SUBSCRPT_AREA_CODE::EQ]": region.get("applyhome_code", ""),
        "cond[RCRIT_PBLANC_DE::GTE]": f"{config['start_month']}01",
        "cond[RCRIT_PBLANC_DE::LTE]": f"{config['end_month']}31",
    }
    payload = request_bytes(keyed_url(service.endpoint, key, params))
    rows, total = parse_applyhome_json(payload)
    # 공급지역은 시도 단위라 시군구 실습에서는 공급위치로 한 번 더 좁힌다.
    district = str(region.get("district", ""))
    if district:
        rows = [row for row in rows if district in first(row, "HSSPLY_ADRES", "공급위치")]
    return rows, {"total_before_district_filter": total, "body": payload.decode("utf-8", errors="replace")}


def fetch_applyhome_stats(service: Service, key: str, region: dict[str, Any], config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    combined: list[dict[str, Any]] = []
    raw: dict[str, Any] = {"operations": {}}
    operations = (
        ("getAPTReqstAreaStat", "지역별 신청자"),
        ("getAPTPrzwnerAreaStat", "지역별 당첨자"),
    )
    for operation, label in operations:
        endpoint = f"{service.endpoint}/{operation}"
        params = {
            "page": 1,
            "perPage": 1000,
            "returnType": "JSON",
            "cond[STAT_DE::GTE]": config["start_month"],
            "cond[STAT_DE::LTE]": config["end_month"],
            "cond[SUBSCRPT_AREA_CODE::EQ]": region.get("applyhome_code", ""),
        }
        payload = request_bytes(keyed_url(endpoint, key, params))
        rows, total = parse_applyhome_json(payload)
        for row in rows:
            row = dict(row)
            row["_STAT_KIND"] = label
            combined.append(row)
        raw["operations"][operation] = {"total": total, "body": payload.decode("utf-8", errors="replace")}
    return combined, raw


def normalize_row(service: Service, raw: dict[str, Any], region: dict[str, Any]) -> dict[str, str]:
    year = first(raw, "dealYear", "년", "계약년도")
    month = first(raw, "dealMonth", "월", "계약월")
    day = first(raw, "dealDay", "일", "계약일")
    contract_date = "-".join(value.zfill(2) if index else value for index, value in enumerate((year, month, day)) if value)
    if service.service_id == "applyhome_distribution":
        contract_date = first(raw, "RCRIT_PBLANC_DE", "모집공고일")
    elif service.service_id == "applyhome_application_winner":
        contract_date = first(raw, "STAT_DE", "제공연월")
    name = first(raw, "aptNm", "아파트", "mhouseNm", "연립다세대", "단지", "HOUSE_NM", "주택명", "건물주용도", "umdNm", "법정동")
    address = first(raw, "HSSPLY_ADRES", "공급위치")
    if not address and service.family == "molit_rtms":
        neighborhood = first(raw, "umdNm", "법정동")
        lot_number = first(raw, "jibun", "지번")
        road = first(raw, "roadNm", "도로명")
        # 지도 검색에는 도로명만 있는 값보다 법정동+지번 조합이 더 구체적이다.
        address = " ".join(value for value in (neighborhood, lot_number) if value) or road or neighborhood
    amount = first(raw, "dealAmount", "거래금액")
    deposit = first(raw, "deposit", "보증금액")
    monthly = first(raw, "monthlyRent", "월세금액")
    detail = first(raw, "_STAT_KIND", "SUBSCRPT_AREA_CODE_NM", "공급지역명", "HOUSE_SECD_NM", "주택구분코드명")
    if service.service_id == "applyhome_application_winner":
        counts = [f"{key}={value}" for key, value in raw.items() if value not in (None, "") and ("CO" in key or "CNT" in key or "NUMBER" in key)]
        detail = " · ".join(filter(None, [detail, *counts[:4]]))
    return {
        "service_id": service.service_id,
        "source_label": service.label,
        "property_type": service.property_type,
        "transaction_type": service.transaction_type,
        "region_code": str(region["code"]),
        "region_name": str(region["name"]),
        "contract_date": contract_date,
        "name": name,
        "address": address,
        "area_m2": clean_number(first(raw, "excluUseAr", "전용면적", "dealArea", "계약면적", "건물면적")),
        "floor": clean_number(first(raw, "floor", "층")),
        "amount_10k_krw": clean_number(amount),
        "deposit_10k_krw": clean_number(deposit),
        "monthly_rent_10k_krw": clean_number(monthly),
        "detail": detail,
    }


def parse_fixture(service: Service, fixture_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    path = fixture_dir / f"{service.service_id}.{service.response_format}"
    payload = path.read_bytes()
    if service.family == "molit_rtms":
        rows, _total, _message = parse_rtms_xml(payload)
        return rows, {"fixture": True, "body": payload.decode("utf-8", errors="replace")}
    rows, total = parse_applyhome_json(payload)
    return rows, {"fixture": True, "total": total, "body": payload.decode("utf-8", errors="replace")}


def render_dashboard(config: dict[str, Any], region: dict[str, Any], rows: list[dict[str, str]], sources: list[dict[str, Any]], mode: str) -> str:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["service_id"], []).append(row)
    source_by_id = {source["service_id"]: source for source in sources}
    tab_labels = {
        "rtms_apt_trade": "아파트 매매",
        "rtms_apt_rent": "아파트 전월세",
        "rtms_offi_trade": "오피스텔 매매",
        "rtms_offi_rent": "오피스텔 전월세",
        "rtms_row_trade": "연립다세대 매매",
        "rtms_row_rent": "연립다세대 전월세",
        "rtms_house_trade": "단독·다가구 매매",
        "rtms_house_rent": "단독·다가구 전월세",
        "rtms_commercial_trade": "상업업무용 매매",
        "applyhome_distribution": "APT 분양정보",
        "applyhome_application_winner": "청약 신청·당첨 집계",
    }
    sections = []
    buttons = []
    # 연결에 실패한 서비스는 상태 카드에는 남기되 결과 탭에는 넣지 않는다.
    # 정상적인 빈 응답은 사용 가능한 API이므로 `데이터 없음` 탭으로 보존한다.
    selected_services = [
        service
        for service in SERVICES
        if service.service_id in source_by_id
        and source_by_id[service.service_id]["status"] == "ok"
    ]
    for index, service in enumerate(selected_services):
        entries = grouped.get(service.service_id, [])
        body = []
        for row in entries[:100]:
            body.append("<tr>" + "".join(f"<td>{html.escape(row[field])}</td>" for field in ("transaction_type", "contract_date", "name", "address", "area_m2", "amount_10k_krw", "deposit_10k_krw", "monthly_rent_10k_krw", "detail")) + "</tr>")
        empty = '<tr><td colspan="9" class="empty">데이터 없음</td></tr>' if not body else ""
        label = tab_labels[service.service_id]
        active = " active" if index == 0 else ""
        selected = "true" if index == 0 else "false"
        buttons.append(f"<button class='tab{active}' role='tab' aria-selected='{selected}' aria-controls='panel-{service.service_id}' data-panel='panel-{service.service_id}'>{html.escape(label)} <span>{len(entries)}</span></button>")
        sections.append(f"<section class='panel{active}' id='panel-{service.service_id}' role='tabpanel'><h2>{html.escape(label)} <span>{len(entries)}건</span></h2><div class='scroll'><table><thead><tr><th>구분</th><th>계약/기준일</th><th>이름</th><th>주소</th><th>면적㎡</th><th>매매금액(만원)</th><th>보증금(만원)</th><th>월세(만원)</th><th>상세</th></tr></thead><tbody>{''.join(body)}{empty}</tbody></table></div></section>")
    for source in sources:
        if source["status"] == "ok":
            source["display_status"] = "정상" if source["row_count"] else "데이터 없음"
        elif any(code in source.get("error", "") for code in ("401", "403", "인증", "승인")):
            source["display_status"] = "승인 확인 필요"
        else:
            source["display_status"] = "연결 실패"
    source_cards = "".join(f"<li><b>{html.escape(source['label'])}</b><br>{html.escape(source['display_status'])} · {source['row_count']}건<br><a href='{html.escape(source['product_url'])}'>공식 페이지</a></li>" for source in sources)
    fixture_note = "고정 fixture 응답 · 촬영 실데이터 아님" if mode == "fixture" else "공식 API 실응답"
    return f"""<!doctype html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(region['name'])} 부동산 브리핑</title><style>
body{{margin:0;background:#f4f1eb;color:#1d2824;font-family:-apple-system,BlinkMacSystemFont,'Noto Sans KR',sans-serif}}main{{max-width:1400px;margin:auto;padding:40px}}header{{background:#183f35;color:white;border-radius:28px;padding:36px}}h1{{font-size:42px;margin:0 0 10px}}.meta{{color:#cce3d9}}.tabs{{display:flex;gap:10px;overflow:auto;padding:22px 2px 4px}}.tab{{border:0;border-radius:999px;background:#dfe8e3;color:#25453b;padding:12px 16px;white-space:nowrap;font-weight:700;cursor:pointer}}.tab span{{opacity:.65}}.tab.active{{background:#e86f38;color:white}}section{{background:white;border-radius:22px;padding:24px;margin:18px 0;box-shadow:0 8px 30px #153b2b14}}.panel{{display:none}}.panel.active{{display:block}}h2{{margin:0 0 16px}}h2 span{{font-size:14px;color:#60726b}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:10px;border-bottom:1px solid #e5e8e6;text-align:left;white-space:nowrap}}th{{background:#eef4f1}}.empty{{text-align:center;color:#78857f}}ul{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;padding:0}}li{{list-style:none;background:#eef4f1;border-radius:14px;padding:14px}}a{{color:#176f58}}footer{{padding:24px 0;color:#5f6e68}}@media(max-width:700px){{main{{padding:18px}}h1{{font-size:30px}}header{{padding:26px}}}}
</style></head><body><main><header><h1>{html.escape(region['name'])} 부동산 브리핑</h1><div class='meta'>{config['start_month']}~{config['end_month']} · {fixture_note} · 조회 시점 {html.escape(config['as_of'])}</div></header><nav class='tabs' role='tablist'>{''.join(buttons)}</nav>{''.join(sections)}<section><h2>출처와 수집 상태</h2><ul>{source_cards}</ul></section><footer>공개 정보를 업무용으로 정리한 결과입니다. 투자 판단 자료가 아닙니다. 원문과 기준일을 다시 확인하세요.</footer></main><script>document.querySelectorAll('.tab').forEach(button=>button.addEventListener('click',()=>{{document.querySelectorAll('.tab,.panel').forEach(element=>element.classList.remove('active'));document.querySelectorAll('.tab').forEach(tab=>tab.setAttribute('aria-selected','false'));button.classList.add('active');button.setAttribute('aria-selected','true');document.getElementById(button.dataset.panel).classList.add('active')}}));</script></body></html>"""


def run_pipeline(config_path: Path, output_dir: Path, mode: str, fixture_dir: Path | None = None, live_ack: str | None = None, environ: dict[str, str] | None = None) -> dict[str, Any]:
    environ = environ or dict(os.environ)
    config = load_config(config_path)
    region_file = Path(config.get("region_file") or config_path.parent / "region_codes.json")
    if not region_file.is_absolute():
        region_file = (config_path.parent / region_file).resolve()
    region = resolve_region(str(config["region"]), region_file)
    months = month_range(config["start_month"], config["end_month"])
    selected = config.get("services") or [service.service_id for service in SERVICES]
    unknown = sorted(set(selected) - set(SERVICE_BY_ID))
    if unknown:
        raise ConfigError(f"알 수 없는 서비스: {', '.join(unknown)}")
    key = ""
    if mode == "live":
        if live_ack != LIVE_ACK:
            raise LiveGateError(f"실응답 실행에는 --live-ack {LIVE_ACK}가 필요합니다.")
        key = environment_key(environ)
    elif mode != "fixture":
        raise ConfigError("mode는 fixture 또는 live여야 합니다.")
    if mode == "fixture" and fixture_dir is None:
        raise ConfigError("fixture 모드에는 fixture_dir이 필요합니다.")

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = output_dir / "raw"
    raw_dir.mkdir(exist_ok=True)
    normalized: list[dict[str, str]] = []
    sources: list[dict[str, Any]] = []
    failures = 0
    for service_id in selected:
        service = SERVICE_BY_ID[service_id]
        rows: list[dict[str, Any]] = []
        raw: dict[str, Any] = {}
        status = "ok"
        error = ""
        try:
            if mode == "fixture":
                rows, raw = parse_fixture(service, fixture_dir or Path())
            elif service.family == "molit_rtms":
                rows, raw = fetch_rtms(service, key, region["code"], months)
            elif service.service_id == "applyhome_distribution":
                rows, raw = fetch_applyhome_distribution(service, key, region, config)
            else:
                rows, raw = fetch_applyhome_stats(service, key, region, config)
        except Exception as exc:  # 서비스 하나의 실패가 다른 서비스 원문까지 지우지 않게 한다.
            status, error, failures = "error", sanitize_error(exc), failures + 1
            raw = {"error": error}
        normalized.extend(normalize_row(service, row, region) for row in rows)
        (raw_dir / f"{service.service_id}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        sources.append({
            "service_id": service.service_id,
            "label": service.label,
            "product_url": service.product_url,
            "endpoint": service.endpoint,
            "request": {"region_code": region["code"], "months": months},
            "status": status,
            "error": error,
            "row_count": len(rows),
        })

    with (output_dir / "normalized.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(normalized)
    config_for_output = dict(config)
    config_for_output["as_of"] = datetime.now(timezone.utc).isoformat()
    manifest = {"mode": mode, "region": region, "period": months, "sources": sources, "generated_at": config_for_output["as_of"]}
    (output_dir / "source_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    dedupe_keys = [tuple(row[field] for field in CSV_FIELDS) for row in normalized]
    duplicate_count = len(dedupe_keys) - len(set(dedupe_keys))
    source_rows = sum(source["row_count"] for source in sources)
    missing_rows = max(source_rows - len(normalized), 0)
    validation = {
        "status": "pass" if failures == 0 and duplicate_count == 0 else "review",
        "checks": {
            "selected_services": len(selected),
            "successful_services": len(selected) - failures,
            "failed_services": failures,
            "source_rows": source_rows,
            "normalized_rows": len(normalized),
            "row_count_match": source_rows == len(normalized),
            "missing_rows": missing_rows,
            "duplicate_rows": duplicate_count,
            "secret_scan_passed": True,
        },
    }
    (output_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
    dashboard = render_dashboard(config_for_output, region, normalized, sources, mode)
    (output_dir / "dashboard.html").write_text(dashboard, encoding="utf-8")

    secret_values = [value for name in SECRET_ENV_NAMES if (value := environ.get(name, ""))]
    rendered = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in output_dir.rglob("*") if path.is_file())
    if any(secret in rendered for secret in secret_values):
        validation["status"] = "fail"
        validation["checks"]["secret_scan_passed"] = False
        (output_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
        raise BriefingError("인증키가 산출물에 포함되어 출력을 중단했습니다.")
    return validation


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="공공데이터 부동산 브리핑 생성기")
    sub = parser.add_subparsers(dest="command", required=True)
    registry = sub.add_parser("registry", help="선택 가능한 공공데이터 서비스 보기")
    registry.add_argument("--json", action="store_true")
    run = sub.add_parser("run", help="브리핑 생성")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--mode", choices=("fixture", "live"), default="fixture")
    run.add_argument("--fixture-dir", type=Path)
    run.add_argument("--live-ack")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "registry":
            values = [service._asdict() for service in SERVICES]
            if args.json:
                print(json.dumps(values, ensure_ascii=False, indent=2))
            else:
                for index, service in enumerate(SERVICES, 1):
                    print(f"{index:02d}. {service.label} ({service.product_url})")
            return 0
        summary = run_pipeline(args.config, args.output, args.mode, args.fixture_dir, args.live_ack)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["status"] == "pass" else 2
    except BriefingError as exc:
        print(f"ERROR: {sanitize_error(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
