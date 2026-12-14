#!/usr/bin/env python3
"""편집된(무음) 영상에 TTS 나레이션과 일반 자막(반투명 검정 상자 + 흰 글씨)을 입힌다.

사용 (SE=~/.claude/skills/demo-video/scripts/edit; edge-tts·Pillow 필요 → uv 로 실행):
  nr() { uv run --no-project --with edge-tts --with pillow python3 $SE/narrate.py "$@"; }   # zsh: 변수 대신 함수
  nr voices                                   # 한국어(ko-KR)·일본어(ja-JP) 음성 + Multilingual 음성 목록 (성별)
  nr plan   narration.json --estimate         # TTS 없이 글자 수로 길이 추정 → 타이밍 표 (오류 있으면 종료 코드 1)
  nr plan   narration.json                    # 실제 TTS(캐시)로 길이 측정 → 타이밍 표
  nr render narration.json                    # plan(오류 없어야 함) → 음성 → 자막 → 합치기

narration.json (경로는 이 파일 위치 기준):
  {
    "preset": null,                      # (선택) "ko" | "en" | "ja" | "small_subs" 또는 목록 ["en", "small_subs"] (아래 PRESETS).
                                         #   뒤 것이 앞 것을 덮고, 이 파일에 직접 쓴 키(subtitle_style 안의 키 하나하나까지)가 항상 이긴다
                                         #   "ko": voice ko-KR-HyunsuMultilingualNeural, rate +50% (기본값과 같음)
                                         #   "en": voice en-US-AndrewMultilingualNeural, rate +10%
                                         #   "ja": voice ja-JP-NanamiNeural, rate +10% (남성 대안: ja-JP-KeitaNeural 을 voice 로)
                                         #   "small_subs": 작은 자막 (size_ratio 0.022, #0000008C, pad 12/6, 모서리 3, 폭 0.9,
                                         #                 line_max_chars 75 → 자연스러운 자리에서 나눔. bottom 은 기본 0.075 그대로)
                                         #   없으면 지금과 똑같다 (현수 +50%, 기본 자막)
    "video": "out/demo_v1.mp4",          # edit_clips 출력 (보통 무음)
    "timeline": "out/demo_v1.json",      # edit_clips 구간 표. 줄에 "seg" 나 "scene" 을 쓸 때만 필요
    "engine": "edge",                    # "edge"(기본) | "azure"
    "voice": "ko-KR-HyunsuMultilingualNeural",
    "rate": "+50%",                      # 기본 1.5배속
    "gap": 0.4,                          # 기준점 없는 줄: 앞 줄 음성 끝 + gap 에 시작 (첫 줄이면 gap 초)
    "lines": [
      {"text": "…", "seg": 0, "offset": 0.3},   # 시작 = segments[seg].out_start + offset
      {"text": "…", "scene": "빌드 대기", "offset": 0.3},
                                                # 시작 = scene(또는 label)이 이 이름인 첫 구간의 out_start + offset.
                                                #   배속을 바꿔도 장면에 붙어 다닌다. seg 와 함께 쓸 수 없음
      {"text": "…", "at": 7.5},                 # 출력 영상 기준 절대 초
      {"text": "…"},                            # 앞 줄을 따라감
      {"text": "첫 줄\n둘째 줄"},               # \n = 자막 안 손 줄바꿈 (그 조각은 카드 한 장 그대로)
      {"text": "카드 하나.\n\n카드 둘."}        # 빈 줄(\n\n) = 자막 카드 나눔. 음성에는 줄바꿈을 빼고 보낸다
    ],                                          #   (줄바꿈 없는 text 는 캐시 키도 예전과 같다)
    "subtitles": "burn",                 # "burn"(기본, 영상에 굽고 .srt 도 씀) | "srt"(.srt 만) | "none"
    "subtitle_style": {},                # 아래 SUB_STYLE 덮어쓰기 (overlay.py 스타일 키 + bottom/max_width/max_lines/line_max_chars)
                                         #   line_max_chars: null(기본) = 예전 나눔 (픽셀 폭에 맞춰 탐욕적으로 감쌈)
                                         #                   숫자 = 자연 나눔 (한 줄 최대 글자 수, 픽셀 폭도 함께 지킴)
    "bgm": null,                         # 또는 {"file": "music.mp3", "gain_db": -18, "start": 0}
                                         #   file 없이 {"gain_db": -10} 만 주면 입력 영상의 기존 오디오를 그 이득으로 bgm 처리
    "out_dir": null                      # 기본: 영상 옆
  }

타이밍 규칙 (plan):
  - 오류(ERROR): 음성이 다음 줄 시작 − 0.15초(숨 고르기)를 넘김 / 음성이 영상 끝을 넘김 / seg 번호 없음
    → 고치는 법: 문장을 줄이거나, 기준점(seg·offset·at)을 옮기거나, edit_clips 에서 그 장면을 늘리거나 느리게.
      음성을 정한 rate 보다 더 빠르게 만들지는 않는다.
    / scene 이름 없음 (timeline 에 있는 장면 이름을 함께 보여 줌)
    / TTS 가 잘림: 실측이 추정의 TRUNC_RATIO 미만이면 캐시를 지우고 한 번 다시 만들고, 그래도 짧으면 오류
      (이 검사의 추정은 라틴 낱말을 WPS_BASE 로, 나머지를 voice 언어 방식으로 따로 센다)
  - 경고(WARN): seg·scene 기준 줄이 그 구간(장면) out_end 를 넘어 다음 장면으로 넘어감
    / 손으로 나눈 카드가 max_lines 줄을 넘거나 폭을 넘어 다시 감싸짐
  - --estimate: 한국어 등 = 공백 뺀 글자 수 / (CPS_BASE × (1 + rate%/100)) 초. CPS_BASE 는 현수 +0% 실측(앞뒤 무음 다듬은 뒤)
                voice 가 en- 로 시작 = 낱말 수 / (WPS_BASE × (1 + rate%/100)) 초. WPS_BASE 는 앤드루 Multilingual 실측
                voice 가 ja- 로 시작 = 공백·부호 뺀 글자 수 / (JPS_BASE × (1 + rate%/100)) 초. JPS_BASE 는 나나미 실측(목소리별 값은 JPS_BY_VOICE)

자막 (일부러 평범하게, 서비스 UI 톤이 아님):
  Pretendard Medium, 크기 round(H×0.044), 흰 글씨, 배경 #000000B8(검정 약 72%. 자막만은 반투명 상자가 사용자 선택),
  모서리 4 · 좌우 여백 22 · 위아래 여백 10 (1080p 기준, H 비례 정수), 가운데 정렬, 상자 최대 폭 W×0.8,
  상자 아래 끝 = H − round(H×0.075), 가로 가운데, 정수 픽셀, 페이드 없음(딱 켜고 끔).
  - 카드 한 장 최대 2줄. 넘으면 문장을 , . ? ! 뒤 → 띄어쓰기 순으로 나눠 카드 여러 장, 음성 시간은 글자 수 비례로 나눔
  - line_max_chars 를 주면 자연 나눔: 문장 끝에서 카드를 나누고(한 줄에 들어가는 짧은 문장끼리는 묶음),
    카드가 line_max_chars × CARD_FILL 자를 넘으면 쉼표·콜론 뒤에서 카드 두 장으로, 한 줄이 넘으면 가운데 가까운
    자리에서 두 줄로. 자리 고르는 순서: 문장 부호 뒤 → 영어 접속사·전치사 앞 / 한국어 연결 어미 뒤 → 아무 띄어쓰기.
    나눈 뒤 낱말이 원문과 같은지 검사한다.
  - 일본어(가나가 있거나, 한자만 있고 한글이 없는 카드)는 띄어쓰기가 없으므로 line_max_chars 가 없어도 늘 자연 나눔:
    、。！？ 뒤 → 히라가나 다음 한자·가타카나가 시작하는 곳(조사·어미 뒤 새 낱말) → 아무 글자 사이(금칙: 、。ー ゃ 등은 줄 첫 글자로,
    「（ 는 줄 끝으로 보내지 않고, 영문 낱말 안은 끊지 않음) 순으로, 픽셀 폭(과 line_max_chars)에 맞춰 나눈다.
    글꼴: Pretendard 에는 가나가 없어 일본어 카드만 subtitle_style.font_ja(파일 경로) → 히라기노 角ゴシック W(굵기) (macOS 기본)
    → Noto Sans JP / Noto Sans CJK JP (~/Library/Fonts, /Library/Fonts) 순으로 처음 있는 글꼴을 쓴다.
    하나도 없으면 경고를 한 번 찍고 기본 글꼴로 대체한다 (이때는 가나가 □ 로 깨질 수 있으니 font_ja 를 지정).
    음성에 보낼 때 일본어 글자끼리 맞닿은 손 줄바꿈은 띄어쓰기 없이 붙인다.
  - text 안의 \n·\n\n 은 위 자동 나눔보다 앞선다 (손 줄바꿈 조각은 그대로, 빈 줄로 나눈 조각 중 \n 없는 것만 자동 나눔)
  - 표시: 음성 시작 ~ max(음성 끝 + 0.2, 시작 + 1.2 + 0.06×글자수), 단 다음 카드 시작 − 0.05 와 영상 끝을 넘지 않음
  - SRT 는 같은 카드·같은 시간 (subtitles 가 "none" 이 아니면 항상)

TTS:
  - 캐시: narration.json 옆 narration_cache/<sha1(engine|voice|rate|text)>.wav (48 kHz 모노 s16, 앞뒤 무음 다듬은 것)
  - edge: edge_tts.Communicate(text, voice, rate=rate).save(mp3) → ffmpeg 로 wav. 비공식 Edge 소리내어 읽기 엔드포인트다
    (개인·사내용은 무방, 상업 영상은 engine "azure" 로 본인 키 사용).
  - azure: REST (표준 라이브러리 urllib). 키는 환경 변수에서만 읽고 출력하지 않는다.
    ※ 키 없이 작성, 검증 안 됨.
      export AZURE_SPEECH_KEY=…  AZURE_SPEECH_REGION=koreacentral   (본인 터미널에서)

오디오:
  - 나레이션 트랙은 Python 으로 만든다 (48 kHz 모노, 영상 길이 = frames/fps 정확히).
  - bgm 이 있으면(또는 입력 영상에 오디오가 있으면 그것을 bgm 으로): start 부터 영상 길이만큼, gain_db,
    나레이션을 사이드체인으로 sidechaincompress(덕킹), 페이드 인 0.3 / 아웃 1.2초, amix(normalize=0).
  - 음량: 2단계 loudnorm (I=-16, TP=-1.5, LRA=11, 측정값 + linear=true) → check.sh 의 −16±1 LUFS, ≤ −1 dBTP 통과.
출력 (영상 옆 또는 out_dir, 덮어쓰지 않음):
  <영상 이름>_nar_vN.mp4 (libx264 slow crf 12, yuv420p, bt709, +faststart, AAC 192k 48 kHz;
                          subtitles 가 burn 이 아니면 영상은 다시 인코딩하지 않고 복사)
  <같은 이름>.srt, <같은 이름>.wav (최종 믹스 오디오)
"""
import argparse
import array
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
import wave
from xml.sax.saxutils import escape as xml_escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overlay  # noqa: E402  (render_lines · load_font · wrap · scaled · STYLE_DEFAULT · SS · build_compose · versioned · probe)

# ── 설정값 ──────────────────────────────────────────────
ENGINE_DEFAULT = "edge"
VOICE_DEFAULT = "ko-KR-HyunsuMultilingualNeural"
RATE_DEFAULT = "+50%"              # 1.5배속
GAP_DEFAULT = 0.4                  # 기준점 없는 줄: 앞 줄 음성 끝 + gap
CPS_BASE = 5.5                     # 현수 +0%: 공백 뺀 한국어 글자/초 (다듬은 wav 10개 실측 중앙값 5.53, 약간 보수적)
WPS_BASE = 2.65                    # 앤드루 Multilingual +0%: 영어 낱말/초. 2026-10 영어 데모 영상 실측
                                   #   (+10%, 26줄) 중앙값 2.94 ÷ 1.1 = 2.67,
                                   #   약간 보수적. 같은 영상의 다듬은 캐시 wav 28개(+10%) 중앙값 3.06 ÷ 1.1 = 2.78 과도 맞음
JPS_BASE = 5.5                     # 나나미 +0% (일본어 기본): 공백·부호 뺀 일본어 글자/초. 10/26 실측, 아래 같은 4문장
                                   #   6.25 / 6.39 / 5.70 / 5.73, 중앙값 5.99. 케이타 쪽과 같은 비율로 보수적으로 잡아 5.5
JPS_BY_VOICE = {"ja-JP-NanamiNeural": JPS_BASE, "ja-JP-KeitaNeural": 6.0}   # 목소리별 값. 없는 일본어 목소리는 JPS_BASE
                                   # 케이타 +0%: 10/26 실측 (다듬은 wav, 글자/초):
                                   #   「AIエージェントは、採用や融資のような大事な判断を下すようになりました。」 34자 4.98s 6.83
                                   #   「規制も追いついてきており、すべてのAIサービスが満たすべき基準が形になりつつあります。」 41자 5.79s 7.08
                                   #   「資料をアップロードして種類を選ぶと、AIが基準に照らして内容を確認します。」 35자 5.54s 6.31
                                   #   「結果は実行するたびに変わるので、攻撃の計画と会話の流れをすべて記録しておきます。」 38자 5.99s 6.34
                                   #   중앙값 6.59 (+10% 로 잰 같은 문장 7.23 ÷ 1.1 = 6.57). 목소리 샘플
                                   #   ja_keita_+10.mp3 (42자, 다듬으면 6.92s) 는 ÷1.1 하면 약 5.5 라 한자가 많으면 느리다 → 6.0 (보수적)
TRUNC_RATIO = 0.55                 # TTS 실측이 추정의 이 비율보다 짧으면 잘린 것으로 본다 (edge-tts 가 첫 문장만 저장하는 일)
BREATH = 0.15                      # 다음 줄 시작 전 최소 숨 고르기(초)
SR = 48000                         # 나레이션 샘플레이트
TRIM_DB = -50                      # 이보다 작으면 무음으로 보고 앞뒤를 다듬는다 (dBFS)
TRIM_HEAD, TRIM_TAIL = 0.05, 0.10  # 다듬은 뒤 남기는 앞/뒤 여유(초)
SUB_HOLD = 0.2                     # 음성 끝난 뒤 자막을 더 보여주는 시간
READ_BASE, READ_PER_CHAR = 1.2, 0.06   # 카드 최소 표시 = 1.2 + 0.06 × 글자 수
SUB_GAP = 0.05                     # 다음 카드 시작 전에 끈다
LOUD = {"I": -16, "TP": -1.5, "LRA": 11}
BGM_DEFAULT = {"file": None, "gain_db": -18, "start": 0}
DUCK = "threshold=0.03:ratio=8:attack=20:release=400:makeup=1"
BGM_FADE_IN, BGM_FADE_OUT = 0.3, 1.2
AAC_BITRATE = "192k"
CRF, PRESET = 12, "slow"
REF_H = 1080                       # 아래 치수의 기준 높이
SUB_STYLE = {                      # overlay.STYLE_DEFAULT 위에 덮어씀 (1080p 기준 값)
    "font": "Pretendard", "weight": "Medium", "size": None,      # None → round(H × size_ratio)
    "size_ratio": 0.044,
    "text_color": "#FFFFFF", "bg_color": "#000000B8", "border_color": None, "border_width": 0,
    "radius": 4, "pad_x": 22, "pad_y": 10, "dot_color": None, "line_gap": 1.3, "scale": 1,
    "align": "center", "max_width": 0.8, "bottom": 0.075, "max_lines": 2,
    "line_max_chars": None,        # None = 예전 나눔. 숫자 = 자연 나눔의 한 줄 최대 글자 수 (공백 포함)
    "font_ja": None,               # 일본어 카드 글꼴 파일. None = JA_FONTS 에서 처음 있는 것
}
JA_FONT_W = {"Thin": 2, "Light": 3, "Regular": 4, "Medium": 5, "SemiBold": 6, "Bold": 7}   # weight → 히라기노 W 번호
JA_FONTS = [                       # 일본어 카드 글꼴 후보 ({w} = 히라기노 W 번호, {weight} = Medium 등). 없으면 기본 글꼴로 대체
    "/System/Library/Fonts/ヒラギノ角ゴシック W{w}.ttc",
    "~/Library/Fonts/NotoSansJP-{weight}.ttf", "~/Library/Fonts/NotoSansJP-{weight}.otf",
    "/Library/Fonts/NotoSansJP-{weight}.ttf", "/Library/Fonts/NotoSansJP-{weight}.otf",
    "~/Library/Fonts/NotoSansCJKjp-{weight}.otf", "/Library/Fonts/NotoSansCJKjp-{weight}.otf",
    "/System/Library/Fonts/ヒラギノ角ゴシック W5.ttc", "~/Library/Fonts/NotoSansJP-VariableFont_wght.ttf",
]
CARD_FILL = 1.45                   # 자연 나눔: 카드 한 장이 line_max_chars × 이 값(약 110자)을 넘으면 카드 두 장으로
PRESETS = {                        # "preset" 이름 → 기본값 위에 얹는 키 (직접 쓴 키가 이긴다)
    "ko": {"voice": VOICE_DEFAULT, "rate": RATE_DEFAULT},                  # 기본값과 같음 (적어 두는 용도)
    "en": {"voice": "en-US-AndrewMultilingualNeural", "rate": "+10%"},
    "ja": {"voice": "ja-JP-NanamiNeural", "rate": "+10%"},                 # 대안: ja-JP-KeitaNeural (남)
    "small_subs": {"subtitle_style": {           # 2026-10 영어 데모 영상에서 쓴 작은 자막 (LINE_MAX 75)
        "size_ratio": 0.022, "bg_color": "#0000008C", "pad_x": 12, "pad_y": 6, "radius": 3, "max_width": 0.9,
        "line_max_chars": 75}},
}
SENT_END = ".?!。？！…"             # 자연 나눔: 문장 끝 (카드 나눔 자리)
CLAUSE_END = ",:;，、"              # 자연 나눔: 절 끝 (카드·줄 나눔 자리)
EN_BEFORE = {                      # 자연 나눔: 이 낱말 앞에서 끊어도 자연스럽다 (영어 접속사·전치사·관계사)
    "and", "but", "or", "nor", "so", "yet", "because", "although", "though", "while", "when", "where", "whether",
    "which", "who", "whom", "whose", "that", "if", "unless", "until", "since", "than", "then", "as", "like",
    "to", "of", "in", "on", "at", "by", "for", "from", "with", "without", "into", "onto", "over", "under",
    "about", "across", "after", "before", "between", "through", "during", "against", "within", "such",
}
KO_AFTER = ("고", "며", "면", "서", "지만", "는데", "니까", "려면", "도록", "든지", "거나")   # 자연 나눔: 이 어미 뒤에서 끊는다
EDGE_NOTICE = ("안내: edge-tts 는 Microsoft Edge '소리내어 읽기'의 비공식 엔드포인트입니다. 개인·사내용으로는 괜찮지만, "
               "상업용 영상에는 engine 을 \"azure\" 로 바꾸고 본인 Azure Speech 키를 쓰세요.")
AZURE_URL = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
PUNCT = ",.?!，。？！…"


# ── 순수 함수 ───────────────────────────────────────────
def norm_rate(rate):
    """'50%' → '+50%'. edge-tts 는 부호 있는 퍼센트만 받는다. 반환: (문자열, 정수 퍼센트)."""
    m = re.fullmatch(r"\s*([+-]?)(\d+)\s*%\s*", str(rate))
    if not m:
        sys.exit(f"rate 형식 오류: {rate!r} (예: \"+50%\", \"+0%\", \"-10%\")")
    sign, n = m.group(1) or "+", int(m.group(2))
    return f"{sign}{n}%", (n if sign == "+" else -n)


def nchars(text):
    """공백 뺀 글자 수."""
    return len(re.sub(r"\s", "", text))


def nwords(text):
    """띄어쓰기로 나눈 낱말 수 (영어 추정용)."""
    return len(text.split())


def njchars(text):
    """공백·문장 부호·기호 뺀 글자 수 (일본어 추정용. 장음 ー 는 글자로 셈)."""
    return sum(1 for ch in text if unicodedata.category(ch)[0] not in "PZSC")


def voice_lang(voice):
    """추정 방식을 고르는 언어: voice 가 en- 로 시작하면 "en", ja- 면 "ja", 그 밖은 "ko"(예전과 같은 글자 수 추정)."""
    v = str(voice or "").lower()
    return "en" if v.startswith("en-") else ("ja" if v.startswith("ja-") else "ko")


def count_units(text, voice):
    """추정에 쓰는 단위 수: ko 글자 · en 낱말 · ja 부호 뺀 글자."""
    return {"en": nwords, "ja": njchars}.get(voice_lang(voice), nchars)(text)


def jps_of(voice):
    """일본어 목소리의 글자/초 (+0% 기준)."""
    return JPS_BY_VOICE.get(voice or "", JPS_BASE)


def estimate_seconds(text, rate_pct, voice=None):
    lang = voice_lang(voice)
    if lang == "en":
        return nwords(text) / (WPS_BASE * (1 + rate_pct / 100))
    if lang == "ja":
        return njchars(text) / (jps_of(voice) * (1 + rate_pct / 100))
    return nchars(text) / (CPS_BASE * (1 + rate_pct / 100))


def guard_seconds(text, rate_pct, voice):
    """잘림 검사용 추정: 라틴 낱말 덩어리는 WPS_BASE 로, 나머지는 voice 언어 방식으로 (한국어 음성이 읽는 영어 제품명 등).
    --estimate 표는 그대로 estimate_seconds 를 쓴다."""
    if voice_lang(voice) == "en":
        return estimate_seconds(text, rate_pct, voice)
    latin = re.findall(r"[A-Za-z0-9][A-Za-z0-9'’.\-]*", text)
    rest = re.sub(r"[A-Za-z0-9][A-Za-z0-9'’.\-]*", " ", text)
    f = 1 + rate_pct / 100
    return len(latin) / (WPS_BASE * f) + (estimate_seconds(rest, rate_pct, voice) if rest.strip() else 0.0)


def is_ja_char(ch):
    """일본어 글자(가나·한자·전각 부호)인가. 한글은 아니다."""
    o = ord(ch)
    return (0x3000 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF
            or 0xFF00 <= o <= 0xFFEF)


def is_japanese(text):
    """가나가 있거나, 한자가 있고 한글이 없으면 일본어로 본다 (글꼴·띄어쓰기 없는 나눔에 씀)."""
    if re.search(r"[\u3040-\u30FF]", text):
        return True
    return bool(re.search(r"[\u4E00-\u9FFF]", text)) and not re.search(r"[\uAC00-\uD7A3]", text)


def voice_text(raw):
    """음성에 보낼 글: 손 줄바꿈을 뺀 한 줄. 일본어 글자끼리 맞닿은 줄바꿈은 붙이고 나머지는 띄어쓰기 하나.
    줄바꿈 없는 글은 예전과 똑같이 " ".join(split()) 이라 캐시 키가 그대로다."""
    out = ""
    for part in (" ".join(q.split()) for q in str(raw).split("\n")):
        if not part:
            continue
        if out and not (is_ja_char(out[-1]) and is_ja_char(part[0])):
            out += " "
        out += part
    return out


def manual_cards(raw):
    """text 의 손 나눔 → [(조각, 손 줄바꿈 있음)]. 빈 줄 = 카드 나눔, \n = 카드 안 줄바꿈 (줄마다 공백 정리)."""
    out = []
    for blk in re.split(r"\n\s*\n", str(raw)):
        lines = [" ".join(q.split()) for q in blk.split("\n") if q.strip()]
        if lines:
            out.append(("\n".join(lines), len(lines) > 1))
    return out


# ── 자연 나눔 (순수 함수, 폭 판정 fits 는 밖에서 받는다) ─────────
JA_NO_START = "、。，．！？）」』】〕〉》ーぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ・：；…‥"   # 줄 첫 글자로 오면 안 됨
JA_NO_END = "（「『【〔〈《"                                                              # 줄 끝 글자로 오면 안 됨
JA_SMALL = "ぁぃぅぇぉっゃゅょゎ"                                                          # 작은 가나 뒤는 등급 1 로 보지 않음


def cut_points(seg):
    """나눔 자리 [(i, 등급)]: 왼쪽 seg[:i].rstrip() | 오른쪽 seg[i:].lstrip().
    등급 0 = 문장·절 부호 뒤, 1 = 영어 접속사·전치사 앞 / 한국어 연결 어미 뒤 / 일본어 히라가나 → 한자·가타카나 사이, 2 = 그 밖.
    띄어쓰기마다 한 자리, 일본어 글자 사이는 금칙(JA_NO_START·JA_NO_END)을 지키는 글자 사이마다 한 자리."""
    pts, n = [], len(seg)
    kanji_kata = lambda ch: bool(re.match(r"[\u30A0-\u30FF\u4E00-\u9FFF]", ch))
    for i in range(1, n):
        a, b = seg[i - 1], seg[i]
        if b == " " and a != " ":
            left, right = seg[:i], seg[i + 1:].lstrip()
            if not right:
                continue
            nxt = re.sub(r"^\W+|\W+$", "", right.split(" ")[0]).lower()
            prev = left.split(" ")[-1]
            if a in SENT_END + CLAUSE_END or a in "」』）":
                tier = 0
            elif nxt in EN_BEFORE or re.sub(r"\W+$", "", prev).endswith(KO_AFTER):
                tier = 1
            else:
                tier = 2
            pts.append((i, tier))
        elif a != " " and b != " " and (is_ja_char(a) or is_ja_char(b)):
            if b in JA_NO_START or a in JA_NO_END or (a.isascii() and a.isalnum()) and (b.isascii() and b.isalnum()):
                continue
            if a in "、。！？，．」』）":
                tier = 0
            elif re.match(r"[\u3041-\u3096]", a) and a not in JA_SMALL and kanji_kata(b):
                tier = 1                                  # 히라가나 → 한자·가타카나 (조사·어미 뒤 새 낱말)
            else:
                tier = 2
            pts.append((i, tier))
    return pts


def best_cut(seg, ok, target, strict):
    """target 에 가까운 나눔 자리 i. 고르는 순서: ok 인 등급 0(길이 20~80% 안) → ok 인 등급 1(같은 범위) → ok 인 아무 자리.
    strict 가 아니면 이어서 ok 아닌 등급 0 → 등급 1 → 아무 자리 (BREAKS 처럼 말이 끊기는 곳을 먼저). 없으면 None."""
    n = len(seg)
    pts = [(i, t) for i, t in cut_points(seg) if seg[:i].strip() and seg[i:].strip()]
    inwin = lambda i: 0.2 < i / n < 0.8
    tiers = [[i for i, t in pts if t == 0 and inwin(i)], [i for i, t in pts if t == 1 and inwin(i)], [i for i, _ in pts]]
    good = lambda i: ok(seg[:i].rstrip(), seg[i:].lstrip())
    passes = [[i for i in tr if good(i)] for tr in tiers] + ([] if strict else tiers)
    for cand in passes:
        if cand:
            return min(cand, key=lambda i: abs(i - target))
    return None


def layout_lines(seg, fits, k):
    """seg 를 k 줄 이하로: 한 줄에 들어가면 그대로, 아니면 가운데(2줄이면 1/2, 3줄이면 1/3) 가까운 자연스러운 자리에서.
    줄마다 fits 를 지키지 못하면 None."""
    if fits(seg):
        return [seg]
    for m in range(2, k + 1):
        i = best_cut(seg, lambda l, r, m=m: fits(l) and layout_lines(r, fits, m - 1) is not None, len(seg) / m, True)
        if i is not None:
            return [seg[:i].rstrip()] + layout_lines(seg[i:].lstrip(), fits, m - 1)
    return None


def sentence_spans(text):
    """문장 끝(. ? ! 뒤 띄어쓰기, 。？！ 뒤)에서 나눈 원문 구간 [(시작, 끝)] (부분 문자열이라 낱말이 바뀌지 않는다)."""
    out, s0 = [], 0
    for m in re.finditer(r"(?<=[.!?])\s+|(?<=[。？！])(?=\S)", text):
        if text[s0:m.start()].strip():
            out.append((s0, m.start()))
        s0 = m.end()
    if text[s0:].strip():
        out.append((s0, len(text)))
    return out


def natural_cards(text, fits, max_lines, line_max):
    """자연 나눔 (2026-10 영어 데모 영상의 자막 나눔을 옮겨 일반화).
    1) 문장으로 나누고, 한 줄에 함께 들어가는 문장끼리는 한 카드로 묶는다
    2) 카드가 line_max × CARD_FILL 자를 넘거나 max_lines 줄에 안 들어가면 말이 끊기는 곳에서 카드 두 장으로 (재귀)
    3) 카드 안은 layout_lines 로 줄을 나눠 \n 으로 잇는다. 반환: 카드 글 목록."""
    cap = line_max * CARD_FILL if (line_max and max_lines > 1) else line_max
    card_ok = lambda q: (cap is None or len(q) <= cap) and layout_lines(q, fits, max_lines) is not None
    merged = []
    for a, b in sentence_spans(text):
        if merged and fits(text[merged[-1][0]:b].strip()):
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    cards = [text[a:b].strip() for a, b in merged]

    def split_long(q):
        if card_ok(q):
            return [q]
        i = best_cut(q, lambda l, r: card_ok(l) and card_ok(r), len(q) / 2, False)
        if i is None:
            return [q]
        return split_long(q[:i].rstrip()) + split_long(q[i:].lstrip())

    out = []
    for q in (r for cd in cards for r in split_long(cd)):
        lines = layout_lines(q, fits, max_lines)
        out.append("\n".join(lines) if lines else q)
    flat = lambda t: re.sub(r"\s", "", t)
    assert flat("".join(out)) == flat(text), f"자막 나눔 뒤 글자가 원문과 다름: {text!r}"
    if not is_japanese(text):
        assert " ".join(" ".join(out).split()) == " ".join(text.split()), f"자막 나눔 뒤 낱말이 원문과 다름: {text!r}"
    return out


def seg_names(s):
    """구간이 장면 이름으로 쓰이는 값들: scene 키(있으면), label (빈 값 제외)."""
    return [str(v) for v in (s.get("scene"), s.get("label")) if v not in (None, "")]


def find_scene(segs, name):
    """이름이 맞는 첫 구간부터 같은 이름이 이어지는 마지막 구간까지 → (out_start, out_end). 없으면 None."""
    segs = segs or []
    idx = [i for i, s in enumerate(segs) if str(name) in seg_names(s)]
    if not idx:
        return None
    i1 = idx[0]
    while i1 + 1 < len(segs) and str(name) in seg_names(segs[i1 + 1]):
        i1 += 1
    return segs[idx[0]]["out_start"], segs[i1]["out_end"]


def known_scenes(segs):
    out = []
    for s in segs or []:
        for v in seg_names(s):
            if v not in out:
                out.append(v)
    return out


def apply_presets(cfg):
    """preset(문자열 또는 목록)을 펼친 설정. 뒤 프리셋이 앞을 덮고, cfg 에 직접 쓴 키가 다 이긴다 (subtitle_style 은 키 단위)."""
    names = cfg.get("preset") or []
    names = [names] if isinstance(names, str) else list(names)
    top, style = {}, {}
    for nm in names:
        if nm not in PRESETS:
            sys.exit(f"preset {nm!r} 없음 (있는 것: {', '.join(PRESETS)})")
        top.update({k: v for k, v in PRESETS[nm].items() if k != "subtitle_style"})
        style.update(PRESETS[nm].get("subtitle_style") or {})
    out = {**top, **cfg}
    if style or "subtitle_style" in cfg:
        out["subtitle_style"] = {**style, **(cfg.get("subtitle_style") or {})}
    return out


def cache_key(engine, voice, rate, text):
    return hashlib.sha1(f"{engine}|{voice}|{rate}|{text}".encode("utf-8")).hexdigest()


def srt_time(t):
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_t(t):
    return "-" if t is None else f"{t:6.2f}"


def anchor_label(ln):
    if "seg" in ln:
        return f"seg{ln['seg']}{float(ln.get('offset', 0)):+.2f}"
    if "scene" in ln:
        nm = str(ln["scene"])
        return f"{nm if len(nm) <= 5 else nm[:4] + '…'}{float(ln.get('offset', 0)):+.2f}"
    if "at" in ln:
        return f"@{float(ln['at']):.2f}"
    return "따라감"


def schedule(lines, durs, segs, gap):
    """줄마다 시작초. 기준점 없는 줄은 앞 줄 음성 끝 + gap. seg 번호나 scene 이름이 틀리면 None."""
    starts, prev_end = [], None
    for ln, d in zip(lines, durs):
        if "seg" in ln:
            k = int(ln["seg"])
            st = segs[k]["out_start"] + float(ln.get("offset", 0)) if segs and 0 <= k < len(segs) else None
        elif "scene" in ln:
            sp = find_scene(segs, ln["scene"])
            st = sp[0] + float(ln.get("offset", 0)) if sp else None
        elif "at" in ln:
            st = float(ln["at"])
        else:
            st = (prev_end if prev_end is not None else 0.0) + gap
        starts.append(st)
        if st is not None:
            prev_end = st + d
    return starts


def check_lines(lines, starts, durs, segs, video_dur):
    """줄마다 (상태, [(수준, 메시지)]). 상태·수준: OK | WARN | ERROR."""
    res = []
    for i, (ln, st, d) in enumerate(zip(lines, starts, durs)):
        msgs, status = [], "OK"
        if st is None and "scene" in ln:
            names = known_scenes(segs)
            res.append(("ERROR", [("ERROR", f"줄 {i}: scene {ln['scene']!r} 없음 (timeline 장면: "
                                            f"{', '.join(names) if names else '이름 있는 구간 없음'}) → 이름을 고치거나 "
                                            f"edit_clips 구간에 label/scene 을 다세요.")]))
            continue
        if st is None:
            nseg = len(segs) if segs else 0
            res.append(("ERROR", [("ERROR", f"줄 {i}: seg {ln.get('seg')} 없음 (timeline 구간 {nseg}개) → seg 번호를 고치거나 timeline 을 지정하세요.")]))
            continue
        end = st + d
        if st < 0:
            status = "ERROR"
            msgs.append(("ERROR", f"줄 {i}: 시작 {st:.2f}s 가 0 보다 앞 → offset/at 을 0 이상으로 옮기세요."))
        nxt = next((starts[j] for j in range(i + 1, len(lines)) if starts[j] is not None), None)
        if nxt is not None and end + BREATH > nxt:
            status = "ERROR"
            over = end + BREATH - nxt
            msgs.append(("ERROR", f"줄 {i}: 음성이 {end:.2f}s 에 끝나 다음 줄 시작 {nxt:.2f}s 와 겹침 "
                        f"(숨 고르기 {BREATH}s 포함 {over:.2f}s 초과) → 문장을 줄이거나, 이 줄을 앞당기거나 다음 줄 기준점을 "
                        f"{over:.2f}s 이상 뒤로 옮기거나, edit_clips 에서 이 장면을 늘리거나 느리게 하세요 "
                        f"(음성을 정한 rate 보다 더 빠르게 하지는 않습니다)."))
        if end > video_dur + 1e-6:
            status = "ERROR"
            msgs.append(("ERROR", f"줄 {i}: 음성이 {end:.2f}s 에 끝나 영상 끝 {video_dur:.2f}s 를 넘김 ({end - video_dur:.2f}s) "
                        f"→ 문장을 줄이거나, 기준점을 앞당기거나, edit_clips 에서 마지막 장면을 늘리거나 느리게 하세요 (음성을 정한 rate 보다 더 빠르게 하지는 않습니다)."))
        if "seg" in ln and segs:
            se = segs[int(ln["seg"])]["out_end"]
            if end > se + 1e-6:
                if status == "OK":
                    status = "WARN"
                msgs.append(("WARN", f"줄 {i}: seg {ln['seg']} 끝 {se:.2f}s 를 {end - se:.2f}s 넘어 다음 장면으로 이어짐 "
                            f"→ 의도가 아니면 문장을 줄이거나 offset 을 앞당기거나 그 장면을 늘리세요."))
        if "scene" in ln and "seg" not in ln:
            se = find_scene(segs, ln["scene"])[1]
            if end > se + 1e-6:
                if status == "OK":
                    status = "WARN"
                msgs.append(("WARN", f"줄 {i}: scene {ln['scene']!r} 끝 {se:.2f}s 를 {end - se:.2f}s 넘어 다음 장면으로 이어짐 "
                            f"→ 의도가 아니면 문장을 줄이거나 offset 을 앞당기거나 그 장면을 늘리세요."))
        res.append((status, msgs))
    return res


# ── 설정 읽기 ───────────────────────────────────────────
def load_config(path):
    path = os.path.abspath(path)
    cfg = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(path)
    rel = lambda p: p if os.path.isabs(os.path.expanduser(p)) else os.path.join(base, os.path.expanduser(p))
    c = {"engine": ENGINE_DEFAULT, "voice": VOICE_DEFAULT, "rate": RATE_DEFAULT, "gap": GAP_DEFAULT,
         "subtitles": "burn", "subtitle_style": {}, "bgm": None, "out_dir": None, "timeline": None,
         **apply_presets(cfg)}
    c["_base"] = base
    if "video" not in c:
        sys.exit("narration.json 에 video 가 없습니다.")
    c["video"] = os.path.expanduser(rel(c["video"]))
    if not os.path.exists(c["video"]):
        sys.exit(f"영상 없음: {c['video']}")
    if c["timeline"]:
        c["timeline"] = os.path.expanduser(rel(c["timeline"]))
    c["out_dir"] = os.path.expanduser(rel(c["out_dir"])) if c["out_dir"] else os.path.dirname(c["video"])
    if c["engine"] not in ("edge", "azure"):
        sys.exit("engine 은 edge 또는 azure")
    if c["subtitles"] not in ("burn", "srt", "none"):
        sys.exit("subtitles 는 burn, srt, none 중 하나")
    c["rate"], c["rate_pct"] = norm_rate(c["rate"])
    c["gap"] = float(c["gap"])
    lines = c.get("lines") or []
    if not lines:
        sys.exit("lines 가 비어 있습니다.")
    for i, ln in enumerate(lines):
        if not str(ln.get("text", "")).strip():
            sys.exit(f"줄 {i}: text 가 비어 있습니다.")
        if "seg" in ln and "scene" in ln:
            sys.exit(f"줄 {i}: seg 와 scene 은 함께 쓸 수 없습니다 (하나만 고르세요).")
        ln["sub"] = str(ln["text"])                 # 자막 원문: 손 줄바꿈(\n)·카드 나눔(\n\n) 유지
        ln["text"] = voice_text(ln["text"])         # 음성: 한 줄 (줄바꿈 없는 글은 예전과 같아 캐시도 그대로)
    c["lines"] = lines
    c["segments"] = None
    if any("seg" in ln or "scene" in ln for ln in lines) and not c["timeline"]:
        sys.exit("\"seg\"·\"scene\" 기준 줄이 있으면 timeline(edit_clips 의 _vN.json)을 지정해야 합니다.")
    if c["timeline"]:
        if not os.path.exists(c["timeline"]):
            sys.exit(f"timeline 없음: {c['timeline']}")
        c["_tl"] = json.load(open(c["timeline"], encoding="utf-8"))
        c["segments"] = c["_tl"].get("segments")
    if c["bgm"]:
        b = {**BGM_DEFAULT, **c["bgm"]}
        if b["file"]:
            b["file"] = os.path.expanduser(rel(b["file"]))
            if not os.path.exists(b["file"]):
                sys.exit(f"bgm 파일 없음: {b['file']}")
        c["bgm"] = b
    c["cache_dir"] = os.path.join(base, "narration_cache")
    return c


def video_info(c):
    """(W, H, fps, 길이, 프레임 수, 오디오 있음). 길이는 sidecar 의 frames/fps 를 우선한다."""
    W, H, fps, dur = overlay.probe(c["video"])
    frames = None
    tl = c.get("_tl")
    if tl and os.path.basename(tl.get("out", "")) == os.path.basename(c["video"]) and tl.get("frames"):
        frames, fps = int(tl["frames"]), float(tl["fps"])
    if frames is None:
        r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_packets", "-of", "csv=p=0", c["video"]], capture_output=True, text=True)
        try:
            frames = int(r.stdout.strip())
        except ValueError:
            frames = int(round(dur * fps))
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", c["video"]], capture_output=True, text=True)
    has_audio = bool(r.stdout.strip())
    return W, H, fps, frames / fps, frames, has_audio


# ── TTS ─────────────────────────────────────────────────
def read_wav(path):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        a = array.array("h")
        a.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        a.byteswap()
    return a


def write_wav(path, samples):
    a = array.array("h", samples)
    if sys.byteorder == "big":
        a.byteswap()
    tmp = path + ".part"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(a.tobytes())
    os.replace(tmp, path)


def trim_silence(a):
    """앞뒤 무음 제거 (앞 50 ms, 뒤 100 ms 남김)."""
    thr = int(32768 * 10 ** (TRIM_DB / 20))
    n = len(a)
    i0 = next((i for i in range(n) if abs(a[i]) > thr), None)
    if i0 is None:
        return a
    i1 = next(i for i in range(n - 1, -1, -1) if abs(a[i]) > thr)
    lo = max(0, i0 - int(TRIM_HEAD * SR))
    hi = min(n, i1 + 1 + int(TRIM_TAIL * SR))
    return a[lo:hi]


def to_wav48(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le",
                    dst], check=True)


def synth_edge(text, voice, rate, mp3):
    import edge_tts
    last = None
    tries = 3
    for attempt in range(tries):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(mp3))
            if os.path.getsize(mp3) > 0:
                return
        except Exception as e:  # edge-tts NoAudioReceived 등: 잠깐 뒤 다시
            last = e
        if attempt + 1 < tries:
            print(f"  edge-tts 다시 시도 {attempt + 2}/{tries} …", file=sys.stderr)
    sys.exit(f"edge-tts 실패: {last} (voice={voice}, rate={rate}). 네트워크·음성 이름을 확인하세요.")


def synth_azure(text, voice, rate, out_wav):
    """키 없이 작성, 검증 안 됨."""
    key, region = os.environ.get("AZURE_SPEECH_KEY"), os.environ.get("AZURE_SPEECH_REGION")
    if not key or not region:
        sys.exit("Azure 키가 없습니다. 본인 터미널에서 환경 변수를 설정한 뒤 다시 실행하세요 (키를 채팅에 붙여 넣지 마세요):\n"
                 "  export AZURE_SPEECH_KEY=…  AZURE_SPEECH_REGION=koreacentral")
    lang = "-".join(voice.split("-")[:2]) or "ko-KR"
    ssml = (f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{xml_escape(lang)}">'
            f'<voice name="{xml_escape(voice, {chr(34): "&quot;"})}"><prosody rate="{rate}">{xml_escape(text)}</prosody>'
            '</voice></speak>')
    req = urllib.request.Request(AZURE_URL.format(region=region), data=ssml.encode("utf-8"), method="POST", headers={
        "Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm", "User-Agent": "demo-video-narrate"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Azure TTS 실패: HTTP {e.code} {e.reason} (지역·음성 이름·키 권한을 확인하세요)")
    except urllib.error.URLError as e:
        sys.exit(f"Azure TTS 연결 실패: {e.reason}")
    with open(out_wav, "wb") as f:
        f.write(data)


def tts(c, text):
    """캐시된(다듬은) wav 경로."""
    os.makedirs(c["cache_dir"], exist_ok=True)
    path = os.path.join(c["cache_dir"], cache_key(c["engine"], c["voice"], c["rate"], text) + ".wav")
    if os.path.exists(path):
        return path
    with tempfile.TemporaryDirectory(prefix="narrate_") as tmp:
        raw = os.path.join(tmp, "raw.wav")
        if c["engine"] == "edge":
            mp3 = os.path.join(tmp, "tts.mp3")
            synth_edge(text, c["voice"], c["rate"], mp3)
            to_wav48(mp3, raw)
        else:
            got = os.path.join(tmp, "azure.wav")
            synth_azure(text, c["voice"], c["rate"], got)
            to_wav48(got, raw)
        write_wav(path, trim_silence(read_wav(raw)))
    print(f"  TTS 생성: {text[:24]}{'…' if len(text) > 24 else ''}", file=sys.stderr)
    return path


def wav_seconds(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / w.getframerate()


def tts_checked(c, i, text):
    """잘린 TTS 막기: 실측이 추정의 TRUNC_RATIO 미만이면 캐시를 지우고 한 번 다시. 반환 (경로, 길이, None | (길이, 추정))."""
    est = guard_seconds(text, c["rate_pct"], c["voice"])
    path = tts(c, text)
    d = wav_seconds(path)
    if d >= TRUNC_RATIO * est:
        return path, d, None
    print(f"  경고: 줄 {i} TTS 가 잘린 듯 ({d:.2f}s < 추정 {est:.2f}s × {TRUNC_RATIO}) → 캐시를 지우고 다시 만듭니다.",
          file=sys.stderr)
    os.remove(path)
    path = tts(c, text)
    d = wav_seconds(path)
    return path, d, (None if d >= TRUNC_RATIO * est else (d, est))


def cmd_voices(_a):
    import edge_tts
    vs = asyncio.run(edge_tts.list_voices())
    pick = [v for v in vs if v["Locale"].startswith(("ko-KR", "ja-JP")) or "Multilingual" in v["ShortName"]]
    pick.sort(key=lambda v: (not v["Locale"].startswith("ko-KR"), v["Locale"], v["ShortName"]))
    g = {"Male": "남", "Female": "여"}
    print(f"{'음성':<44} {'성별':<3} 로캘")
    for v in pick:
        mark = "  ← 기본" if v["ShortName"] == VOICE_DEFAULT else ""
        print(f"{v['ShortName']:<44} {g.get(v['Gender'], v['Gender']):<3} {v['Locale']}{mark}")
    print(f"\n한국어 {sum(v['Locale'].startswith('ko-KR') for v in pick)}개 · 일본어 {sum(v['Locale'].startswith('ja-JP') for v in pick)}개 · Multilingual "
          f"{sum('Multilingual' in v['ShortName'] for v in pick)}개 (Multilingual 음성은 한국어도 읽는다)")


# ── 자막 카드 ───────────────────────────────────────────
def sub_style(c, H):
    st = {**overlay.STYLE_DEFAULT, **SUB_STYLE, **(c.get("subtitle_style") or {})}
    user = c.get("subtitle_style") or {}
    k = H / REF_H
    if st.get("size") is None:
        st["size"] = int(round(H * st["size_ratio"]))
    for key in ("radius", "pad_x", "pad_y", "border_width"):
        if key not in user:
            st[key] = int(round((st[key] or 0) * k))
    st["scale"] = 1
    return overlay.scaled(st)


def load_ja_font(style, px):
    """일본어 카드 글꼴: font_ja → JA_FONTS 에서 처음 있는 파일. 하나도 없으면 None (기본 글꼴로 대체, 글자가 □ 로 깨질 수 있음)."""
    w = style.get("weight") or "Medium"
    cands = ([style["font_ja"]] if style.get("font_ja") else []) + [
        f.format(w=JA_FONT_W.get(w, 5), weight=w) for f in JA_FONTS]
    from PIL import ImageFont
    for f in cands:
        f = os.path.expanduser(f)
        if os.path.exists(f):
            return ImageFont.truetype(f, px)
    return None


class Subs:
    def __init__(self, c, W, H):
        self.s = sub_style(c, H)
        self.W, self.H = W, H
        self.font = overlay.load_font(self.s, int(round(self.s["size"] * overlay.SS)))
        self._font_ja = False                       # 처음 일본어 카드를 만날 때 읽는다
        self.max_text = (W * self.s["max_width"] - 2 * self.s["pad_x"]) * overlay.SS
        self.max_lines = int(self.s["max_lines"])
        self.line_max = self.s.get("line_max_chars")

    def font_for(self, text):
        """일본어 카드는 일본어 글꼴 (Pretendard 에는 가나가 없다). 없으면 경고 한 번 뒤 기본 글꼴."""
        if not is_japanese(text):
            return self.font
        if self._font_ja is False:
            self._font_ja = load_ja_font(self.s, int(round(self.s["size"] * overlay.SS)))
            if self._font_ja is None:
                print("경고: 일본어 글꼴(히라기노 角ゴシック·Noto Sans JP) 없음 → 기본 글꼴로 대체 (가나가 □ 로 깨질 수 있음). "
                      "subtitle_style.font_ja 에 글꼴 파일을 지정하세요.", file=sys.stderr)
        return self._font_ja or self.font

    def wrap(self, text):
        return overlay.wrap(text, self.font_for(text), self.max_text)

    def fits(self, text):
        return len(self.wrap(text)) <= self.max_lines

    def fits_line(self, text):
        """자연 나눔의 한 줄 판정: 픽셀 폭 안, line_max_chars 가 있으면 그 글자 수 이하."""
        return (self.font_for(text).getlength(text) <= self.max_text
                and (self.line_max is None or len(text) <= self.line_max))

    def cards(self, raw):
        """자막 원문 → 카드 글 목록 (카드 안 줄바꿈은 \n). 손 나눔이 먼저, 손 줄바꿈 없는 조각만 자동으로 나눈다.
        자동: line_max_chars 가 있거나 일본어면 자연 나눔, 아니면 예전 나눔(chunks)."""
        out = []
        for piece, manual in manual_cards(raw):
            if manual:
                out.append(piece)
            elif self.line_max is not None or is_japanese(piece):
                out += natural_cards(piece, self.fits_line, self.max_lines, self.line_max)
            else:
                out += self.chunks(piece)
        return out

    def _split_words(self, words):
        """띄어쓰기 단위로 나눔: 필요한 장 수를 탐욕적으로 구한 뒤 글자 수를 고르게."""
        greedy, cur = [], []
        for w in words:
            if cur and not self.fits(" ".join(cur + [w])):
                greedy.append(cur); cur = [w]
            else:
                cur.append(w)
        greedy.append(cur)
        n = len(greedy)
        if n == 1:
            return [" ".join(greedy[0])]
        total = sum(nchars(w) for w in words)
        out, cur, acc, k = [], [], 0, 1
        for idx, w in enumerate(words):
            cur.append(w); acc += nchars(w)
            left = len(words) - idx - 1
            if k < n and acc >= total * k / n and left >= n - k:
                out.append(cur); cur = []; k += 1
        out.append(cur)
        if all(self.fits(" ".join(p)) for p in out if p):
            return [" ".join(p) for p in out if p]
        return [" ".join(p) for p in greedy]

    def chunks(self, text):
        if self.fits(text):
            return [text]
        clauses, cur = [], []                         # , . ? ! 뒤에서 먼저 끊는다
        for w in text.split(" "):
            cur.append(w)
            if w[-1] in PUNCT:
                clauses.append(cur); cur = []
        if cur:
            clauses.append(cur)
        out, buf = [], []
        for cl in clauses:
            if buf and self.fits(" ".join(buf + cl)):
                buf += cl; continue
            if buf:
                out.append(" ".join(buf)); buf = []
            if self.fits(" ".join(cl)):
                buf = list(cl)
            else:
                parts = self._split_words(cl)
                out += parts[:-1]; buf = parts[-1].split(" ")
        if buf:
            out.append(" ".join(buf))
        return out

    def render(self, text):
        return overlay.render_lines(self.wrap(text), self.s, self.font_for(text), align=self.s.get("align", "center"))

    def place(self, img):
        x = (self.W - img.width) // 2
        y = self.H - int(round(self.H * self.s["bottom"])) - img.height
        return int(x), int(y)


def build_cards(c, subs, starts, durs, video_dur):
    """[{line, text, a0, a1, t0, t1}]: 카드 시간까지 계산."""
    cards = []
    for i, (ln, st, d) in enumerate(zip(c["lines"], starts, durs)):
        parts = subs.cards(ln["sub"])
        tot = sum(nchars(p) for p in parts) or 1
        acc = 0
        for p in parts:
            a0 = st + d * acc / tot
            acc += nchars(p)
            a1 = st + d * acc / tot
            cards.append({"line": i, "text": p, "a0": a0, "a1": a1})
    for j, cd in enumerate(cards):
        want = max(cd["a1"] + SUB_HOLD, cd["a0"] + READ_BASE + READ_PER_CHAR * nchars(cd["text"]))
        cap = video_dur
        if j + 1 < len(cards):
            cap = min(cap, cards[j + 1]["a0"] - SUB_GAP)
        cd["t0"], cd["t1"] = cd["a0"], max(cd["a0"], min(want, cap))
    return cards


def write_srt(cards, path):
    with open(path, "w", encoding="utf-8") as f:
        for j, cd in enumerate(cards, 1):
            f.write(f"{j}\n{srt_time(cd['t0'])} --> {srt_time(cd['t1'])}\n{chr(10).join(cd['lines'])}\n\n")


# ── 계획 ────────────────────────────────────────────────
def make_plan(c, estimate):
    if c["engine"] == "edge":
        print(EDGE_NOTICE, file=sys.stderr)
    W, H, fps, vdur, frames, has_audio = video_info(c)
    segs = c["segments"]
    short = {}
    if estimate:
        durs, wavs = [estimate_seconds(ln["text"], c["rate_pct"], c["voice"]) for ln in c["lines"]], None
    else:
        wavs, durs = [], []
        for i, ln in enumerate(c["lines"]):
            path, d, bad = tts_checked(c, i, ln["text"])
            wavs.append(path); durs.append(d)
            if bad:
                short[i] = bad
    starts = schedule(c["lines"], durs, segs, c["gap"])
    checks = check_lines(c["lines"], starts, durs, segs, vdur)
    for i, (d, est) in short.items():
        checks[i] = ("ERROR", checks[i][1] + [("ERROR", f"줄 {i}: TTS 가 두 번 다 잘림 ({d:.2f}s, 추정 {est:.2f}s 의 "
                                                      f"{d / est:.0%}) → 캐시 {os.path.basename(wavs[i])} 를 들어 보고, 문장을 "
                                                      f"나누거나 다시 plan 하세요 (짧으면 캐시를 지우고 다시 만듭니다).")])
    subs = Subs(c, W, H)
    ok_starts = [s if s is not None else 0.0 for s in starts]
    cards = build_cards(c, subs, ok_starts, durs, vdur)
    for cd in cards:
        cd["lines"] = subs.wrap(cd["text"])
        if len(cd["lines"]) > subs.max_lines or ("\n" in cd["text"] and len(cd["lines"]) > len(cd["text"].split("\n"))):
            i = cd["line"]
            st0, ms = checks[i]
            checks[i] = (st0 if st0 != "OK" else "WARN", ms + [("WARN", f"줄 {i}: 자막 카드가 {len(cd['lines'])}줄로 감싸짐 "
                                                                   f"(손 줄바꿈 {len(cd['text'].split(chr(10)))}줄, 최대 {subs.max_lines}줄) "
                                                                   f"→ 손 줄바꿈을 더 짧게 하거나 \\n\\n 으로 카드를 나누세요.")])
    return {"W": W, "H": H, "fps": fps, "dur": vdur, "frames": frames, "has_audio": has_audio, "durs": durs,
            "wavs": wavs, "starts": starts, "checks": checks, "cards": cards, "subs": subs, "estimate": estimate}


def print_plan(c, p):
    segs = c["segments"]
    lang, f = voice_lang(c["voice"]), 1 + c["rate_pct"] / 100
    src = {"ko": f"추정 (공백 뺀 글자 ÷ {CPS_BASE}×{f:g} 자/초)", "en": f"추정 (낱말 ÷ {WPS_BASE}×{f:g} 낱말/초)",
           "ja": f"추정 (부호 뺀 글자 ÷ {jps_of(c['voice'])}×{f:g} 자/초)"}[lang] if p["estimate"] else "TTS 실측"
    unit = "낱말" if lang == "en" else "글자"
    print(f"[나레이션] {os.path.basename(c['video'])}  {p['W']}x{p['H']}@{p['fps']:g}  길이 {p['dur']:.3f}s "
          f"({p['frames']} 프레임)  {c['engine']} {c['voice']} {c['rate']}  · 음성 길이: {src}")
    print(f"{'#':>2} {'기준점':<11} {'시작–끝':>15} {'음성':>6} {'자막 끝':>7} {'카드':>4} {unit:>4} "
          f"{'장면 구간':>15}  상태  문장")
    for i, ln in enumerate(c["lines"]):
        st, d = p["starts"][i], p["durs"][i]
        status, _ = p["checks"][i]
        mine = [cd for cd in p["cards"] if cd["line"] == i]
        sub_end = max(cd["t1"] for cd in mine) if mine and st is not None else None
        scene = "-"
        if "seg" in ln and segs and 0 <= int(ln["seg"]) < len(segs):
            sg = segs[int(ln["seg"])]
            scene = f"{sg['out_start']:6.2f}–{sg['out_end']:6.2f}"
        elif "scene" in ln and find_scene(segs, ln["scene"]):
            scene = "{:6.2f}–{:6.2f}".format(*find_scene(segs, ln["scene"]))
        span = f"{fmt_t(st)}–{fmt_t(None if st is None else st + d)}"
        txt = ln["text"] if len(ln["text"]) <= 28 else ln["text"][:27] + "…"
        print(f"{i:>2} {anchor_label(ln):<11} {span:>15} {d:5.2f}s {fmt_t(sub_end):>7} {len(mine):>4} "
              f"{count_units(ln['text'], c['voice']):>4} {scene:>15}  {status:<5} {txt}")
    msgs = [m for _, ms in p["checks"] for m in ms]
    n_err, n_warn = (sum(lvl == k for lvl, _ in msgs) for k in ("ERROR", "WARN"))
    for lvl, m in msgs:
        print(f"  {'오류' if lvl == 'ERROR' else '경고'}: {m}")
    print(f"자막 카드 {len(p['cards'])}장 (카드당 최대 {p['subs'].max_lines}줄)")
    for j, cd in enumerate(p["cards"]):
        print(f"  카드 {j:>2} (줄 {cd['line']}) {cd['t0']:6.2f}–{cd['t1']:6.2f}  {' / '.join(cd['lines'])}")
    print(f"결과: 오류 {n_err} · 경고 {n_warn}" + ("" if msgs else " (문제 없음)"))
    return n_err


def cmd_plan(a):
    c = load_config(a.config)
    p = make_plan(c, a.estimate)
    sys.exit(1 if print_plan(c, p) else 0)


# ── 오디오 ──────────────────────────────────────────────
def build_narration(p, path):
    n = int(round(p["frames"] / p["fps"] * SR))
    buf = array.array("h", bytes(2 * n))
    for st, wav in zip(p["starts"], p["wavs"]):
        a = read_wav(wav)
        o = int(round(st * SR))
        for k in range(min(len(a), n - o)):
            v = buf[o + k] + a[k]
            buf[o + k] = 32767 if v > 32767 else (-32768 if v < -32768 else v)
    write_wav(path, buf)
    return n


def mix_graph(c, p, nar_idx, bgm_idx, dur):
    """[mix] 를 만드는 필터 (loudnorm 앞까지)."""
    if bgm_idx is None:
        return f"[{nar_idx}:a]aformat=sample_rates={SR}:channel_layouts=mono[mix]", "mono"
    b = c["bgm"] or BGM_DEFAULT
    st = float(b.get("start") or 0)
    fo = max(0.0, dur - BGM_FADE_OUT)
    fmt = f"aformat=sample_rates={SR}:sample_fmts=fltp:channel_layouts=stereo"
    g = [f"[{nar_idx}:a]{fmt},asplit=2[nar][sc]",
         f"[{bgm_idx}:a]atrim=start={st:.3f},asetpts=PTS-STARTPTS,{fmt},apad,atrim=end={dur:.6f},"
         f"volume={float(b.get('gain_db', -18)):g}dB[bg]",
         f"[bg][sc]sidechaincompress={DUCK}[duck]",
         f"[duck]afade=t=in:st=0:d={BGM_FADE_IN},afade=t=out:st={fo:.3f}:d={BGM_FADE_OUT}[bgf]",
         "[nar][bgf]amix=inputs=2:normalize=0:duration=first[mix]"]
    return ";".join(g), "stereo"


def last_json(text):
    m = re.findall(r"\{[^{}]*\}", text, re.S)
    if not m:
        sys.exit("loudnorm 측정값을 읽지 못했습니다:\n" + text[-2000:])
    return json.loads(m[-1])


def mix_audio(c, p, nar_wav, out_wav):
    """2단계 loudnorm. 반환: (bgm 출처 설명, pass2 측정 json)."""
    dur = p["frames"] / p["fps"]
    inputs = ["-i", nar_wav]
    bgm_idx, desc = None, "없음"
    b = c["bgm"]
    if b and b.get("file"):
        inputs += ["-i", b["file"]]; bgm_idx = 1; desc = f"{os.path.basename(b['file'])} ({b['gain_db']:g} dB, 덕킹)"
    elif p["has_audio"]:
        inputs += ["-i", c["video"]]; bgm_idx = 1
        gdb = (b or BGM_DEFAULT)["gain_db"]
        desc = f"입력 영상의 기존 오디오 ({gdb:g} dB, 덕킹)"
        if c["bgm"] is None:
            c["bgm"] = dict(BGM_DEFAULT)
    pre, layout = mix_graph(c, p, 0, bgm_idx, dur)
    ln = f"loudnorm=I={LOUD['I']}:TP={LOUD['TP']}:LRA={LOUD['LRA']}"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *inputs, "-filter_complex",
                        f"{pre};[mix]{ln}:print_format=json[o]", "-map", "[o]", "-f", "null", "-"],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("오디오 측정 실패:\n" + r.stderr[-3000:])
    m = last_json(r.stderr)
    ln2 = (f"{ln}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
           f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    fc = (f"{pre};[mix]{ln2},aresample={SR},aformat=sample_fmts=s16:channel_layouts={layout},"
          f"apad,atrim=end_sample={int(round(dur * SR))}[o]")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-n", *inputs, "-filter_complex", fc, "-map", "[o]",
                        "-c:a", "pcm_s16le", out_wav], capture_output=True, text=True)
    if r.returncode:
        sys.exit("오디오 믹스 실패:\n" + r.stderr[-3000:])
    return desc, last_json(r.stderr)


# ── 렌더 ────────────────────────────────────────────────
def cmd_render(a):
    c = load_config(a.config)
    p = make_plan(c, estimate=False)
    if print_plan(c, p):
        sys.exit("오류가 있어 렌더하지 않습니다. 위 '오류' 안내대로 고친 뒤 plan 으로 다시 확인하세요.")
    os.makedirs(c["out_dir"], exist_ok=True)
    stem = os.path.splitext(os.path.basename(c["video"]))[0]
    out = overlay.versioned(os.path.join(c["out_dir"], f"{stem}_nar.mp4"))
    while any(os.path.exists(os.path.splitext(out)[0] + e) for e in (".mp4", ".srt", ".wav")):   # 셋 다 비어 있는 번호
        v = int(re.search(r"_v(\d+)\.mp4$", out).group(1)) + 1
        out = re.sub(r"_v\d+\.mp4$", f"_v{v}.mp4", out)
    srt, wav_out = os.path.splitext(out)[0] + ".srt", os.path.splitext(out)[0] + ".wav"

    with tempfile.TemporaryDirectory(prefix="narrate_") as tmp:
        nar = os.path.join(tmp, "narration.wav")
        build_narration(p, nar)
        desc, m2 = mix_audio(c, p, nar, wav_out)
        print(f"오디오: 나레이션 {len(p['wavs'])}줄 + bgm {desc} → loudnorm {m2.get('normalization_type')} "
              f"(출력 {m2.get('output_i')} LUFS, TP {m2.get('output_tp')} dBTP)")

        if c["subtitles"] != "none":
            write_srt(p["cards"], srt)
        enc_a = ["-c:a", "aac", "-b:a", AAC_BITRATE, "-ar", str(SR)]
        if c["subtitles"] == "burn":
            items, inputs, dur = [], ["-i", c["video"]], p["dur"]
            for j, cd in enumerate(p["cards"]):
                img = p["subs"].render(cd["text"])
                png = os.path.join(tmp, f"sub_{j:03d}.png")
                img.save(png)
                x, y = p["subs"].place(img)
                items.append({"png": png, "x": x, "y": y, "t0": cd["t0"], "t1": cd["t1"], "fade": 0})
                inputs += ["-loop", "1", "-framerate", f"{p['fps']:g}", "-t", f"{min(dur, cd['t1'] + 0.5):.3f}",
                           "-i", png]
            inputs += ["-i", wav_out]
            fc = overlay.build_compose(items, p["fps"])
            cmd = ["ffmpeg", "-v", "error", "-n", *inputs, "-filter_complex", fc, "-map", "[out]",
                   "-map", f"{1 + len(items)}:a", *enc_a, "-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
                   "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                   "-movflags", "+faststart", out]
        else:
            cmd = ["ffmpeg", "-v", "error", "-n", "-i", c["video"], "-i", wav_out, "-map", "0:v:0", "-map", "1:a",
                   "-c:v", "copy", *enc_a, "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)

    print("출력:")
    print(f"  영상  {out}")
    if c["subtitles"] != "none":
        print(f"  자막  {srt}")
    print(f"  음성  {wav_out}")
    print(f"확인: $SE/check.sh {out} --audio yes --expect-frames {p['frames']}")


def main():
    ap = argparse.ArgumentParser(description="TTS 나레이션 + 일반 자막 입히기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("voices", help="한국어·Multilingual 음성 목록")
    q = sub.add_parser("plan", help="타이밍 표 (오류 있으면 종료 코드 1)")
    q.add_argument("config"); q.add_argument("--estimate", action="store_true", help="TTS 없이 글자 수로 추정")
    q = sub.add_parser("render", help="음성·자막을 입힌 영상 만들기")
    q.add_argument("config")
    a = ap.parse_args()
    {"voices": cmd_voices, "plan": cmd_plan, "render": cmd_render}[a.cmd](a)


if __name__ == "__main__":
    main()
