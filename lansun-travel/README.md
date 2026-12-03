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

- **Earth Studio 자동 가져오기는 구현하지 못했다.** 프로젝트 파일 형식을 확인하지 못해서 `camera.csv`를 만들어 두었다. 키프레임은 몇 초 간격으로 골라 직접 입력해야 한다.
- 맛집, 좌표, 설명은 사전 지식 기반이라 촬영 전 검증이 필요하다.
- 화면에 넣는 출처 문구(`config.json`의 `attribution`)가 구글 가이드라인에 맞는지 확인해야 한다.
