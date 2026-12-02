"""사주 계산 웹 서버.

    python server.py            # http://localhost:8000
    PORT=9000 python server.py

GET  /            → web/index.html (입력 폼 + 결과 화면)
POST /api/saju    → saju_calc.calculate_saju 결과(JSON)

표준 라이브러리만 사용한다. 실제 서비스에서는 앞단에 HTTPS 프록시(또는 호스팅 플랫폼)를 둔다.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from saju_calc import CITY_LONGITUDE, calculate_saju

WEB_DIR = Path(__file__).parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
}
MAX_BODY = 4096
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate(p: dict) -> dict:
    """요청값 검사. 문제가 있으면 ValueError(사용자에게 보여줄 메시지)."""
    birth_date = str(p.get("birth_date", "")).strip()
    if not DATE_RE.match(birth_date):
        raise ValueError("생년월일을 YYYY-MM-DD 형식으로 입력해 주세요.")
    y = int(birth_date[:4])
    if not 1900 <= y <= date.today().year:
        raise ValueError(f"1900년부터 {date.today().year}년 사이의 날짜만 계산할 수 있습니다.")

    calendar = p.get("calendar", "solar")
    if calendar not in ("solar", "lunar"):
        raise ValueError("양력/음력 값이 올바르지 않습니다.")
    if calendar == "solar":
        try:
            date.fromisoformat(birth_date)
        except ValueError:
            raise ValueError("존재하지 않는 날짜입니다.") from None

    birth_time = str(p.get("birth_time") or "").strip()
    if birth_time and not TIME_RE.match(birth_time):
        raise ValueError("태어난 시각을 HH:MM 형식으로 입력해 주세요.")

    gender = p.get("gender")
    if gender not in ("남", "여"):
        raise ValueError("성별을 선택해 주세요.")

    place = p.get("birth_place") or "서울"
    if place not in CITY_LONGITUDE:
        raise ValueError("출생 지역을 목록에서 선택해 주세요.")

    return {
        "birth_date": birth_date,
        "calendar": calendar,
        "is_leap_month": bool(p.get("is_leap_month")) and calendar == "lunar",
        "birth_time": birth_time or None,
        "gender": gender,
        "birth_place": place,
        "yajasi": bool(p.get("yajasi")),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "SajuServer/1.0"

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj: dict) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/cities":
            self._json(HTTPStatus.OK, {"cities": list(CITY_LONGITUDE)})
            return
        if path not in STATIC:
            self._send(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")
            return
        name, ctype = STATIC[path]
        self._send(HTTPStatus.OK, (WEB_DIR / name).read_bytes(), ctype)

    def do_POST(self) -> None:
        if self.path != "/api/saju":
            self._send(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "요청이 올바르지 않습니다."})
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "요청 형식이 올바르지 않습니다."})
            return
        if not isinstance(payload, dict):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "요청 형식이 올바르지 않습니다."})
            return
        try:
            params = validate(payload)
            result = calculate_saju(**params)
        except ValueError as e:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
            return
        except Exception:  # noqa: BLE001 — 계산 라이브러리 예외를 사용자에게 그대로 노출하지 않는다
            self.log_error("calculation failed for %s", self.path)
            self._json(HTTPStatus.BAD_REQUEST, {"error": "입력한 날짜로 계산할 수 없습니다. 날짜(특히 음력 윤달)를 확인해 주세요."})
            return
        self._json(HTTPStatus.OK, result)

    def log_message(self, fmt: str, *args) -> None:
        # 생년월일 같은 개인정보가 로그에 남지 않도록 요청 줄만 기록한다.
        print(f"{self.address_string()} {fmt % args}")


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"사주 계산 서버: http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
