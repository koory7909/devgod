# 랜선여행 제작 도구

동선 JSON 하나로 시간표, 카메라 경로, 자막, 나레이션 대본, 화면 카드, 최종 영상을 만든다.
시리즈 기획은 [SERIES.md](SERIES.md) 참고.

## 빠른 시작

```bash
# 1) 기획 산출물 생성 (대본, 자막, 카메라 경로, 화면 카드)
python3 tools/lansun.py build nz-south

# 2) 임시 배경으로 앞 45초만 미리보기 영상 만들기
python3 tools/lansun.py build nz-south --render --preview 45

# 3) Earth Studio 렌더 이미지가 준비되면 합성
python3 tools/lansun.py build nz-south --render --frames "frames/*.png" --voice voice.mp3 --music bgm.mp3
```

필요한 것: Python 3, Pillow, ffmpeg (libass 포함). 한글 폰트 경로는 `config.json`으로 바꾼다.

인터넷이 되는 PC에서 돌리면 정류장 사이 **실제 도로 경로**를 OSRM에서 받아 온다.
받지 못하면 직선 경로로 대체하고 알려 준다. 이 경우 `build/<id>/routes.json`이 임시 직선 경로다.

## 만들어지는 파일 (`build/<id>/`)

| 파일 | 용도 |
|---|---|
| `narration.md` | 나레이션 대본 초안. 직접 읽기 편하게 고쳐 쓴다 |
| `subtitles.srt` | 자막 (대본 수정 후 다시 build) |
| `camera.csv` | 프레임별 카메라 경로 (아래 참고) |
| `route.kml` | Google Earth Pro로 열어 경로 확인 |
| `timeline.json` | 장면별 시작과 끝 시간 |
| `overlays/` | 장소 이름, 맛집, 이동 정보 카드 PNG |

## 제작 순서

1. `build`로 산출물을 만든다.
2. `route.kml`을 Google Earth Pro에서 열어 도로 경로와 장소가 맞는지 본다.
3. `camera.csv`를 보고 Google Earth Studio에서 같은 카메라 움직임으로 렌더링한다.
4. `narration.md`를 보고 녹음하거나 TTS로 음성 파일을 만든다.
5. 렌더 이미지, 음성, 음악을 넣어 `--render`로 합성한다.

## camera.csv 열 설명

KML의 LookAt과 같은 방식이다. 카메라가 `target`을 `range_m` 거리에서 바라본다.

| 열 | 뜻 |
|---|---|
| `target_lat`, `target_lon` | 바라보는 지점 |
| `range_m` | 대상까지 거리(미터) |
| `heading_deg` | 카메라 방향 (북쪽 0, 동쪽 90) |
| `tilt_deg` | 기울기 (0이면 수직으로 내려다봄) |

장면은 오프닝 줌인, 장소 선회, 도로 따라 이동(중간에 높이 떴다 내려옴), 엔딩 줌아웃으로 이어진다.

## 알려진 한계

- **Earth Studio 자동 가져오기는 안 된다.** 공식 문서상 KML은 오버레이용이고 카메라 경로로는 못 쓴다. 프로젝트(.esp) 가져오기는 있지만 파일 형식을 확인하지 못했다. 그래서 `camera.csv`를 보고 카메라 위치, 대상(target), 회전 키프레임을 직접 입력해야 한다.
- **출처 표기는 Earth Studio가 렌더할 때 프레임마다 자동으로 새긴다.** 그래서 이 도구는 기본적으로 출처를 따로 넣지 않는다. 위치는 바꿀 수 있어도 문구는 못 바꾸고, 끝 크레딧으로 옮기거나 사라지게 하면 안 된다.
- **수익화는 구글 문의가 필요하다.** [Earth Studio FAQ](https://www.google.com/earth/studio/faq/)는 상업적 용도 라이선스를 제공하지 않는다고 하고, [지오 가이드라인](https://about.google/brand-resource-center/products-and-services/geo-guidelines/)은 교육, 오락 목적의 온라인 영상은 출처만 표기하면 허가가 필요 없다고 한다. 광고 수익 영상이 어느 쪽인지는 구글에 문의해서 확인한다.
- 맛집, 좌표, 설명은 사전 지식 기반이라 촬영 전 검증이 필요하다.
