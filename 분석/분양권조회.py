"""국토교통부 아파트 분양권전매 실거래가(RTMSDataSvcSilvTrade)를 받아 raw/rtms_presale_trade.json으로 저장.
regional_briefing.py의 요청·오류 마스킹 함수를 그대로 재사용한다(기존 도구 파일은 수정하지 않음).
사용: python 분석/분양권조회.py <결과폴더> <시군구코드> <시작YYYYMM> <종료YYYYMM>
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import regional_briefing as rb

ENDPOINT = "https://apis.data.go.kr/1613000/RTMSDataSvcSilvTrade/getRTMSDataSvcSilvTrade"
out, code, start, end = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
svc = rb.Service("rtms_presale_trade", "국토교통부_아파트 분양권전매 실거래가 자료", "molit_rtms", "", ENDPOINT, "getRTMSDataSvcSilvTrade", "아파트분양권", "매매", "xml")
try:
    rows, raw = rb.fetch_rtms(svc, rb.environment_key(dict(os.environ)), code, rb.month_range(start, end))
except rb.BriefingError as exc:
    print("ERROR:", rb.sanitize_error(exc)); sys.exit(1)
(out / "raw" / "rtms_presale_trade.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
print("rows", len(rows)); print("fields", sorted(rows[0]) if rows else [])
