"""지도 화면(카카오 주소 검색)이 찾은 단지 좌표를 받아 결과/지도/coords.js로 저장하는 작은 로컬 서버.

사용: python 분석/좌표받기.py   (127.0.0.1:8765, 지도 화면 localhost:8000에서만 받음)
- 카카오 키는 브라우저 지도 키(JS 키)만 있어서, 좌표 찾기는 브라우저에서 하고 저장만 여기서 한다.
- 받는 값: {"주소": [위도, 경도], ...}. 서비스 지역 범위를 벗어난 좌표는 버린다.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "결과/지도/coords.js"
ORIGIN = "http://localhost:8000"


def valid(addr, pos) -> bool:
    return (isinstance(addr, str) and addr.startswith(("경기도 ", "서울특별시 ")) and isinstance(pos, list) and len(pos) == 2
            and 36.9 < pos[0] < 37.8 and 126.6 < pos[1] < 127.3)  # 오산·화성·수원·서울을 넉넉히 감싸는 범위


assert valid("서울특별시 강남구 개포동 12", [37.48, 127.05])
assert valid("경기도 오산시 원동 830", [37.15, 127.07]) and not valid("경기도 오산시 원동 830", [35.1, 129.0])


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", ORIGIN)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def do_POST(self):
        if self.headers.get("Origin") != ORIGIN or int(self.headers.get("Content-Length", 0)) > 2_000_000:
            self.send_response(403); self.end_headers(); return
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        old = json.loads(OUT.read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";")) if OUT.exists() else {}
        good = {a: [round(p[0], 6), round(p[1], 6)] for a, p in data.items() if valid(a, p)}
        old.update(good)
        OUT.write_text("window.COORDS = " + json.dumps(old, ensure_ascii=False) + ";\n", encoding="utf-8")
        body = json.dumps({"saved": len(good), "total": len(old)}).encode()
        self.send_response(200); self._cors(); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("좌표 받는 중: http://127.0.0.1:8765", flush=True)
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
