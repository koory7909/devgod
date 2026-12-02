"""사주 계산 웹 서버.

    python server.py            # http://localhost:8000
    PORT=9000 python server.py

GET  /            → web/index.html (입력 폼 + 결과 화면 + 상담 채팅)
GET  /healthz     → 상태 확인
POST /api/saju    → saju_calc.calculate_saju 결과(JSON)
POST /api/chat    → 상담가 '단비'의 답변 (Server-Sent Events 스트림)

상담 기능은 ANTHROPIC_API_KEY 환경변수가 있어야 켜진다.

표준 라이브러리만 사용한다. 실제 서비스에서는 앞단에 HTTPS 프록시(또는 호스팅 플랫폼)를 둔다.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import anthropic

from agent import STOP_MESSAGES, stream_turn
from chat_service import MAX_MESSAGE_CHARS, MAX_TURNS, LimitError, RateLimiter, SessionStore, intro_message
from saju_calc import CITY_LONGITUDE, calculate_saju

WEB_DIR = Path(__file__).parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
}
MAX_BODY = 4096
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"
CHAT_MAX_TOKENS = int(os.environ.get("CHAT_MAX_TOKENS", "8000"))

SESSIONS = SessionStore()
LIMITER = RateLimiter()
_client: anthropic.Anthropic | None = None


def chat_client() -> anthropic.Anthropic | None:
    global _client
    if _client is None and os.environ.get("ANTHROPIC_API_KEY"):
        _client = anthropic.Anthropic(max_retries=2, timeout=120)
    return _client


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
        if path == "/healthz":
            self._send(HTTPStatus.OK, b"ok", "text/plain; charset=utf-8")
            return
        if path == "/api/cities":
            self._json(HTTPStatus.OK, {"cities": list(CITY_LONGITUDE),
                                       "chat_enabled": chat_client() is not None})
            return
        if path not in STATIC:
            self._send(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")
            return
        name, ctype = STATIC[path]
        self._send(HTTPStatus.OK, (WEB_DIR / name).read_bytes(), ctype)

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "요청이 올바르지 않습니다."})
            return None
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = None
        if not isinstance(payload, dict):
            self._json(HTTPStatus.BAD_REQUEST, {"error": "요청 형식이 올바르지 않습니다."})
            return None
        return payload

    def client_ip(self) -> str:
        if TRUST_PROXY and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[0].strip()
        return self.client_address[0]

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/chat":
            payload = self._read_json()
            if payload is not None:
                self.handle_chat(payload)
            return
        if path != "/api/saju":
            self._send(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")
            return
        payload = self._read_json()
        if payload is None:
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

    # ------------------------------------------------------------------ 상담 채팅

    def handle_chat(self, p: dict) -> None:
        client = chat_client()
        if client is None:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "상담 기능이 아직 준비되지 않았어요."})
            return

        question = str(p.get("message") or "").strip()
        if len(question) > MAX_MESSAGE_CHARS:
            self._json(HTTPStatus.BAD_REQUEST, {"error": f"질문은 {MAX_MESSAGE_CHARS}자 이내로 써 주세요."})
            return

        sid = p.get("session_id")
        if sid:
            session = SESSIONS.get(str(sid))
            if session is None:
                self._json(HTTPStatus.GONE, {"error": "상담 시간이 만료됐어요. 사주를 다시 계산해 새 상담을 시작해 주세요."})
                return
            if not question:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "질문을 입력해 주세요."})
                return
            user_text = question
        else:
            try:
                info = validate(p.get("birth") if isinstance(p.get("birth"), dict) else {})
            except ValueError as e:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(e)})
                return
            session = None
            user_text = intro_message(info, question)

        if session is not None and session.turns >= MAX_TURNS:
            self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": f"한 상담에서는 질문을 {MAX_TURNS}번까지 할 수 있어요."})
            return
        try:
            remaining_hour = LIMITER.check_and_count(self.client_ip())
        except LimitError as e:
            self._json(HTTPStatus.TOO_MANY_REQUESTS, {"error": str(e)})
            return

        if session is None:
            session = SESSIONS.create()
        if not session.lock.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"error": "이전 답변이 끝난 뒤에 질문해 주세요."})
            return
        try:
            self._stream_answer(client, session, user_text, remaining_hour)
        finally:
            session.lock.release()

    def _sse(self, obj: dict) -> None:
        self.wfile.write(f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode())
        self.wfile.flush()

    def _stream_answer(self, client, session, user_text: str, remaining_hour: int) -> None:
        self.close_connection = True
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        checkpoint = len(session.messages)
        session.messages.append({"role": "user", "content": user_text})
        ok = False
        try:
            self._sse({"type": "session", "id": session.id})
            for event in stream_turn(client, session.messages, max_tokens=CHAT_MAX_TOKENS):
                if event[0] == "text":
                    self._sse({"type": "text", "text": event[1]})
                elif event[0] == "tool":
                    self._sse({"type": "tool", "name": event[1]})
                elif event[0] == "stop":
                    if event[1] in STOP_MESSAGES:
                        self._sse({"type": "notice", "text": STOP_MESSAGES[event[1]]})
            ok = True
            session.turns += 1
            session.last_used = time.time()
            self._sse({"type": "done", "turns_left": max(0, MAX_TURNS - session.turns),
                       "hourly_left": remaining_hour})
        except (BrokenPipeError, ConnectionResetError):
            pass  # 방문자가 창을 닫았다
        except anthropic.RateLimitError:
            self._safe_sse({"type": "error", "message": "지금 상담이 몰려 있어요. 잠시 후 다시 시도해 주세요."})
        except anthropic.APIConnectionError:
            self._safe_sse({"type": "error", "message": "상담 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요."})
        except anthropic.APIStatusError as e:
            self.log_error("anthropic api error %s", e.status_code)
            self._safe_sse({"type": "error", "message": "답변을 만드는 중 문제가 생겼어요. 잠시 후 다시 시도해 주세요."})
        finally:
            if not ok:
                del session.messages[checkpoint:]  # 실패한 턴은 통째로 되돌린다

    def _safe_sse(self, obj: dict) -> None:
        try:
            self._sse(obj)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt: str, *args) -> None:
        # 생년월일 같은 개인정보가 로그에 남지 않도록 요청 줄만 기록한다.
        print(f"{self.address_string()} {fmt % args}")


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"사주 서버: http://{host}:{port} (상담 기능: {'켜짐' if chat_client() else '꺼짐 - ANTHROPIC_API_KEY 없음'})")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
