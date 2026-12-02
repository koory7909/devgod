"""python -m unittest test_saju"""
import unittest
from types import SimpleNamespace as NS

import agent
from saju_calc import calculate_saju, ten_god, twelve_stage, void_branches


def gz(r, k):
    return r["pillars"][k]["ganzhi"]


class CalcTest(unittest.TestCase):
    def test_before_lichun_keeps_previous_year(self):
        # 1990 입춘은 한국시 11:14 → 10:30 출생은 아직 기사년 정축월
        r = calculate_saju("1990-02-04", "남", "10:30", birth_place="서울")
        self.assertEqual(gz(r, "year"), "기사(己巳)")
        self.assertEqual(gz(r, "month"), "정축(丁丑)")
        self.assertEqual(gz(r, "day"), "경자(庚子)")
        self.assertEqual(gz(r, "hour"), "신사(辛巳)")

    def test_after_lichun_changes_year(self):
        r = calculate_saju("1990-02-04", "남", "11:30", birth_place="서울")
        self.assertEqual(gz(r, "year"), "경오(庚午)")
        self.assertEqual(gz(r, "month"), "무인(戊寅)")

    def test_daylight_saving_1988(self):
        r = calculate_saju("1988-07-15", "여", "23:20", birth_place="부산")
        self.assertTrue(r["time_correction"]["daylight_saving"])
        self.assertEqual(r["pillars"]["hour"]["branch"]["char"], "해(亥)")

    def test_unknown_time_has_no_hour_pillar(self):
        r = calculate_saju("1990-05-10", "여", None, calendar="lunar", is_leap_month=True)
        self.assertIsNone(r["pillars"]["hour"])
        self.assertEqual(r["time_correction"]["solar_date"], "1990-07-02")

    def test_tables(self):
        self.assertEqual(ten_god("甲", "庚"), "편관")
        self.assertEqual(ten_god("甲", "辛"), "정관")
        self.assertEqual(ten_god("庚", "癸"), "상관")
        self.assertEqual(twelve_stage("甲", "亥"), "장생")
        self.assertEqual(twelve_stage("乙", "午"), "장생")
        self.assertEqual(twelve_stage("甲", "卯"), "제왕")
        self.assertEqual(void_branches("甲子"), ["戌", "亥"])


class FakeStream:
    def __init__(self, msg):
        self.msg = msg
        self.text_stream = [b.text for b in msg.content if b.type == "text"]
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def get_final_message(self): return self.msg


class AgentLoopTest(unittest.TestCase):
    def test_tool_call_then_answer(self):
        replies = [
            NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="calculate_saju", input={
                "birth_date": "1990-02-04", "calendar": "solar", "is_leap_month": False,
                "birth_time": "10:30", "gender": "남", "birth_place": "서울"})]),
            NS(stop_reason="end_turn", content=[NS(type="text", text="풀이")]),
        ]
        client = NS(beta=NS(messages=NS(stream=lambda **kw: FakeStream(replies.pop(0)))))
        messages = [{"role": "user", "content": "1990-02-04 10:30 서울 남자"}]
        agent.chat_turn(client, messages)
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user", "assistant"])
        self.assertFalse(messages[2]["content"][0]["is_error"])
        self.assertIn("경자", messages[2]["content"][0]["content"])


if __name__ == "__main__":
    unittest.main()


class FakeClaude:
    """도구 호출 1번 → 답변 1번을 흉내 내는 가짜 클라이언트."""

    def __init__(self):
        self.calls = 0
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **kw):
        self.calls += 1
        msgs = kw["messages"]
        if isinstance(msgs[-1]["content"], str) and "제 정보예요" in msgs[-1]["content"]:
            return FakeStream(NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="calculate_saju", input={
                "birth_date": "1990-02-04", "calendar": "solar", "is_leap_month": False,
                "birth_time": "10:30", "gender": "남", "birth_place": "서울"})]))
        return FakeStream(NS(stop_reason="end_turn", content=[NS(type="text", text="## 풀이\n**경금** 일간입니다.")]))


class ChatServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import threading
        from http.server import ThreadingHTTPServer
        import server
        cls.fake = FakeClaude()
        server.chat_client = lambda: cls.fake
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def post(self, body):
        import json
        import urllib.error
        import urllib.request
        req = urllib.request.Request(self.url + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                events = [json.loads(line[6:]) for line in r.read().decode().split("\n") if line.startswith("data: ")]
                return r.status, events
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_start_and_follow_up(self):
        birth = {"birth_date": "1990-02-04", "calendar": "solar", "birth_time": "10:30",
                 "gender": "남", "birth_place": "서울"}
        status, events = self.post({"birth": birth})
        self.assertEqual(status, 200)
        types = [e["type"] for e in events]
        self.assertEqual(types, ["session", "tool", "text", "done"])
        sid = events[0]["id"]
        status, events = self.post({"session_id": sid, "message": "올해 직업운은?"})
        self.assertEqual([e["type"] for e in events], ["session", "text", "done"])

    def test_rejects_bad_input(self):
        self.assertEqual(self.post({"birth": {"birth_date": "x"}})[0], 400)
        self.assertEqual(self.post({"session_id": "nope", "message": "hi"})[0], 410)
        self.assertEqual(self.post({"birth": {}, "message": "가" * 501})[0], 400)
