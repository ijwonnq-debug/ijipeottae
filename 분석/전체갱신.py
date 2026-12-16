"""받아 둔 실거래 자료로 지도·리포트 자료를 순서대로 한 번에 다시 만든다 (매달 1번).

사용: python 분석/전체갱신.py            → 모두 실행 + 화면 파일의 ?v= 값을 오늘 날짜로 바꿈(휴대폰이 새 자료를 받게)
      python 분석/전체갱신.py --dry      → 실행할 순서만 보여 줌
먼저 할 일: 실거래 조회(지역별 자료 받기)는 따로 한다. 이 스크립트는 받아 둔 파일만 쓴다.
따로 할 일(인터넷·키 필요, 가끔): 분석/분양가조회.py, 분석/세대수조회.py
"""
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = "조회설정/지도_지역.json"
MAP = ROOT / "결과/지도"
# 순서가 중요: 층 계수 → 동 차이 → 점수(층·동 계수를 읽음), 상대가치 → 상승속도(valuation.js를 읽음)
AFTER_SUMMARY = ["지도데이터", "층프리미엄", "동프리미엄", "이집어때점수", "상대가치", "상승속도", "분양권프리미엄"]
NO_CFG = {"상승속도"}
DATA_JS = ["complexes", "score", "valuation", "momentum", "presale", "coords"]  # 자료가 바뀌면 ?v= 를 바꿀 파일


def steps() -> list[list[str]]:
    cfg = json.loads((ROOT / CFG).read_text(encoding="utf-8"))
    run = [["단지요약", r["summary"]] for r in cfg["regions"]]
    return run + [[s] if s in NO_CFG else [s, CFG] for s in AFTER_SUMMARY]


def bump(html: str, v: str) -> str:
    """complexes.js?v=20261207a 같은 자료 파일 버전을 v로 바꾼다."""
    return re.sub(rf"\b({'|'.join(DATA_JS)})\.js\?v=[0-9a-z]+", rf"\1.js?v={v}", html)


assert bump('<script src="score.js?v=20261207b"></script><script src="combo.js?v=1a">', "20270101a") \
    == '<script src="score.js?v=20270101a"></script><script src="combo.js?v=1a">'


def main() -> None:
    dry = "--dry" in sys.argv
    for i, (name, *args) in enumerate(steps(), 1):
        cmd = [sys.executable, str(ROOT / "분석" / f"{name}.py"), *args]
        print(f"[{i}] {name} {' '.join(args)}", flush=True)
        if not dry:
            subprocess.run(cmd, cwd=ROOT, check=True)  # 하나라도 실패하면 멈춘다(뒤 단계가 옛 자료와 섞이지 않게)
    if dry:
        return
    v = date.today().strftime("%Y%m%d") + "u"
    for page in MAP.glob("*.html"):
        old = page.read_text(encoding="utf-8")
        new = bump(old, v)
        if new != old:
            page.write_text(new, encoding="utf-8")
            print(f"?v={v} → {page.name}")
    print("끝. 브라우저로 지도·리포트를 열어 확인한 뒤 커밋·푸시하세요.")


if __name__ == "__main__":
    main()
