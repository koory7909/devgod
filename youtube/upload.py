#!/usr/bin/env python3
"""
만든 영상을 YouTube에 업로드한다 (YouTube Data API v3, OAuth).

준비: UPLOAD_GUIDE.md 참고 → client_secret.json 을 이 폴더에 넣기
설치: pip install google-api-python-client google-auth-oauthlib

사용법:
    python3 upload.py output/ep001_money_rules            # metadata.json 의 공개 설정 사용 (기본 private)
    python3 upload.py output/ep001_money_rules --public   # 바로 공개
    python3 upload.py output/saju001_ipchun --channel saju   # 다른 채널(로그인 정보 따로 저장)
    python3 upload.py output/ep002 output/ep003 --start 2026-12-03 --time 18:00
        → ep002는 12/3 18:00, ep003은 12/4 18:00 에 자동 공개 (한국 시간, 하루 1편)

첫 실행 때 브라우저가 열리고 Google 로그인/승인 → token.json 이 저장되어 다음부터는 자동.
※ client_secret.json, token.json 은 비밀번호와 같으니 절대 git에 올리지 마세요 (.gitignore 처리됨).
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRET = ROOT / "client_secret.json"
TOKEN = ROOT / "token.json"  # --channel 옵션을 주면 token_<이름>.json 사용


def get_service():
    global TOKEN
    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRET.exists():
                sys.exit("client_secret.json 이 없습니다. UPLOAD_GUIDE.md 를 따라 준비해 주세요.")
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
            creds = flow.run_local_server(port=0)  # 브라우저 로그인
        TOKEN.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def upload(folder, public=False, publish_at=None):
    folder = Path(folder)
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    yt = get_service()
    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta.get("description", "")[:5000],
            "tags": meta.get("tags", []),
            "categoryId": meta.get("categoryId", "27"),
            "defaultLanguage": meta.get("defaultLanguage", "ko"),
        },
        "status": {
            "privacyStatus": "public" if public else meta.get("privacyStatus", "private"),
            "selfDeclaredMadeForKids": meta.get("madeForKids", False),
            "containsSyntheticMedia": meta.get("containsSyntheticMedia", False),
        },
    }
    if publish_at:  # 예약 공개는 반드시 private 상태로 올려야 함
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at.isoformat()
    media = MediaFileUpload(str(folder / "video.mp4"), mimetype="video/mp4", chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  업로드 {int(status.progress() * 100)}%")
    vid = resp["id"]
    when = f", {publish_at:%m/%d %H:%M} 공개 예약" if publish_at else ""
    print(f"업로드 완료: https://youtu.be/{vid}  ({body['status']['privacyStatus']}{when})")

    thumb = folder / "thumbnail.png"
    if thumb.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb))).execute()
            print("썸네일 설정 완료")
        except Exception as e:  # 채널 전화번호 인증 전이면 실패할 수 있음
            if "permissions to upload and set custom" in str(e):
                print("썸네일 건너뜀 (채널 전화번호 인증 필요: youtube.com/verify)")
            else:
                print(f"썸네일 설정 건너뜀: {e}")
    return vid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+", help="output/<에피소드id> 폴더")
    ap.add_argument("--public", action="store_true", help="바로 공개로 업로드")
    ap.add_argument("--start", help="예약 공개 시작 날짜 YYYY-MM-DD (한국 시간)")
    ap.add_argument("--time", default="18:00", help="예약 공개 시각 HH:MM (기본 18:00)")
    ap.add_argument("--channel", help="채널 구분 이름 (예: saju). 채널마다 로그인 정보를 따로 저장")
    ap.add_argument("--every", type=int, default=1, help="며칠 간격으로 공개할지 (기본 1일)")
    a = ap.parse_args()
    if a.channel:
        TOKEN = ROOT / f"token_{a.channel}.json"
        print(f"채널: {a.channel} (로그인 정보: {TOKEN.name})")
    times = [None] * len(a.folders)
    if a.start:
        kst = timezone(timedelta(hours=9))
        first = datetime.strptime(f"{a.start} {a.time}", "%Y-%m-%d %H:%M").replace(tzinfo=kst)
        if first <= datetime.now(kst) + timedelta(minutes=30):
            sys.exit("예약 시각은 지금보다 최소 30분 이후여야 해요.")
        times = [first + timedelta(days=a.every * i) for i in range(len(a.folders))]
        print("예약 계획:")
        for f, t in zip(a.folders, times):
            print(f"  {t:%Y-%m-%d %H:%M}  {Path(f).name}")
    for f, t in zip(a.folders, times):
        upload(f, a.public, t)
