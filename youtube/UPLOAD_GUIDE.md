# 유튜브 자동 업로드 준비 가이드 (처음 한 번, 약 10분)

본인 Google 계정으로 해야 하는 과정이라 직접 하셔야 해요. **PC에서** 진행하세요.

## 1. Google Cloud 프로젝트 만들기
1. https://console.cloud.google.com 접속 → 유튜브 채널과 **같은 Google 계정**으로 로그인
2. 상단 프로젝트 선택 → **새 프로젝트** → 이름 예: `youtube-uploader` → 만들기

## 2. YouTube Data API v3 켜기
1. 왼쪽 메뉴 **API 및 서비스 → 라이브러리**
2. `YouTube Data API v3` 검색 → **사용**

## 3. OAuth 동의 화면 설정
1. **API 및 서비스 → OAuth 동의 화면** (또는 "Google 인증 플랫폼")
2. 앱 이름: 아무거나 (예: `my uploader`), 지원 이메일: 본인 이메일
3. 대상(User type): **외부(External)**
4. **테스트 사용자**에 본인 Gmail 추가 ← 이걸 빼먹으면 로그인 때 막혀요

## 4. OAuth 클라이언트 ID 만들기
1. **API 및 서비스 → 사용자 인증 정보 → 사용자 인증 정보 만들기 → OAuth 클라이언트 ID**
2. 애플리케이션 유형: **데스크톱 앱**
3. 만들기 → **JSON 다운로드**
4. 파일 이름을 `client_secret.json` 으로 바꿔서 이 `youtube/` 폴더에 넣기

## 5. 첫 업로드 (본인 PC에서)
```bash
pip install google-api-python-client google-auth-oauthlib
```
```bash
python3 upload.py output/ep001_money_rules
```
- 브라우저가 열리면 로그인 → "Google에서 확인하지 않은 앱" 경고가 나오면 **고급 → (앱 이름)으로 이동** → 허용
- 끝나면 `token.json` 이 생기고, 다음부터는 로그인 없이 업로드됩니다.

## 알아둘 점
- 기본은 **비공개(private)** 업로드예요. 유튜브 스튜디오에서 확인 후 공개로 바꾸세요. 바로 공개하려면 `--public`.
- Google 검수를 받지 않은 앱으로 올린 영상은 정책상 **비공개로 고정될 수 있어요.** 그럴 땐 스튜디오에서 직접 공개로 전환하거나, 채널이 커지면 Google에 API 검수(Audit)를 신청하세요.
- 하루 업로드는 기본 할당량 기준 **약 6개**까지예요.
- 썸네일 설정은 채널 **전화번호 인증**이 되어 있어야 돼요.
- `client_secret.json`, `token.json` 은 **절대 공유하거나 git에 올리지 마세요** (`.gitignore` 에 등록해 뒀어요).
