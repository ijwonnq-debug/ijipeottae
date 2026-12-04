"""공동주택 단지 목록 + 기본정보 API로 단지별 세대수를 받아 저장한다.

사용: python 분석/세대수조회.py 조회설정/지도_지역.json
산출: 결과/세대수/단지기본정보.json  {kaptCode: {name, addr, households, dongs, ...}}
- 지역마다 시군구코드(summary 폴더의 source_manifest.json)로 단지 목록을 받고, 단지코드마다 기본정보를 받는다.
- 이미 받은 단지코드는 다시 부르지 않는다(하루 호출 한도 아끼기). 지도데이터.py가 이 파일로 세대수를 채운다.
키는 .env(DATA_GO_KR_KEY)에서 읽고, 화면·파일 어디에도 쓰지 않는다.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import regional_briefing as rb  # noqa: E402

LIST_URL = "https://apis.data.go.kr/1613000/AptListService4/getSigunguAptList4"
INFO_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV5/getAphusBassInfoV5"
OUT = ROOT / "결과/세대수/단지기본정보.json"


def key() -> str:
    k = rb.environment_key(dict(os.environ))
    return urllib.parse.unquote(k) if "%" in k else k


def call(url: str, params: dict, k: str) -> dict:
    q = urllib.parse.urlencode({"serviceKey": k, "_type": "json", **params})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"{url}?{q}", timeout=30) as r:
                res = json.loads(r.read().decode("utf-8"))
            err = res.get("OpenAPI_ServiceResponse", {}).get("cmmMsgHeader")  # 200인데 본문이 오류인 경우
            if not err:
                return res
            if attempt < 5:
                time.sleep(20)  # 공동주택 서버가 잠깐씩 끊긴다: 쉬었다 다시
                continue
            if attempt == 5:
                sys.exit(f"공공데이터포털 오류({err.get('errMsg')}, 코드 {err.get('returnReasonCode')}). 잠시 뒤 다시 실행하세요. 받은 만큼은 저장돼 있습니다.")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if "SERVICE_KEY_IS_NOT_REGISTERED" in body:
                sys.exit(f"이 키는 아직 {url.split('/')[-2]} 사용 승인이 반영되지 않았습니다. 승인 후(보통 1~2시간) 다시 실행하세요.")
            if e.code == 429 and attempt < 5:  # 초당 호출 제한: 잠깐 쉬고 다시
                time.sleep(5)
                continue
            if attempt == 5:
                raise RuntimeError(f"{url.split('/')[-1]} HTTP {e.code}: {body[:200].replace(k, '***')}") from None
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
        time.sleep(2)
    raise AssertionError("unreachable")


def items_of(res: dict) -> tuple[list[dict], int]:
    """응답에서 항목 목록과 전체 건수. items가 리스트이거나 {"item": 리스트/하나}인 두 모양을 모두 받는다."""
    body = res.get("response", res).get("body", {})
    it = body.get("items") or body.get("item") or []  # 기본정보 API는 item 하나로 준다
    if isinstance(it, dict) and "item" in it:
        it = it["item"] or []
    if isinstance(it, dict):
        it = [it]
    return it, int(body.get("totalCount") or len(it))


assert items_of({"response": {"body": {"items": {"item": {"kaptCode": "A1"}}, "totalCount": 1}}}) == ([{"kaptCode": "A1"}], 1)
assert items_of({"response": {"body": {"item": {"kaptdaCnt": 10}}}}) == ([{"kaptdaCnt": 10}], 1)
assert items_of({"response": {"body": {"items": [{"kaptCode": "A1"}, {"kaptCode": "A2"}], "totalCount": "2"}}}) == ([{"kaptCode": "A1"}, {"kaptCode": "A2"}], 2)


def count(v) -> int | None:
    """세대수 값: 숫자·'1,234'·'1234.0' 모두 받는다. 없거나 0이면 None."""
    try:
        return int(float(str(v).replace(",", ""))) or None
    except ValueError:
        return None


assert count(1234) == 1234 and count("1,234") == 1234 and count("1234.0") == 1234 and count("") is None and count(None) is None


def sigungu_codes(cfg_path: Path) -> list[str]:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    codes = []
    for r in cfg["regions"]:
        m = json.loads((ROOT / r["summary"] / "source_manifest.json").read_text(encoding="utf-8"))
        codes.append(m["region"]["code"])
    if any(c.startswith("4159") for c in codes):
        codes.append("41590")  # shortcut: 화성 분구(2026) 전 코드로 등록된 단지도 받는다. 단지 목록이 새 구 코드로 다 옮겨지면 빼도 됨
    return list(dict.fromkeys(codes))


def main() -> None:
    k = key()
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    listed = {}
    for code in sigungu_codes(Path(sys.argv[1])):
        page, got = 1, []
        while True:
            items, total = items_of(call(LIST_URL, {"sigunguCode": code, "pageNo": page, "numOfRows": 1000}, k))
            got += items
            if not items or len(got) >= total:
                break
            page += 1
        print(f"시군구 {code}: 단지 {len(got)}곳")
        for it in got:
            listed[it["kaptCode"]] = it
    todo = [c for c in listed if c not in saved or saved[c]["households"] is None]
    print(f"기본정보 새로 받을 단지 {len(todo)}곳 (이미 받은 {len(listed) - len(todo)}곳)")
    for i, code in enumerate(todo, 1):
        time.sleep(0.3)  # 개발계정 초당 호출 제한
        items, _ = items_of(call(INFO_URL, {"kaptCode": code}, k))
        info = items[0] if items else {}
        saved[code] = {"name": info.get("kaptName") or listed[code].get("kaptName", ""),
                       "addr": info.get("kaptAddr", ""), "road": info.get("doroJuso", ""),
                       "households": count(info.get("kaptdaCnt")),
                       "dongs": info.get("kaptDongCnt"), "saleType": info.get("codeSaleNm", ""),
                       "builder": info.get("kaptBcompany", ""), "useDate": info.get("kaptUsedate", "")}
        if i % 50 == 0:  # 중간 저장: 끊겨도 받은 만큼은 남는다
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  {i}/{len(todo)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {OUT} ({len(saved)}곳, 세대수 있는 곳 {sum(1 for v in saved.values() if v['households'])})")


if __name__ == "__main__":
    main()
