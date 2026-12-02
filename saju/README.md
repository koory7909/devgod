# 사주 상담 에이전트 (프로토타입)

계산은 코드가, 해석은 Claude가 맡는 터미널용 사주 상담 에이전트입니다.

| 파일 | 역할 |
|---|---|
| `saju_calc.py` | 만세력 계산: 사주팔자, 십신, 지장간, 12운성, 오행, 합충형, 공망, 대운, 세운 |
| `agent.py` | 상담가 '단비'. 계산 결과를 도구로 받아 대화로 풀이 |
| `server.py` + `web/index.html` | 웹페이지: 입력하면 사주표·오행·대운·세운을 바로 보여줌 (API 키 필요 없음) |
| `test_saju.py` | 절기 경계, 서머타임, 음력 윤달, 에이전트 루프 테스트 |

## 웹페이지

```bash
cd saju
pip install lunar-python
python server.py
```

브라우저에서 http://localhost:8000 을 엽니다. 외부에 공개할 때는 `HOST=0.0.0.0`과 `PORT`를 지정하고, Render·Railway·Fly.io 같은 Python 호스팅에 올리면 됩니다. 계산은 서버의 `saju_calc.py`가 하고, 입력한 생년월일은 저장하거나 로그에 남기지 않습니다.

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
