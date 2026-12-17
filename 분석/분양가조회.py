"""청약홈 APT 분양공고와 주택형별 분양가를 받아 결과/분양가/청약홈_분양가.json으로 저장.
regional_briefing.py의 요청·오류 마스킹 함수를 재사용한다(기존 도구 파일은 수정하지 않음).

사용: python 분석/분양가조회.py <시작 YYYYMMDD> <종료 YYYYMMDD> <주소 키워드...>
예:   python 분석/분양가조회.py 20190101 20261231 오산시 화성시 수원시 서울특별시
필요: 공공데이터포털 '한국부동산원_청약홈 분양정보 조회 서비스'(15098547) 활용신청 승인.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import regional_briefing as rb  # noqa: E402

BASE = "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/"
AREAS = ("100", "410")  # 청약홈 공급지역 코드: 서울, 경기


def get_all(operation: str, key: str, cond: dict) -> list[dict]:
    rows, page = [], 1
    while True:
        payload = rb.request_bytes(rb.keyed_url(BASE + operation, key, {"page": page, "perPage": 1000, "returnType": "JSON", **cond}))
        got, total = rb.parse_applyhome_json(payload)
        rows += got
        if not got or len(rows) >= int(total or 0):
            return rows
        page += 1


def main() -> None:
    start, end, keywords = sys.argv[1], sys.argv[2], sys.argv[3:]
    key = rb.environment_key(dict(os.environ))
    try:
        notices = [n for a in AREAS for n in get_all("getAPTLttotPblancDetail", key, {"cond[SUBSCRPT_AREA_CODE::EQ]": a,
                                                          "cond[RCRIT_PBLANC_DE::GTE]": start, "cond[RCRIT_PBLANC_DE::LTE]": end})]
        picked = [n for n in notices if any(k in (n.get("HSSPLY_ADRES") or "") for k in keywords)]
        out = []
        for n in picked:
            models = get_all("getAPTLttotPblancMdl", key, {"cond[HOUSE_MANAGE_NO::EQ]": n["HOUSE_MANAGE_NO"]})
            # HOUSE_TY 예: "084.9800A" → 전용 84.98㎡
            types = [{"type": m.get("HOUSE_TY", ""), "area": float(re.match(r"[\d.]+", str(m.get("HOUSE_TY", "0"))).group()),
                      "households": m.get("SUPLY_HSHLDCO"), "topAmount": int(str(m.get("LTTOT_TOP_AMOUNT") or "0").replace(",", "") or 0)}
                     for m in models]
            out.append({"manageNo": n["HOUSE_MANAGE_NO"], "name": n.get("HOUSE_NM", ""), "address": n.get("HSSPLY_ADRES", ""),
                        "noticeDate": n.get("RCRIT_PBLANC_DE", ""), "households": n.get("TOT_SUPLY_HSHLDCO"), "types": types})
    except rb.BriefingError as exc:
        print("ERROR:", rb.sanitize_error(exc), "← 401이면 청약홈 분양정보 API 활용신청(승인)이 필요합니다.")
        sys.exit(1)
    assert all(t["topAmount"] > 0 for o in out for t in o["types"] if t["type"]), "분양가(LTTOT_TOP_AMOUNT)가 비어 있는 주택형이 있습니다."
    target = Path("결과/분양가/청약홈_분양가.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"source": "한국부동산원 청약홈 분양정보 조회 서비스", "range": [start, end], "keywords": keywords,
                                  "complexes": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"공고 {len(notices)}건 중 {keywords} {len(out)}건 · 주택형 {sum(len(o['types']) for o in out)}개 → {target}")


if __name__ == "__main__":
    main()
