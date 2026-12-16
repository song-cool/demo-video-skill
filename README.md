# demo-video

웹 서비스 시연 영상을 [Claude Code](https://claude.com/claude-code) 가 찍고 편집하는 스킬입니다. Claude 가 Aside 브라우저를 사람처럼 조작하며 녹화하고(커서가 사람 손처럼 움직이고, 글자는 한 자씩 칩니다), 기다리는 구간 빨리 감기 · 제목 카드 · 확대 · AI 음성 나레이션과 자막까지 붙여 줍니다. 녹화는 따로 만든 창 하나만 뒤에서 찍기 때문에, 녹화하는 동안에도 내 화면으로 다른 일을 할 수 있습니다.

*A Claude Code skill that records and edits product demo videos of web apps: it drives the Aside browser with a human-like virtual cursor and real typing, records a dedicated window in the background, then edits with fast-forward badges, title cards, zooms, and optional AI narration with subtitles. Docs are in Korean.*

## 설치

macOS 에서 터미널에 한 줄:

```bash
curl -fsSL https://raw.githubusercontent.com/song-cool/demo-video-skill/main/install.sh | zsh
```

`~/.claude/skills/demo-video` 에 깔리고, 끝에 점검 결과가 나옵니다. 빠진 것이 있으면 '고치는 법'을 따라 깝니다. 그다음 Claude Code 를 다시 열고 `/demo-video` 로 부릅니다.

```text
/demo-video 우리 대시보드에서 지난주 리포트를 만드는 과정을 1분짜리 데모 영상으로 찍어 줘. PPT 에 넣을 거라 16:9 로.
```

## 업데이트

따로 할 일이 없습니다. `/demo-video` 를 부르면 하루에 한 번 새 판이 있는지 보고, 있으면 바뀐 점을 보여 주며 업데이트할지 묻습니다. 받는 것은 판 번호와 같은 태그(`vX.Y.Z`)뿐이고, 앞 판은 지우지 않고 휴지통으로 옮깁니다. 직접 하려면 설치 명령을 다시 돌리거나 이렇게 합니다.

```bash
zsh ~/.claude/skills/demo-video/scripts/update.sh check --force
zsh ~/.claude/skills/demo-video/scripts/update.sh apply
```

## 필요한 것

| 언제 | 필요한 것 |
| --- | --- |
| 항상 | macOS · Claude Code · python3 3.9 이상 · [uv](https://docs.astral.sh/uv/) · ffmpeg |
| 촬영할 때 | Aside 브라우저와 Aside CLI · 찍을 서비스에 미리 로그인해 둔 Aside · macOS 화면 기록 권한 |
| 편집할 때 | Pretendard 글꼴 (없으면 Apple SD Gothic Neo 로 대신함) |
| 가끔 | 모니터보다 큰 화면(세로 9:16 등): Xcode 명령행 도구 · 상업용 나레이션: Azure AI Speech 키 |

점검: `zsh ~/.claude/skills/demo-video/scripts/doctor.sh`

## 하는 일

흐름 → 스토리보드 → (나레이션 원고) → 카메라 밖 시험 → 드라이런(선택, 녹화해 그대로 씀) → 촬영 → 편집 → (음성 · 자막) 순서로 한 단계씩 끝냅니다. 단계마다 검토 문서를 HTML 로 보여 주고, 사용자가 "좋다"고 해야 넘어갑니다. 자세한 내용은 [사용 설명서](docs/MANUAL.html)에 있습니다.

지키는 것:
- 화면에 나온 숫자는 바꾸지 않습니다. 빨리 감은 구간에는 ×N 배지를 붙이고, 비교 영상은 양쪽 시간을 똑같이 흐르게 합니다.
- 로그인 · 비밀번호 · 결제는 사람이 합니다. 데이터를 바꾸거나 밖으로 보내는 동작은 먼저 묻습니다.
- 무료 음성(edge-tts)은 비공식 도구라 개인 · 내부용에만 씁니다. 밖으로 나가는 영상은 공식 Azure AI Speech 로 만들고, AI 음성임을 표기합니다.

## 폴더

```
skill/demo-video/      스킬 본체. 설치하면 ~/.claude/skills/demo-video 가 된다
  SKILL.md · shoot.md · edit.md · pitfalls.md   Claude 가 읽는 지침
  scripts/             촬영(shoot/) · 편집(edit/) · 점검(doctor.sh) · 업데이트(update.sh)
  templates/           장면 스크립트 · 실행기 · 검토 HTML 샘플
  VERSION              판 번호 X.Y.Z
docs/MANUAL.html       사용 설명서 ({{VERSION}} 자리에 판이 들어간다)
docs/INSTALL_GUIDE.md  사내 Notion 배포용 설치 순서
install.sh             공개 설치 한 줄의 본체
tools/build_release.py 사내 Notion 배포용 zip · 설명서 만들기 (CHANNEL=notion 을 넣는다)
tools/pull_local.sh    내 Mac 에 깔린 스킬을 skill/ 로 가져오기
```

## 고치기 · 판 올리기

1. `~/.claude/skills/demo-video` 에서 고치고 실제 촬영 · 편집으로 확인한 뒤 `zsh tools/pull_local.sh` 로 가져옵니다.
2. `skill/demo-video/VERSION` 을 올리고 `CHANGELOG.md` 에 바뀐 점을 적습니다. 판 번호는 문서만 고치면 Z, 단계 · 규칙 · 도구가 바뀌면 Y, 설치 위치나 부르는 법이 바뀌면 X 를 올립니다.
3. main 에 올리고 태그 `vX.Y.Z` 를 답니다. 이 태그가 올라가는 순간 공개 사용자에게 업데이트 안내가 갑니다.
4. 사내 Notion 에도 올릴 때는 `python3 tools/build_release.py` 로 zip 을 만들어 판 목록에 새 줄로 붙입니다.

이슈와 풀 리퀘스트를 환영합니다.

## 라이선스

[MIT](LICENSE)
