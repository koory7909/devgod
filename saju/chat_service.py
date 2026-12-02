"""웹 상담용 세션 저장소와 사용량 제한.

서버 프로세스 하나의 메모리에 보관한다(재시작하면 진행 중인 상담은 사라진다).
여러 인스턴스로 늘릴 때는 Redis 같은 공용 저장소로 바꿔야 한다.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field

SESSION_TTL = int(os.environ.get("SESSION_TTL_SECONDS", str(2 * 3600)))
MAX_SESSIONS = int(os.environ.get("MAX_SESSIONS", "2000"))
MAX_TURNS = int(os.environ.get("MAX_TURNS_PER_SESSION", "12"))      # 상담 한 건당 질문 수
RATE_PER_HOUR = int(os.environ.get("RATE_PER_HOUR", "20"))         # IP 하나가 한 시간에 보낼 수 있는 질문 수
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "500"))            # 사이트 전체 하루 질문 수 (비용 상한)
MAX_MESSAGE_CHARS = int(os.environ.get("MAX_MESSAGE_CHARS", "500"))


class LimitError(Exception):
    """사용자에게 그대로 보여줄 제한 메시지."""


@dataclass
class Session:
    id: str
    messages: list = field(default_factory=list)
    turns: int = 0
    last_used: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self) -> Session:
        with self._lock:
            self._evict()
            s = Session(id=secrets.token_urlsafe(18))
            self._sessions[s.id] = s
            return s

    def get(self, sid: str) -> Session | None:
        with self._lock:
            s = self._sessions.get(sid)
            if s and time.time() - s.last_used > SESSION_TTL:
                del self._sessions[sid]
                return None
            return s

    def _evict(self) -> None:
        now = time.time()
        for sid in [k for k, v in self._sessions.items() if now - v.last_used > SESSION_TTL]:
            del self._sessions[sid]
        while len(self._sessions) >= MAX_SESSIONS:
            oldest = min(self._sessions.values(), key=lambda v: v.last_used)
            del self._sessions[oldest.id]


class RateLimiter:
    """IP별 시간당 한도 + 사이트 전체 일일 한도."""

    def __init__(self) -> None:
        self._by_ip: dict[str, deque] = {}
        self._day = time.strftime("%Y-%m-%d")
        self._today = 0
        self._lock = threading.Lock()

    def check_and_count(self, ip: str) -> int:
        """한도를 넘으면 LimitError. 통과하면 이 IP의 남은 시간당 횟수를 돌려준다."""
        now = time.time()
        with self._lock:
            day = time.strftime("%Y-%m-%d")
            if day != self._day:
                self._day, self._today = day, 0
            if self._today >= DAILY_LIMIT:
                raise LimitError("오늘 준비한 상담이 모두 소진됐어요. 내일 다시 찾아 주세요.")
            q = self._by_ip.setdefault(ip, deque())
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) >= RATE_PER_HOUR:
                wait = int((3600 - (now - q[0])) // 60) + 1
                raise LimitError(f"질문이 너무 많아요. {wait}분 뒤에 다시 시도해 주세요.")
            q.append(now)
            self._today += 1
            if len(self._by_ip) > 10000:  # 오래된 IP 기록 정리
                for k in [k for k, v in self._by_ip.items() if not v or now - v[-1] > 3600]:
                    del self._by_ip[k]
            return RATE_PER_HOUR - len(q)


def intro_message(info: dict, question: str = "") -> str:
    """검증된 출생 정보로 상담 첫 메시지를 만든다."""
    cal = "음력" if info["calendar"] == "lunar" else "양력"
    leap = " 윤달" if info.get("is_leap_month") else ""
    t = f"{info['birth_time']}" if info.get("birth_time") else "시각은 모름"
    gender = "남자" if info["gender"] == "남" else "여자"
    yajasi = " 자시는 야자시로 봐 주세요." if info.get("yajasi") else ""
    text = (f"제 정보예요. {cal}{leap} {info['birth_date']} {t}, {gender}, "
            f"{info['birth_place']} 출생입니다.{yajasi}")
    return text + (f"\n{question}" if question else "\n제 사주를 풀어 주세요.")
