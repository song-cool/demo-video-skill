# 검토 문서 샘플 (review_html.py)

검토 문서(스토리보드 · 구간표 · 질문 검토 · 나레이션 원고)를 한 양식의 HTML 한 장으로 만든다.
이미지는 줄인 JPEG 로 파일 안에 들어가서 HTML 하나만 보내면 된다.

```bash
SK=~/.claude/skills/demo-video
uv run --no-project --with pillow python3 $SK/scripts/review_html.py spec.json            # → <out>_v1.html (있으면 _v2 …)
uv run --no-project --with pillow python3 $SK/scripts/review_html.py cuts.json --video out/demo_v3.mp4
```

경로는 spec 파일 위치 기준이다. 글자에는 `**굵게**`, `` `코드` `` 만 쓸 수 있고, em dash 는 쉼표로 바뀐다.

## 파일

| 파일 | 내용 |
|---|---|
| `sample_storyboard.json` → `sample_storyboard_v1.html` | 촬영 전 스토리보드 (그림 · 제목 카드 · 점선 상자 · 결정 표 · 추가 표) |
| `sample_cuts.json` → `sample_cuts_v1.html` | 편집 후 구간표. `sample_cuts_timeline.json` 은 edit_clips.py 가 남긴 표 그대로. 영상(`demo_clip_v1.mp4`, testsrc2 시험 영상)은 들어 있지 않아 다시 만들 때는 `--video` 로 준다 |
| `sample_questions.json` → `sample_questions_v1.html` | 질문 검토 (회차별 결과, 숫자 같은지) |
| `sample_narration.json` → `sample_narration_v1.html` | 나레이션 원고 표 (길이, 칸에 맞는지) |
| `img/` | 샘플용 회색 UI 목업 |

## 공통 키 (모든 kind)

| 키 | 뜻 |
|---|---|
| `kind` | `storyboard` · `cuts` · `questions` · `narration` |
| `title` · `summary` | 위에 붙는 머리말. summary 는 문자열 또는 목록, 뒤에 자동 집계가 붙는다 |
| `out` | 출력 경로 (확장자 · `_vN` 없이). 없으면 spec 이름 |
| `decisions` | `[{id, what, status, options, done}]` 결정 표. options 는 문자열 또는 목록, done 이면 ✓ |
| `tables` | `[{title, columns, rows, note}]` 그 밖의 표 (메시지 → 장면 등) |
| `found` | 맨 끝 "제품 이상한 점" 목록 |

## kind 별 키

**storyboard**: `blocks: [{title, scenes: [...]}]`

| 장면 키 | 뜻 |
|---|---|
| `id` · `title` · `duration` | 머리 줄 |
| `image` 또는 `card` | 캡처 경로, 또는 제목 카드 글자 (`"글자"` 또는 `{title, sub}`) |
| `boxes` | `[[x0, y0, x1, y1]]` 가릴 곳 점선 상자 (원본 이미지 픽셀) |
| `crop_top` | 위에서 잘라낼 픽셀 (공통으로도 줄 수 있음) |
| `tags` | `"글자"` 또는 `{text, tone}` (tone: info · ok · warn · bad) |
| `action` · `note` | 동작, 빨간 메모 (note 는 목록 가능) |
| `narration` | `{en, ko, speech_sec}` 또는 그 목록 (`id` 를 주면 앞에 붙는다). speech_sec 합이 요약에 나온다 |

**cuts**: `video` (편집된 영상), `timeline` (edit_clips.py 의 `<이름>_vN.json`), `sources` (src 번호 → 원본 이름, 없으면 `config` 의 sources),
`extra: {"구간 번호 | label | id": {desc, narration, mask}}`, `badge_threshold` (timeline 에 badge 값이 없을 때만).
구간마다 시작 · 가운데 · 끝 프레임 3장, 출력 시각 in → out, 길이, 배속(배지 구간은 알약), 원본 a–b. 구간에 `scene` 이 있으면 장면별로 묶는다. 모르는 키는 무시한다.

**questions**: `rows: [{id, question, ko, target, opinion, verdict, note, runs: [{n, path, secs, lang, numbers, verdict}]}]`.
verdict 는 통과/pass, 실패/fail, 그 밖은 보류. 회차 `numbers` 가 모두 같으면 "N회 숫자 같음", 다르면 "숫자 다름" 태그.

**narration**: `rows: [{id, scene, out, en, ko, sec | est_sec, slot_sec}]`, `wpm` (기본 150), `rate` (음성 배속).
`sec` 이 없으면 영어 단어 수로 추정한다. 맞음? = 길이 ≤ `slot_sec`.
