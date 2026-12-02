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
