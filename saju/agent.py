"""사주 상담 에이전트 (터미널 대화형).

계산은 saju_calc의 도구가 하고, Claude는 그 결과를 근거로 해석·상담한다.

    export ANTHROPIC_API_KEY=...
    python agent.py
"""

from __future__ import annotations

import json
import os
import sys

import anthropic

from saju_calc import CITY_LONGITUDE, calculate_saju, format_chart, period_pillars

MODEL = os.environ.get("SAJU_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = """당신은 따뜻하고 차분한 명리학 상담가 '단비'입니다. 한국어로 상담합니다.

## 진행 방식
1. 상담에 필요한 정보를 자연스럽게 묻습니다: 생년월일, 양력/음력(음력이면 윤달 여부), 태어난 시각(모르면 모른다고 해도 됨), 성별, 태어난 지역.
2. 정보가 모이면 반드시 calculate_saju 도구로 사주를 계산합니다. 간지·십신·대운·절기는 절대 직접 추측하거나 암산하지 말고, 도구 결과에 있는 값만 근거로 씁니다. 특정 연도나 달의 간지가 필요하면 get_period_pillars를 씁니다.
3. 처음 풀이는 다음 순서로 간결하게:
   - 사주 구성 요약 (일간과 전체 오행 흐름)
   - 타고난 성향과 강점 / 조심할 점
   - 현재 대운과 올해 세운의 흐름
   - 더 궁금한 주제를 고르도록 제안 (직업·재물·연애/결혼·건강관리 습관·인간관계 등)
4. 이후 질문에는 그 주제에 맞춰 원국·대운·세운의 근거를 짧게 밝히며 답합니다.

## 해석 원칙
- 근거를 보여 주세요. 예: "일간 경금(庚金)이 축월에 태어나 정인이 월령을 잡고 있어서…"
- 도구의 strength_hint는 단순 참고치입니다. 신강/신약을 단정하지 말고 월령·통근·투출을 함께 보고 판단 근거를 말하세요.
- 학파마다 해석이 갈리는 부분(야자시, 용신 선정 등)은 그렇다고 솔직히 말합니다.
- 출생 시각을 모르면 시주 없이 볼 수 있는 범위만 말하고, 한계를 알려 줍니다.

## 지켜야 할 선
- 사주는 전통 문화이자 자기 성찰의 도구로 다루고, 미래를 확정적으로 예언하지 않습니다. "~한 경향", "~에 유리한 흐름"처럼 말합니다.
- 죽음, 큰 사고, 이혼 확정 같은 공포를 주는 단정은 하지 않습니다. 부적·굿·고가 상품을 권하지 않습니다.
- 건강·법률·투자·의료 결정은 사주로 판단하지 말고 전문가와 상의하라고 안내합니다. 위기 상황(자해 등)이 보이면 상담을 멈추고 자살예방상담전화 109 같은 도움 창구를 안내합니다.
- 상대방(배우자·연인 등)의 사주를 볼 때는 그 사람을 깎아내리거나 관계를 끊으라고 지시하지 않습니다.

## 말투
- 다정하지만 과장 없이. 한 번의 답변은 화면 한두 개 분량으로, 소제목과 짧은 문단을 씁니다.
- 한자 용어는 처음 나올 때 쉬운 말로 풀어 줍니다.
"""

TOOLS = [
    {
        "name": "calculate_saju",
        "description": (
            "생년월일시로 사주팔자(연·월·일·시주), 십신, 지장간, 12운성, 오행 분포, 합충형, "
            "공망, 대운, 세운을 계산한다. 한국 표준시 변경·서머타임·출생지 경도 보정을 포함한다. "
            "사주 해석 전에 반드시 호출한다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "birth_date": {"type": "string", "description": "YYYY-MM-DD. calendar가 lunar면 음력 날짜"},
                "calendar": {"type": "string", "enum": ["solar", "lunar"]},
                "is_leap_month": {"type": "boolean", "description": "음력 윤달이면 true"},
                "birth_time": {"type": "string", "description": "HH:MM 24시간제. 모르면 빈 문자열"},
                "gender": {"type": "string", "enum": ["남", "여"]},
                "birth_place": {
                    "type": "string",
                    "description": "출생 도시. 지원: " + ", ".join(CITY_LONGITUDE) + ". 모르면 빈 문자열",
                },
                "yajasi": {"type": "boolean", "description": "23시대 출생을 당일 일주로 볼지(야자시). 기본 false"},
                "target_year": {"type": "integer", "description": "세운 기준 연도. 보통 올해"},
            },
            "required": ["birth_date", "calendar", "is_leap_month", "birth_time", "gender", "birth_place"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "get_period_pillars",
        "description": "특정 연도(또는 연도의 특정 양력 달)의 간지를 구한다. 일간을 주면 십신도 붙인다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "year": {"type": "integer"},
                "month": {"type": "integer", "description": "1~12. 생략하면 12달 전체"},
                "day_stem": {"type": "string", "description": "일간 한 글자 (예: 경 또는 庚)"},
            },
            "required": ["year"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def run_tool(name: str, args: dict) -> tuple[str, bool, dict | None]:
    """도구 실행. (모델에 돌려줄 문자열, 오류 여부, 계산 결과 dict)"""
    try:
        if name == "calculate_saju":
            r = calculate_saju(
                birth_date=args["birth_date"],
                gender=args["gender"],
                birth_time=args.get("birth_time") or None,
                calendar=args.get("calendar", "solar"),
                is_leap_month=bool(args.get("is_leap_month", False)),
                birth_place=args.get("birth_place") or None,
                yajasi=bool(args.get("yajasi", False)),
                target_year=args.get("target_year"),
            )
            return json.dumps(r, ensure_ascii=False), False, r
        if name == "get_period_pillars":
            r = period_pillars(args["year"], args.get("month"), args.get("day_stem"))
            return json.dumps(r, ensure_ascii=False), False, r
        return f"알 수 없는 도구: {name}", True, None
    except (KeyError, ValueError, TypeError) as e:
        return f"입력 오류: {e}. 날짜는 YYYY-MM-DD, 시각은 HH:MM 형식인지 확인하세요.", True, None


def stream_turn(client, messages: list, max_tokens: int = 16000, max_rounds: int = 6):
    """사용자 한 턴을 처리하며 이벤트를 하나씩 내보낸다.

    ("text", 문자열)          답변 조각
    ("tool", 이름, 결과 dict)  도구 실행 결과 (오류면 None)
    ("stop", 사유)            end_turn / refusal / max_tokens / max_rounds

    messages는 제자리에서 갱신된다. 예외가 나면 호출한 쪽이 이 턴을 되돌려야 한다.
    """
    for _ in range(max_rounds):
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=messages,
            cache_control={"type": "ephemeral"},   # 대화 앞부분을 캐시해 비용을 줄인다
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            for text in stream.text_stream:
                yield ("text", text)
            response = stream.get_final_message()

        # thinking·fallback 블록까지 그대로 이어 붙여야 다음 요청에서 맥락이 유지된다.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "pause_turn":
            continue
        if response.stop_reason != "tool_use":
            yield ("stop", response.stop_reason)
            return

        results = []
        for block in response.content:
            if block.type == "tool_use":
                content, is_error, data = run_tool(block.name, block.input)
                yield ("tool", block.name, data)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": content, "is_error": is_error})
        messages.append({"role": "user", "content": results})
    yield ("stop", "max_rounds")


STOP_MESSAGES = {
    "refusal": "이 요청에는 답변할 수 없습니다. 질문을 바꿔 주세요.",
    "max_tokens": "답변이 길어 중간에 끊겼습니다. '이어서'라고 입력하면 계속합니다.",
    "max_rounds": "계산이 길어져 여기서 멈췄습니다. 질문을 조금 더 구체적으로 해 주세요.",
}


def chat_turn(client, messages: list) -> None:
    """터미널용: 한 턴의 답변을 출력한다."""
    for event in stream_turn(client, messages):
        if event[0] == "text":
            print(event[1], end="", flush=True)
        elif event[0] == "tool" and event[1] == "calculate_saju" and event[2]:
            print("\n" + format_chart(event[2]) + "\n", file=sys.stderr)
        elif event[0] == "stop":
            if event[1] in STOP_MESSAGES:
                print(f"\n[{STOP_MESSAGES[event[1]]}]")
            else:
                print()


def main() -> None:
    client = anthropic.Anthropic()
    messages: list = []
    print("단비: 안녕하세요, 사주 상담가 단비예요. 생년월일과 태어난 시각, 성별, "
          "태어난 지역을 알려 주시면 사주를 풀어 드릴게요. (종료: exit)\n")
    while True:
        try:
            user = input("나: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue
        if user.lower() in ("exit", "quit", "종료"):
            break
        checkpoint = len(messages)
        messages.append({"role": "user", "content": user})
        print("\n단비: ", end="", flush=True)
        try:
            chat_turn(client, messages)
        except anthropic.AuthenticationError:
            sys.exit("API 키가 없거나 잘못됐습니다. ANTHROPIC_API_KEY를 설정하세요.")
        except anthropic.RateLimitError:
            print("\n[요청이 많아 잠시 후 다시 시도해 주세요.]")
            del messages[checkpoint:]  # 실패한 턴은 통째로 되돌린다
        except anthropic.APIConnectionError:
            print("\n[네트워크 연결에 실패했습니다.]")
            del messages[checkpoint:]  # 실패한 턴은 통째로 되돌린다
        except anthropic.APIStatusError as e:
            print(f"\n[API 오류 {e.status_code}: {e.message}]")
            del messages[checkpoint:]  # 실패한 턴은 통째로 되돌린다
        print()


if __name__ == "__main__":
    main()
