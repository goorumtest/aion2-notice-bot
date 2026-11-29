# AION2 소식 알림 봇

AION2 공식 홈페이지의 **공지 / 업데이트 / CM노트**에 새 글이 올라오면
디스코드 채널에 자동으로 올려주는 GitHub Actions 봇이에요.

- 10분마다 확인 (GitHub 사정으로 몇 분 늦어질 수 있어요)
- 공지 중 `운영정책 위반 및 임시보호 계정들에 대한 게임 이용제한 안내 [xx차]` 는 올리지 않아요
- 처음 실행할 때는 기존 글을 "이미 본 글"로만 기록하고, 그 뒤에 새로 올라오는 글부터 게시해요

## 설정 방법

1. 이 저장소는 **공개(Public)** 로 두세요. 공개 저장소는 GitHub Actions가 무료예요.
2. 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `DISCORD_WEBHOOK_URL`
   - Secret: 디스코드 웹훅 주소 (채널 설정 → 연동 → 웹후크 → 웹후크 URL 복사)
3. 저장소 → **Actions** 탭 → `AION2 소식 알림` → **Run workflow** 로 한 번 실행해요.
   첫 실행은 기존 글을 기록만 하고, 이후 새 글부터 디스코드에 올라와요.

## 바꾸고 싶을 때

- 확인 주기: `.github/workflows/notify.yml` 의 `cron`
- 제외할 제목: `notify.py` 의 `BOARDS` → `exclude` (정규식)
- 카드 색상/이름: `notify.py` 의 `label`, `color`

## 참고

- 공식 기능이 아니라 홈페이지가 쓰는 공개 데이터를 읽는 방식이라, NC가 홈페이지 구조를 바꾸면 수정이 필요할 수 있어요.
- 공개 저장소는 60일 동안 활동이 없으면 예약 실행이 꺼져요. 새 글이 올라올 때마다 `state.json` 이 저장되므로 보통은 꺼지지 않아요.
