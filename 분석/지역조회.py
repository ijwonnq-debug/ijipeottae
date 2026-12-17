"""새 지역 실거래를 한 번에 받는다: 조회설정 2개 작성 → 5년 매매 / 올해 매매·전월세 → 분양권전매.

사용: python 분석/지역조회.py 2022 2026 "서울 강남구" "서울 금천구" ...
- 지역 이름은 config/region_codes.json(서울) 또는 조회설정/regions_extra.json의 aliases로 찾는다.
- 이미 받은 폴더(validation.json 있음)는 건너뛴다(하루 호출 한도 아끼기).
- 키는 .env(DATA_GO_KR_KEY)에서 읽어 이 프로세스에만 넣고, 어디에도 출력하지 않는다.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import regional_briefing as rb  # noqa: E402


def load_env() -> dict:
    env = dict(os.environ)
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


def find_region(name: str) -> tuple[dict, str]:
    for f in (ROOT / "config/region_codes.json", ROOT / "조회설정/regions_extra.json"):
        try:
            return rb.resolve_region(name, f), f.name
        except rb.BriefingError:
            continue
    raise SystemExit(f"지역을 못 찾음: {name}")


def folder_name(region: dict) -> str:
    """'서울특별시 강남구' → '서울_강남구', '경기도 수원시 영통구' → '수원시_영통구' (기존 폴더 이름과 같게)."""
    toks = region["name"].split()
    return "_".join(["서울"] + toks[1:] if toks[0] == "서울특별시" else toks[1:])


assert folder_name({"name": "서울특별시 강남구"}) == "서울_강남구"
assert folder_name({"name": "경기도 수원시 영통구"}) == "수원시_영통구"


def main() -> None:
    start, end, names = sys.argv[1], sys.argv[2], sys.argv[3:]
    env = load_env()
    for name in names:
        region, region_file = find_region(name)
        base = folder_name(region)
        rel = "../config/region_codes.json" if region_file == "region_codes.json" else region_file
        jobs = [(f"{base}_{start}_{end}", f"{start}01", ["rtms_apt_trade"]),
                (f"{base}_{end}", f"{end}01", ["rtms_apt_trade", "rtms_apt_rent"])]
        for folder, s, services in jobs:
            cfg = ROOT / "조회설정" / f"{folder}.json"
            out = ROOT / "결과" / folder
            if (out / "validation.json").exists():
                print(f"건너뜀(이미 있음): {folder}")
                continue
            cfg.write_text(json.dumps({"region": region["name"], "region_file": rel, "start_month": s,
                                       "end_month": f"{end}12", "services": services}, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"조회: {folder}", flush=True)
            r = subprocess.run([sys.executable, str(ROOT / "tools/regional_briefing.py"), "run", "--config", str(cfg),
                                "--output", str(out), "--mode", "live", "--live-ack", rb.LIVE_ACK],
                               cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
            if r.returncode == 1:  # 키 오류·한도 초과 등: 멈춘다(뒤 지역도 같은 이유로 실패하므로)
                raise SystemExit(f"실패: {folder}\n{r.stderr[-500:]}")
            print(json.loads(r.stdout)["checks"] if r.stdout.strip().startswith("{") else r.stdout[-300:], flush=True)
        hist = ROOT / "결과" / f"{base}_{start}_{end}"
        if not (hist / "raw/rtms_presale_trade.json").exists():
            r = subprocess.run([sys.executable, str(ROOT / "분석/분양권조회.py"), str(hist), region["code"], f"{start}01", f"{end}12"],
                               cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
            print("분양권:", r.stdout.splitlines()[0] if r.stdout else r.stderr[-300:], flush=True)


if __name__ == "__main__":
    main()
