# demo-video 스킬

웹 서비스 시연 영상을 Claude Code 가 찍고 편집하는 스킬의 원본 저장소입니다. 관리자 백업용이고, **나눠 주는 곳은 Notion 하나입니다.** 쓰는 사람은 Notion 의 demo-video 페이지에서 설치 파일(`DEMO_VIDEO_INSTALL_<판>.html`)을 받아 설치하고, 소스를 보고 싶은 사람은 같은 곳의 원본 zip 을 받습니다. 이 문서는 스킬을 고치는 사람을 위한 것입니다.

나중에 회사 GitHub 조직 권한이 생기면, 이 저장소를 그쪽으로 옮겨 사내에서 저장소로 주고받는 방식으로 바꿀 계획입니다.

## 폴더

```
skill/demo-video/      스킬 본체. 설치하면 ~/.claude/skills/demo-video 가 된다
  VERSION              판 번호 X.Y.Z
docs/MANUAL.html       사용 설명서 원본. {{VERSION}} 자리에 판이 들어가 스킬 zip 과 설치 파일에 담긴다
tools/build_installer.py   dist/ 에 스킬 zip · 설치 파일 · 설명서를 만든다
tools/pull_local.sh        내 Mac 에 깔린 스킬을 skill/ 로 가져온다
CHANGELOG.md           판마다 바뀐 점
dist/                  만든 결과물 (git 에 올리지 않음)
```

## 고치는 법

1. 내 Mac 의 `~/.claude/skills/demo-video` 에서 고치고 실제 촬영·편집으로 확인합니다. 스킬은 그 자리에서 바로 쓰이기 때문에 이쪽이 빠릅니다.
2. `zsh tools/pull_local.sh` 로 저장소에 가져오고 `git diff` 로 바뀐 것을 봅니다.
3. 설명서에 영향이 있으면 `docs/MANUAL.html` 도 고칩니다. 설명서에는 쓰는 사람이 알아야 할 것만 적고, 실제로 확인한 것만 씁니다.
4. 브랜치에서 커밋하고 main 에 합칩니다.

문서는 Claude 가 읽는 지침입니다. 규칙을 늘리기보다 실제로 겪은 일을 `pitfalls.md` 에 남기고, 검사할 수 있는 것은 스크립트 검사로 바꾸는 쪽을 먼저 봅니다.

## 판 번호

`X.Y.Z`
- **Z**: 문서 문장만 고쳤을 때
- **Y**: 단계·규칙·도구를 더하거나 바꿨을 때
- **X**: 설치 위치나 부르는 법(`/demo-video`)이 바뀌었을 때

## 새 판 올리기

1. `skill/demo-video/VERSION` 을 올리고 `CHANGELOG.md` 에 바뀐 점을 적습니다.
2. main 에서 `python3 tools/build_installer.py` 를 돌립니다. 파일 지문(SHA-256)은 설치 파일 안에 들어가 Claude 가 설치할 때 자동으로 확인합니다. 같은 내용이면 같은 값이 나옵니다.
3. 설치 파일을 브라우저로 열어 버튼 두 개가 되는지 보고, 깨끗한 상태에서 설치 문구로 한 번 깔아 봅니다(`doctor.sh` 가 끝까지 도는지).
4. 커밋에 태그 `vX.Y.Z` 를 달고 올립니다.
5. Notion 페이지의 판 목록 DB 에 새 줄(판 · 상태 '최신' · 날짜 · 바뀐 점)을 더하고 설치 파일과 원본 zip 을 붙입니다. 줄 안에 '이 판에 든 것'을 적습니다. 앞 판은 상태를 '이전 판'으로 바꾸고, 페이지의 설명서도 새 판으로 바꿉니다.

설치 파일 안에는 스킬 전체가 들어 있습니다. 사내에서만 나누고, 바깥에서 열리는 링크로 올리지 않습니다.
