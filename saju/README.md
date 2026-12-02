# 사주 상담 에이전트 (프로토타입)

계산은 코드가, 해석은 Claude가 맡는 터미널용 사주 상담 에이전트입니다.

| 파일 | 역할 |
|---|---|
| `saju_calc.py` | 만세력 계산: 사주팔자, 십신, 지장간, 12운성, 오행, 합충형, 공망, 대운, 세운 |
| `agent.py` | 상담가 '단비'. 계산 결과를 도구로 받아 대화로 풀이 |
| `server.py` + `web/index.html` | 웹페이지: 사주 계산 화면 + 상담 채팅 |
| `chat_service.py` | 웹 상담 세션 보관과 사용량 제한 |
| `../render.yaml`, `Dockerfile` | 배포 설정 |
| `test_saju.py` | 절기 경계, 서머타임, 음력 윤달, 에이전트 루프 테스트 |

## 웹페이지

```bash
cd saju
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...      # 없으면 계산 화면만 나오고 상담 채팅은 숨겨집니다
python server.py
```

브라우저에서 http://localhost:8000 을 엽니다.

- **계산 화면:** 생년월일시를 넣으면 사주표, 오행, 대운, 세운, 합충형을 보여줘요. 계산은 서버의 `saju_calc.py`가 하고, API 비용이 들지 않아요.
- **상담 채팅:** "사주 풀이 받기"를 누르면 상담가 '단비'가 Claude로 풀이하고 이어지는 질문에 답해요. 답변은 실시간으로 흘러나오듯 표시돼요.
- **개인정보:** 입력한 생년월일은 로그에 남기지 않아요. 상담 내용은 서버 메모리에만 2시간 동안 보관돼요.

## 인터넷에 공개하기 (Render)

1. [console.anthropic.com](https://console.anthropic.com)에서 결제 수단을 등록하고 API 키를 만듭니다.
2. [render.com](https://render.com)에 GitHub 계정으로 가입합니다.
3. **New → Blueprint**를 누르고 이 저장소와 브랜치를 고릅니다. 저장소 루트의 `render.yaml`을 읽어 서비스가 자동으로 설정돼요.
4. `ANTHROPIC_API_KEY` 입력 칸에 1번에서 만든 키를 넣고 **Apply**를 누릅니다.
5. 몇 분 뒤 `https://saju-xxxx.onrender.com` 주소가 생기면 누구나 들어와서 쓸 수 있어요.

무료 플랜은 15분 동안 접속이 없으면 잠들고, 다음 첫 접속이 30초쯤 느려요. 그리고 잠들거나 다시 배포될 때 진행 중인 상담이 사라져요. 항상 켜 두려면 `render.yaml`의 `plan`을 `starter`로 바꿉니다.

Railway, Fly.io, Cloud Run 같은 컨테이너 호스팅에는 `saju/Dockerfile`을 쓰면 됩니다.

### 비용을 지키는 제한 (환경변수로 조절)

| 변수 | 기본값 | 의미 |
|---|---|---|
| `RATE_PER_HOUR` | 20 | IP 하나가 한 시간에 보낼 수 있는 질문 수 |
| `DAILY_LIMIT` | 300 (`render.yaml`) / 500 (코드) | 사이트 전체의 하루 질문 수. 넘으면 "내일 다시" 안내 |
| `MAX_TURNS_PER_SESSION` | 12 | 상담 한 건당 질문 수 |
| `MAX_MESSAGE_CHARS` | 500 | 질문 길이 |
| `CHAT_MAX_TOKENS` | 8000 | 답변 하나의 최대 길이 |
| `SAJU_MODEL` | `claude-opus-5-5` | 사용할 Claude 모델 |

Anthropic 콘솔에서도 월 사용 한도(spend limit)를 꼭 걸어 두세요.

## 실행

```bash
cd saju
pip install -r requirements.txt
```

계산만 확인할 때 (API 키 필요 없음):

```bash
python saju_calc.py 1990-02-04 10:30 --gender 남 --place 서울
```

```bash
python saju_calc.py 1990-05-10 --lunar --leap --gender 여 --json
```

상담 에이전트:

```bash
export ANTHROPIC_API_KEY=...
python agent.py
```

테스트:

```bash
python -m unittest test_saju
```

## 계산 방식

- **연주·월주·대운:** 절기에 들어서는 순간을 기준으로 구합니다. 출생 시각을 UTC로 바꾼 뒤 `lunar-python`이 쓰는 중국 표준시(UTC+8)로 옮겨 비교합니다.
- **일주·시주:** 출생지 경도로 구한 평균태양시를 기준으로 합니다. 서울은 한국 표준시보다 약 32분 늦습니다.
- **한국 표준시 변경:** 1908–1911년과 1954–1961년의 UTC+8:30을 반영합니다.
- **서머타임:** 1948–1960년과 1987–1988년의 서머타임을 반영합니다. 일부 연도의 시작일·종료일은 자료마다 조금씩 다릅니다.
- **자시:** 기본값은 23시에 날짜가 바뀌는 전통 방식입니다. `--yajasi`를 주면 야자시를 적용합니다.
- **균시차:** 아직 반영하지 않았습니다. 시주 경계(홀수 시 30분 전후)에 걸리는 출생이면 결과가 달라질 수 있습니다.
- **신강·신약 점수(`strength_hint`):** 월지 가중치만 준 단순 참고값입니다. 판단은 에이전트가 근거를 들어 하도록 프롬프트에서 지시합니다.

## 에이전트 설정

- **모델과 강도:** `claude-opus-5-5`, effort `medium`.
- **거절 대비:** 정책상 거절이 나면 서버 측 fallback(`fallbacks: "default"`)이 다른 모델로 이어서 답합니다.
- **도구:**
  - `calculate_saju`: 사주 원국 계산
  - `get_period_pillars`: 특정 연도·달의 간지 계산
- **상담 원칙:** 단정적인 예언, 공포 조장, 부적 같은 상품 권유를 하지 않습니다. 의료·법률·투자 판단은 전문가에게 넘기도록 시스템 프롬프트에 넣어 두었습니다.
