# 유튜브 쇼츠 자동 제작기

에피소드 JSON(대본) 하나로 **쇼츠 영상 + 썸네일 + 업로드 정보**를 만듭니다.
TTS 없이 자막 애니메이션으로 만들고, 배경음은 코드로 직접 합성해서 저작권 걱정이 없어요.

## 만들기
```bash
python3 make_video.py episodes/ep001_money_rules.json
```
결과물: `output/ep001_money_rules/`
- `video.mp4`: 1080x1920, 약 37초
- `thumbnail.png`: 1280x720
- `metadata.json`: 제목, 설명, 태그

필요한 것: Python 3, `pillow`, `numpy`, `ffmpeg`

## 새 에피소드 추가
`episodes/ep001_money_rules.json` 을 복사해서 내용만 바꾸면 됩니다.

| 장면 type | 용도 | 필드 |
|---|---|---|
| `hook` | 첫 화면, 시선 끌기 | `title`, `highlight`(강조할 줄의 단어), `body` |
| `point` | 핵심 내용 | `num`, `title`, `body`, `stat`(강조 박스) |
| `count` | 큰 금액이 0부터 올라가는 장면 | `title`, `value`(원 단위 숫자), `body` |
| `compare` | 좌우 비교 카드 | `title`, `left`/`right`(`label`,`value`,`note`), `winner`, `body` |
| `chart` | 움직이는 그래프 | `title`, `chart`(`kind`: `line`/`bars`, `series`), `body` |
| `outro` | 마무리, 구독 유도 | `title`, `body` |

**모든 장면에 추가할 수 있는 효과**
- `"icons": ["💰", "📈"]`: 이모지 아이콘이 통통 튀며 등장 (`icons_y`로 높이 조절)
- `"anim": "coins"`: 화면 아래에 동전이 떨어져 쌓임 (본문이 짧은 장면에 사용)

그래프 예시는 `episodes/ep_sample_anim.json` 참고.

- `duration`: 장면 길이(초). 음성이 없으니 **읽을 시간을 충분히** 주세요 (본문 한 줄당 1.5초 정도).
- `theme`: `money` / `dark` / `fresh`
- 줄바꿈은 `\n` 으로 직접 지정하면 깔끔해요.

## 업로드
`UPLOAD_GUIDE.md` 참고. 준비가 끝나기 전까지는 `video.mp4` 를 직접 올리시면 됩니다.

## 수익화 팁
- 영상마다 **주제와 정보가 확실히 달라야** 해요. 같은 틀에 단어만 바꾸면 "진정성 없는 콘텐츠"로 거절될 수 있어요.
- 숫자나 사실은 반드시 확인하고, 금융 주제에는 "투자 권유 아님" 문구를 넣으세요.
- 나중에 TTS 음성을 넣으면 시청 지속률이 크게 오릅니다.

폰트: Noto Sans KR, Noto Color Emoji (SIL Open Font License, `fonts/OFL.txt`, `fonts/EMOJI_LICENSE.txt`)
