"""사주팔자 계산 모듈 (만세력).

LLM에게 맡기지 않고 코드로 확정적으로 계산하는 부분이다.
- 절기 시각: lunar-python (중국 표준시 UTC+8 기준 천문 계산)
- 한국 시각 보정: 당시 표준시(UTC+8:30 / UTC+9), 서머타임, 출생지 경도(평균태양시)
- 연주·월주·대운은 '절기 순간'을 기준으로, 일주·시주는 출생지 평균태양시를 기준으로 구한다.

명령행에서 바로 확인할 수 있다:
    python saju_calc.py 1990-02-04 10:30 --gender 남 --place 서울
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta

from lunar_python import Lunar, Solar

# ---------------------------------------------------------------------------
# 기본 표
# ---------------------------------------------------------------------------

STEMS = "甲乙丙丁戊己庚辛壬癸"
STEMS_KO = "갑을병정무기경신임계"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
BRANCHES_KO = "자축인묘진사오미신유술해"
BRANCH_ANIMALS = ["쥐", "소", "호랑이", "토끼", "용", "뱀", "말", "양", "원숭이", "닭", "개", "돼지"]

ELEMENTS = ["목", "화", "토", "금", "수"]  # 생(生) 순서: 목→화→토→금→수→목
STEM_ELEMENT = [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]
BRANCH_ELEMENT = [4, 2, 0, 0, 2, 1, 1, 2, 3, 3, 2, 4]

# 지장간 (여기, 중기, 정기 순 — 마지막이 정기/본기)
HIDDEN_STEMS = {
    "子": "壬癸", "丑": "癸辛己", "寅": "戊丙甲", "卯": "甲乙",
    "辰": "乙癸戊", "巳": "戊庚丙", "午": "丙己丁", "未": "丁乙己",
    "申": "戊壬庚", "酉": "庚辛", "戌": "辛丁戊", "亥": "戊甲壬",
}

TWELVE_STAGES = ["장생", "목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절", "태", "양"]
# 각 천간의 장생 지지
CHANGSHENG = {"甲": "亥", "丙": "寅", "戊": "寅", "庚": "巳", "壬": "申",
              "乙": "午", "丁": "酉", "己": "酉", "辛": "子", "癸": "卯"}

STEM_COMBINE = {frozenset("甲己"): "토", frozenset("乙庚"): "금", frozenset("丙辛"): "수",
                frozenset("丁壬"): "목", frozenset("戊癸"): "화"}
STEM_CLASH = [frozenset(p) for p in ("甲庚", "乙辛", "丙壬", "丁癸")]
BRANCH_SIX_COMBINE = {frozenset("子丑"): "토", frozenset("寅亥"): "목", frozenset("卯戌"): "화",
                      frozenset("辰酉"): "금", frozenset("巳申"): "수", frozenset("午未"): "화"}
BRANCH_THREE_COMBINE = {"申子辰": "수", "亥卯未": "목", "寅午戌": "화", "巳酉丑": "금"}
BRANCH_PUNISH = ["寅巳申", "丑戌未", "子卯"]
BRANCH_SELF_PUNISH = "辰午酉亥"

# 주요 도시 경도 (동경, 도)
CITY_LONGITUDE = {
    "서울": 126.98, "부산": 129.08, "대구": 128.60, "인천": 126.70, "광주": 126.85,
    "대전": 127.38, "울산": 129.31, "세종": 127.29, "수원": 127.03, "성남": 127.13,
    "고양": 126.83, "용인": 127.18, "춘천": 127.73, "원주": 127.95, "강릉": 128.88,
    "청주": 127.49, "천안": 127.15, "전주": 127.15, "군산": 126.71, "목포": 126.39,
    "여수": 127.66, "순천": 127.49, "포항": 129.37, "경주": 129.22, "안동": 128.73,
    "구미": 128.34, "창원": 128.68, "진주": 128.11, "김해": 128.88, "제주": 126.53,
    "서귀포": 126.56, "평양": 125.75,
}
DEFAULT_LONGITUDE = CITY_LONGITUDE["서울"]

JIEQI_KO = {
    "立春": "입춘", "惊蛰": "경칩", "清明": "청명", "立夏": "입하", "芒种": "망종", "小暑": "소서",
    "立秋": "입추", "白露": "백로", "寒露": "한로", "立冬": "입동", "大雪": "대설", "小寒": "소한",
}

# 한국 서머타임 시행 기간 (현지 시각 기준, [시작, 끝)) — 문헌마다 날짜가 조금씩 다를 수 있다.
KOREA_DST = [
    ("1948-06-01 00:00", "1948-09-13 00:00"), ("1949-04-03 00:00", "1949-09-11 00:00"),
    ("1950-04-01 00:00", "1950-09-10 00:00"), ("1951-05-06 00:00", "1951-09-09 00:00"),
    ("1955-05-05 00:00", "1955-09-09 00:00"), ("1956-05-20 00:00", "1956-09-30 00:00"),
    ("1957-05-05 00:00", "1957-09-22 00:00"), ("1958-05-04 00:00", "1958-09-21 00:00"),
    ("1959-05-03 00:00", "1959-09-20 00:00"), ("1960-05-01 00:00", "1960-09-18 00:00"),
    ("1987-05-10 02:00", "1987-10-11 03:00"), ("1988-05-08 02:00", "1988-10-09 03:00"),
]


# ---------------------------------------------------------------------------
# 보조 함수
# ---------------------------------------------------------------------------

def ko(chars: str) -> str:
    """'庚午' → '경오'"""
    out = []
    for c in chars:
        if c in STEMS:
            out.append(STEMS_KO[STEMS.index(c)])
        elif c in BRANCHES:
            out.append(BRANCHES_KO[BRANCHES.index(c)])
        else:
            out.append(c)
    return "".join(out)


def label(ganzhi: str) -> str:
    return f"{ko(ganzhi)}({ganzhi})"


def element_of(ch: str) -> int:
    if ch in STEMS:
        return STEM_ELEMENT[STEMS.index(ch)]
    return BRANCH_ELEMENT[BRANCHES.index(ch)]


def is_yang_stem(stem: str) -> bool:
    return STEMS.index(stem) % 2 == 0


def ten_god(day_stem: str, other_stem: str) -> str:
    """일간 기준 다른 천간의 십신."""
    d, o = element_of(day_stem), element_of(other_stem)
    same = is_yang_stem(day_stem) == is_yang_stem(other_stem)
    diff = (o - d) % 5
    table = {
        0: ("비견", "겁재"),
        1: ("식신", "상관"),  # 내가 생하는 것
        2: ("편재", "정재"),  # 내가 극하는 것
        3: ("편관", "정관"),  # 나를 극하는 것
        4: ("편인", "정인"),  # 나를 생하는 것
    }
    return table[diff][0 if same else 1]


def twelve_stage(stem: str, branch: str) -> str:
    start = BRANCHES.index(CHANGSHENG[stem])
    b = BRANCHES.index(branch)
    idx = (b - start) % 12 if is_yang_stem(stem) else (start - b) % 12
    return TWELVE_STAGES[idx]


def void_branches(ganzhi: str) -> list[str]:
    """공망: 해당 간지가 속한 순(旬)에서 빠진 두 지지."""
    s, b = STEMS.index(ganzhi[0]), BRANCHES.index(ganzhi[1])
    first = (b - s + 10) % 12
    return [BRANCHES[first], BRANCHES[(first + 1) % 12]]


def year_ganzhi(year: int) -> str:
    """입춘 기준 해당 연도(입춘 이후 대부분 기간)의 간지."""
    return Solar.fromYmd(year, 6, 1).getLunar().getYearInGanZhiByLiChun()


def month_ganzhi(year: int, month: int) -> str:
    """양력 해당 월 15일 기준 월건(절기 기준)."""
    return Solar.fromYmd(year, month, 15).getLunar().getMonthInGanZhiExact()


# ---------------------------------------------------------------------------
# 시각 보정
# ---------------------------------------------------------------------------

def korea_utc_offset(local: datetime) -> tuple[timedelta, bool]:
    """그 시점 한국의 법정 표준시 오프셋과 서머타임 여부."""
    if datetime(1908, 4, 1) <= local < datetime(1912, 1, 1) or \
       datetime(1954, 3, 21) <= local < datetime(1961, 8, 10):
        base = timedelta(hours=8, minutes=30)
    else:
        base = timedelta(hours=9)
    dst = any(datetime.strptime(a, "%Y-%m-%d %H:%M") <= local < datetime.strptime(b, "%Y-%m-%d %H:%M")
              for a, b in KOREA_DST)
    return base + (timedelta(hours=1) if dst else timedelta(0)), dst


def to_solar(dt: datetime) -> Solar:
    return Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


# ---------------------------------------------------------------------------
# 메인 계산
# ---------------------------------------------------------------------------

def calculate_saju(
    birth_date: str,
    gender: str,
    birth_time: str | None = None,
    calendar: str = "solar",
    is_leap_month: bool = False,
    birth_place: str | None = None,
    longitude: float | None = None,
    yajasi: bool = False,
    target_year: int | None = None,
) -> dict:
    """사주팔자와 부가 정보를 계산해 dict로 돌려준다.

    birth_date: 'YYYY-MM-DD' (calendar가 lunar이면 음력 날짜)
    gender: '남'/'여' (또는 male/female, m/f)
    birth_time: 'HH:MM' (24시간제, 한국 시계 기준). 모르면 None → 시주 없이 계산
    birth_place: CITY_LONGITUDE에 있는 도시명. longitude를 직접 주면 그것이 우선
    yajasi: True면 23:00~24:00 출생을 당일 일주로 보고(야자시), False면 다음 날 일주(전통)
    target_year: 세운을 볼 연도 (기본: 올해)
    """
    notes: list[str] = []

    g = gender.strip().lower()
    if g in ("남", "남자", "남성", "m", "male"):
        is_male = True
    elif g in ("여", "여자", "여성", "f", "female"):
        is_male = False
    else:
        raise ValueError(f"성별을 알 수 없습니다: {gender!r} (남/여)")

    y, m, d = (int(x) for x in birth_date.split("-"))
    time_known = birth_time is not None and birth_time.strip() != ""
    if time_known:
        hh, mm = (int(x) for x in birth_time.strip().split(":")[:2])
    else:
        hh, mm = 12, 0
        notes.append("출생 시각을 몰라 시주 없이 정오 기준으로 계산했습니다. "
                     "절기가 바뀌는 날이거나 자정 무렵이면 연·월·일주가 달라질 수 있습니다.")

    if calendar.lower() in ("lunar", "음력"):
        try:
            solar_date = Lunar.fromYmdHms(y, -m if is_leap_month else m, d, hh, mm, 0).getSolar()
        except Exception as e:  # lunar-python은 잘못된 음력 날짜에 일반 Exception을 던진다
            raise ValueError(f"존재하지 않는 음력 날짜입니다: {y}-{m:02d}-{d:02d}"
                             f"{' (윤달)' if is_leap_month else ''}") from e
        civil = datetime(solar_date.getYear(), solar_date.getMonth(), solar_date.getDay(), hh, mm)
        notes.append(f"음력 {y}-{m:02d}-{d:02d}{' (윤달)' if is_leap_month else ''} "
                     f"→ 양력 {civil:%Y-%m-%d}")
    else:
        civil = datetime(y, m, d, hh, mm)

    # 경도
    if longitude is None:
        if birth_place and birth_place.strip() in CITY_LONGITUDE:
            longitude = CITY_LONGITUDE[birth_place.strip()]
        else:
            if birth_place:
                notes.append(f"'{birth_place}'의 경도를 몰라 서울 경도로 보정했습니다.")
            longitude = DEFAULT_LONGITUDE

    offset, dst = korea_utc_offset(civil)
    if dst:
        notes.append("서머타임 시행 기간이라 1시간을 빼고 계산했습니다.")
    utc = civil - offset
    beijing = utc + timedelta(hours=8)                         # 절기 비교용
    local_mean = utc + timedelta(minutes=longitude * 4)        # 일주·시주용 평균태양시

    # 연주·월주·대운: 절기 순간 기준
    lunar_bj = to_solar(beijing).getLunar()
    ec_bj = lunar_bj.getEightChar()
    # 일주·시주: 출생지 평균태양시 기준
    lunar_local = to_solar(local_mean).getLunar()
    ec_local = lunar_local.getEightChar()
    ec_local.setSect(2 if yajasi else 1)

    pillars_raw = {
        "year": ec_bj.getYear(),
        "month": ec_bj.getMonth(),
        "day": ec_local.getDay(),
        "hour": ec_local.getTime() if time_known else None,
    }
    if time_known and local_mean.hour == 23:
        notes.append("23시대(자시) 출생입니다. "
                     + ("야자시 방식으로 당일 일주를 썼습니다." if yajasi
                        else "전통 방식으로 다음 날 일주를 썼습니다. 야자시 방식이면 일주가 달라집니다."))

    day_stem = pillars_raw["day"][0]
    names = {"year": "연주", "month": "월주", "day": "일주", "hour": "시주"}

    pillars = {}
    for key, gz in pillars_raw.items():
        if gz is None:
            pillars[key] = None
            continue
        stem, branch = gz[0], gz[1]
        hidden = HIDDEN_STEMS[branch]
        pillars[key] = {
            "name": names[key],
            "ganzhi": label(gz),
            "stem": {"char": label(stem), "element": ELEMENTS[element_of(stem)],
                     "yin_yang": "양" if is_yang_stem(stem) else "음",
                     "ten_god": "일간(나)" if key == "day" else ten_god(day_stem, stem)},
            "branch": {"char": label(branch), "element": ELEMENTS[element_of(branch)],
                       "animal": BRANCH_ANIMALS[BRANCHES.index(branch)],
                       "ten_god": ten_god(day_stem, hidden[-1])},
            "hidden_stems": [{"char": label(h), "ten_god": ten_god(day_stem, h)} for h in hidden],
            "twelve_stage": twelve_stage(day_stem, branch),
        }

    chars = [c for gz in pillars_raw.values() if gz for c in gz]

    # 오행 분포 (드러난 8글자 기준)
    element_count = {e: 0 for e in ELEMENTS}
    for c in chars:
        element_count[ELEMENTS[element_of(c)]] += 1
    missing = [e for e, n in element_count.items() if n == 0]

    # 십신 분포
    ten_god_count: dict[str, int] = {}
    for key, gz in pillars_raw.items():
        if not gz:
            continue
        if key != "day":
            tg = ten_god(day_stem, gz[0])
            ten_god_count[tg] = ten_god_count.get(tg, 0) + 1
        tg = ten_god(day_stem, HIDDEN_STEMS[gz[1]][-1])
        ten_god_count[tg] = ten_god_count.get(tg, 0) + 1

    # 일간 강약 참고치: 월지 3점, 나머지 글자 1점. 일간과 같은 오행·일간을 생하는 오행이면 '도움'
    de = element_of(day_stem)
    support = total = 0
    for key, gz in pillars_raw.items():
        if not gz:
            continue
        for i, c in enumerate(gz):
            if key == "day" and i == 0:
                continue
            w = 3 if (key == "month" and i == 1) else 1
            total += w
            if (element_of(c) - de) % 5 in (0, 4):
                support += w
    ratio = support / total
    strength = "강한 편(신강 경향)" if ratio >= 0.55 else "약한 편(신약 경향)" if ratio <= 0.4 else "중화에 가까움"

    # 대운
    yun = ec_bj.getYun(1 if is_male else 0)
    birth_year = civil.year
    da_yun = []
    for dy in yun.getDaYun(10):
        gz = dy.getGanZhi()
        if not gz:
            continue
        da_yun.append({
            "ganzhi": label(gz),
            "start_age": dy.getStartYear() - birth_year,   # 만 나이
            "start_year": dy.getStartYear(),
            "end_year": dy.getEndYear(),
            "stem_ten_god": ten_god(day_stem, gz[0]),
            "branch_ten_god": ten_god(day_stem, HIDDEN_STEMS[gz[1]][-1]),
        })

    # 세운
    this_year = target_year or date.today().year
    current_da_yun = next((dy for dy in da_yun if dy["start_year"] <= this_year <= dy["end_year"]), None)
    se_un = []
    for yr in range(this_year - 1, this_year + 4):
        gz = year_ganzhi(yr)
        se_un.append({"year": yr, "ganzhi": label(gz),
                      "stem_ten_god": ten_god(day_stem, gz[0]),
                      "branch_ten_god": ten_god(day_stem, HIDDEN_STEMS[gz[1]][-1]),
                      "relations_with_chart": relations([*chars], extra=gz)})

    result = {
        "input": {
            "birth_date": birth_date, "calendar": "음력" if calendar.lower() in ("lunar", "음력") else "양력",
            "is_leap_month": is_leap_month, "birth_time": birth_time if time_known else "모름",
            "gender": "남" if is_male else "여", "longitude": longitude,
            "zi_hour_rule": "야자시" if yajasi else "전통(23시에 날 바뀜)",
        },
        "time_correction": {
            "solar_date": f"{civil:%Y-%m-%d}",
            "utc_offset": f"UTC+{offset.total_seconds() / 3600:g}",
            "daylight_saving": dst,
            "local_mean_solar_time": f"{local_mean:%Y-%m-%d %H:%M}" if time_known else None,
            "month_term": f"{JIEQI_KO.get(lunar_bj.getPrevJie().getName(), lunar_bj.getPrevJie().getName())} 이후",
        },
        "pillars": pillars,
        "day_master": {"char": label(day_stem), "element": ELEMENTS[element_of(day_stem)],
                       "yin_yang": "양" if is_yang_stem(day_stem) else "음"},
        "element_count": element_count,
        "missing_elements": missing,
        "ten_god_count": ten_god_count,
        "strength_hint": {"support_ratio": round(ratio, 2), "label": strength,
                          "note": "월지 가중 단순 점수. 격국·조후를 반영한 판단이 아니라 참고치입니다."},
        "relations": relations(chars),
        "void_branches_of_day": [label(b) for b in void_branches(pillars_raw["day"])],
        "da_yun": {"direction": "순행" if yun.isForward() else "역행",
                   "start_age": da_yun[0]["start_age"] if da_yun else None,
                   "list": da_yun, "current": current_da_yun},
        "se_un": se_un,
        "notes": notes,
    }
    return result


def relations(chars: list[str], extra: str | None = None) -> list[str]:
    """원국 글자들 사이(또는 extra 간지와 원국 사이)의 합·충·형."""
    stems = [c for c in chars if c in STEMS]
    branches = [c for c in chars if c in BRANCHES]
    found: list[str] = []

    if extra:
        pairs_s = [(extra[0], s) for s in stems]
        pairs_b = [(extra[1], b) for b in branches]
    else:
        pairs_s = [(a, b) for i, a in enumerate(stems) for b in stems[i + 1:]]
        pairs_b = [(a, b) for i, a in enumerate(branches) for b in branches[i + 1:]]

    for a, b in pairs_s:
        k = frozenset((a, b))
        if k in STEM_COMBINE:
            found.append(f"천간합 {ko(a)}{ko(b)}({a}{b}) → {STEM_COMBINE[k]}")
        if k in STEM_CLASH:
            found.append(f"천간충 {ko(a)}{ko(b)}({a}{b})")
    for a, b in pairs_b:
        k = frozenset((a, b))
        if k in BRANCH_SIX_COMBINE:
            found.append(f"육합 {ko(a)}{ko(b)}({a}{b}) → {BRANCH_SIX_COMBINE[k]}")
        if abs(BRANCHES.index(a) - BRANCHES.index(b)) == 6:
            found.append(f"충 {ko(a)}{ko(b)}({a}{b})")
        for grp in BRANCH_PUNISH:
            if a != b and a in grp and b in grp:
                found.append(f"형 {ko(a)}{ko(b)}({a}{b})")
        if a == b and a in BRANCH_SELF_PUNISH:
            found.append(f"자형 {ko(a)}{ko(b)}({a}{b})")

    pool = set(branches) | ({extra[1]} if extra else set())
    for grp, el in BRANCH_THREE_COMBINE.items():
        present = [c for c in grp if c in pool]
        if extra and extra[1] not in present:
            continue
        if len(present) == 3:
            found.append(f"삼합 {ko(grp)}({grp}) → {el}국")
        elif len(present) == 2 and grp[1] in present:  # 왕지를 포함한 반합
            found.append(f"반합 {ko(''.join(present))}({''.join(present)}) → {el}")

    return list(dict.fromkeys(found))


def period_pillars(year: int, month: int | None = None, day_stem_hint: str | None = None) -> dict:
    """특정 연도(와 월)의 간지. day_stem_hint(예: '庚' 또는 '경')를 주면 십신도 붙인다."""
    ds = None
    if day_stem_hint:
        h = day_stem_hint.strip()[0]
        ds = h if h in STEMS else STEMS[STEMS_KO.index(h)] if h in STEMS_KO else None

    def info(gz: str) -> dict:
        d = {"ganzhi": label(gz)}
        if ds:
            d["stem_ten_god"] = ten_god(ds, gz[0])
            d["branch_ten_god"] = ten_god(ds, HIDDEN_STEMS[gz[1]][-1])
        return d

    out = {"year": year, "year_pillar": info(year_ganzhi(year))}
    months = [month] if month else range(1, 13)
    out["month_pillars"] = [{"solar_month": mo, **info(month_ganzhi(year, mo))} for mo in months]
    out["note"] = "월주는 절기 기준이라 각 양력 달 초순(절입일 이전)에는 앞 달 월주가 적용됩니다."
    return out


def format_chart(r: dict) -> str:
    """터미널 표시용 사주표."""
    cols = ["hour", "day", "month", "year"]
    head = ["시주", "일주", "월주", "연주"]

    def cell(k, f):
        p = r["pillars"][k]
        return "  -  " if p is None else f(p)

    rows = [
        "      " + "   ".join(f"{h:^6}" for h in head),
        "십신  " + "   ".join(f"{cell(k, lambda p: p['stem']['ten_god'][:2]):^6}" for k in cols),
        "천간  " + "   ".join(f"{cell(k, lambda p: p['stem']['char']):^6}" for k in cols),
        "지지  " + "   ".join(f"{cell(k, lambda p: p['branch']['char']):^6}" for k in cols),
        "십신  " + "   ".join(f"{cell(k, lambda p: p['branch']['ten_god']):^6}" for k in cols),
    ]
    ec = " ".join(f"{k}{v}" for k, v in r["element_count"].items())
    dy = " → ".join(f"{d['start_age']}세 {d['ganzhi'].split('(')[0]}" for d in r["da_yun"]["list"][:8])
    return "\n".join(rows + [f"오행  {ec}", f"대운  ({r['da_yun']['direction']}) {dy}"])


def main() -> None:
    ap = argparse.ArgumentParser(description="사주팔자 계산")
    ap.add_argument("date", help="YYYY-MM-DD")
    ap.add_argument("time", nargs="?", help="HH:MM (모르면 생략)")
    ap.add_argument("--gender", required=True, help="남/여")
    ap.add_argument("--lunar", action="store_true", help="음력 날짜")
    ap.add_argument("--leap", action="store_true", help="윤달")
    ap.add_argument("--place", help="출생 도시 (예: 서울, 부산)")
    ap.add_argument("--longitude", type=float, help="출생지 경도 (도시보다 우선)")
    ap.add_argument("--yajasi", action="store_true", help="야자시 적용")
    ap.add_argument("--json", action="store_true", help="전체 결과를 JSON으로 출력")
    a = ap.parse_args()

    r = calculate_saju(a.date, a.gender, a.time, "lunar" if a.lunar else "solar", a.leap,
                       a.place, a.longitude, a.yajasi)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(format_chart(r))
        for n in r["notes"]:
            print("※", n)


if __name__ == "__main__":
    main()
