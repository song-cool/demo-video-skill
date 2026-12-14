#!/usr/bin/env python3
"""검토 문서(HTML 한 장)를 한 양식으로 만든다: 스토리보드 · 구간표 · 질문 검토 · 나레이션 원고.

사용 (SK=~/.claude/skills/demo-video):
  uv run --no-project --with pillow python3 $SK/scripts/review_html.py spec.json [--out 경로] [--video 경로]
  # 예시 spec: $SK/templates/review/sample_*.json, 키 설명: $SK/templates/review/README.md

출력: <out>_v1.html, 이미 있으면 _v2, _v3 … (덮어쓰지 않음). out 기본값 = spec 옆 spec 이름.
  --out 끝에 _vN 이나 .html 이 붙어 있어도 떼고 다음 빈 번호를 쓴다.
- 이미지는 줄인 JPEG data URI 로 넣어 파일 하나로 열린다 (메일·메신저로 보내도 된다).
- 화면: :root 색 토큰 + 다크 모드, 위에 붙는 머리말(요약 한 줄), 장면 카드(왼쪽 그림·오른쪽 글, 860px 아래는 한 줄),
  그림을 누르면 크게, 나레이션 상자(EN + 흐린 KO), 빨간 메모, 알약 태그, 결정 표, 끝에 "제품 이상한 점".
- 글자에는 **굵게**, `코드` 만 쓸 수 있다 (나머지 HTML 은 그대로 글자로 나옴).

spec 공통 키 (모든 kind):
  kind       "storyboard" | "cuts" | "questions" | "narration"
  title      머리말 제목
  summary    머리말 요약 (문자열 또는 문장 목록). 자동 집계(장면 수 등)가 뒤에 붙는다
  out        출력 경로 (spec 위치 기준, 확장자·_vN 없이)
  decisions  [{id, what, status, options, done}]   options 는 문자열 또는 목록, done 이면 ✓
  tables     [{title, columns: [...], rows: [[...], ...], note}]   (선택) 그 밖의 표
  found      ["제품 이상한 점", ...]   맨 끝 목록

kind 별 키
  storyboard  blocks: [{title, scenes: [{id, title, image | card, boxes, tags, action, duration,
                                        narration: {en, ko, speech_sec} 또는 그 목록, note}]}]
              image 는 spec 위치 기준 경로, card 는 제목 카드 글자(이미지 대신), boxes 는 이미지 픽셀 [x0, y0, x1, y1] 점선 상자
              tags: ["읽기만", {"text": "데이터 변경", "tone": "warn"}]  tone = info | ok | warn | bad
              crop_top (선택, 공통 또는 장면): 이미지 위에서 잘라낼 픽셀 (브라우저 주소 줄 등)
  cuts        video: 편집된 영상, timeline: edit_clips.py 가 옆에 남긴 <이름>_vN.json
              sources (선택): 원본 이름 목록 (timeline 의 src 번호 → 이름), 없으면 config(edit_clips 설정 파일)의 sources
              extra (선택): {"<구간 번호 또는 label 또는 id>": {desc, narration, mask}}
              구간마다 시작·가운데·끝 프레임 3장, 출력 시각 in → out, 길이, 배속(배지 켜진 구간은 알약), 원본 a–b, 설명, 나레이션, 가림 메모
              구간에 scene 키가 있으면 장면별로 묶는다. 모르는 키는 무시한다
  questions   rows: [{id, question, ko, target, opinion, verdict,
                      runs: [{n, path, secs, lang, numbers, verdict}]}]
              verdict: pass·통과 / fail·실패 / 그 밖은 보류. 회차 numbers 가 모두 같으면 "숫자 같음" 태그
  narration   rows: [{id, scene, out, en, ko, sec | est_sec, slot_sec}]  sec 이 없으면 단어 수로 추정 (wpm, rate)
              맞음? = 길이 <= slot_sec
"""
import argparse
import base64
import html
import io
import json
import os
import re
import subprocess
import sys

# ── 설정값 ──────────────────────────────────────────────
IMG_W = 1280                  # 스토리보드 그림 폭 (px)
FRAME_W = 560                 # 구간표 프레임 폭 (px)
JPEG_Q = 80
MASK_COLOR = (225, 50, 40)    # 점선 상자
MASK_DASH = (7, 14)           # 선 길이, 주기 (px, 원본 기준)
MASK_WIDTH = 3
FRAME_EDGE_S = 0.3            # 구간 시작·끝 프레임을 경계에서 이만큼 안쪽으로
BADGE_OVER = 5                # timeline 에 badge 값이 없을 때 이 배속 넘으면 배지
WPM = 150                     # 나레이션 길이 추정 (영어 단어/분, 배속 1.0)
EM_DASH = "\u2014"

CSS = """
:root{--bg:#f6f6f4;--fg:#1d1d1f;--mut:#6b6b70;--line:#e2e2de;--card:#fff;--n:#f1f4fb;--acc:#b4321f;
--ok:#1f7a4d;--okbg:#e6f4ec;--warn:#8a4b00;--warnbg:#fff1dc;--pt:#e8eefc;--ptfg:#2347a8;--bad:#b4321f;--badbg:#fde8e4;
--black:#1f1f1f;--blackfg:#fff;--blacksub:#62a4ff}
@media (prefers-color-scheme:dark){:root{--bg:#151516;--fg:#ececee;--mut:#9a9aa2;--line:#2c2c30;--card:#1e1e20;--n:#1d2330;
--acc:#ff7a5c;--ok:#7ad3a3;--okbg:#18301f;--warn:#ffc27a;--warnbg:#3a2a12;--pt:#1f2a44;--ptfg:#9db8ff;--bad:#ff8a73;--badbg:#3a1c17}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,"Apple SD Gothic Neo","Pretendard",sans-serif}
header{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);padding:14px 24px}
h1{margin:0;font-size:19px}header p{margin:4px 0 0;color:var(--mut);font-size:13px}
main{max-width:1500px;margin:0 auto;padding:0 24px 80px}h2{margin:30px 0 10px;font-size:17px}h2 small{color:var(--mut);font-weight:400}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);font-size:14px}
td,th{border-top:1px solid var(--line);padding:8px 10px;vertical-align:top;text-align:left}th{background:var(--n);font-weight:600}
tr.done td:first-child{color:var(--ok)}table.dec td:first-child{white-space:nowrap}table.dec td:nth-child(2){min-width:8em}
table.nar td:nth-child(2){min-width:9em}table.nar td:nth-child(4),table.nar td:nth-child(5){white-space:nowrap}td ul{margin:0;padding-left:18px}
.scene{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:18px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:10px 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0}
.pic img,.fr img{width:100%;display:block;border-radius:6px;border:1px solid var(--line);cursor:zoom-in}
.card{background:var(--black);color:var(--blackfg);border-radius:6px;display:flex;flex-direction:column;gap:6px;align-items:center;justify-content:center;aspect-ratio:16/9;font-size:22px;text-align:center;padding:12px}
.card small{color:var(--blacksub);font-size:13px}
.head{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}.sid{font-weight:700;font-size:17px}.ttl{font-weight:600}.dur{color:var(--mut);margin-left:auto}
.tc,.src,.mut{color:var(--mut)}.src{margin-left:auto;font-size:13px}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}.tag{font-size:12px;padding:2px 8px;border-radius:99px;white-space:nowrap}
.info{background:var(--pt);color:var(--ptfg)}.ok{background:var(--okbg);color:var(--ok)}.warn{background:var(--warnbg);color:var(--warn)}.bad{background:var(--badbg);color:var(--bad)}
.badge{background:var(--acc);color:#fff;border-radius:99px;padding:0 8px;font-weight:600}
.act{margin:8px 0 10px}.desc{margin:4px 0 8px}
.n{background:var(--n);border-radius:8px;padding:8px 12px;margin:6px 0}.n p{margin:2px 0 0}.n .ko{color:var(--mut)}.n b{margin-right:6px}
.n.none{background:transparent;border:1px dashed var(--line);color:var(--mut)}
.note{color:var(--acc);font-size:13px;margin:8px 0 0}.note p{margin:2px 0}
.fr{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.fr .card{grid-column:1/-1;aspect-ratio:32/9}
ul.found{margin:6px 0;padding-left:20px}code{font-size:13px}
.yes{color:var(--ok);font-weight:600}.no{color:var(--bad);font-weight:600}
#zoom{display:none;position:fixed;inset:0;background:rgba(0,0,0,.85);align-items:center;justify-content:center;cursor:zoom-out;z-index:9}
#zoom img{max-width:96vw;max-height:94vh}
@media (max-width:860px){.scene{grid-template-columns:1fr}.fr{grid-template-columns:1fr}main,header{padding-left:16px;padding-right:16px}
table{display:block;overflow-x:auto}}
"""
ZOOM_JS = ('<div id="zoom" onclick="this.style.display=\'none\'"><img alt=""></div>'
           '<script>function zoom(i){const z=document.getElementById("zoom");z.querySelector("img").src=i.src;z.style.display="flex"}</script>')


# ── 순수 함수 ───────────────────────────────────────────
def no_em_dash(s):
    """em dash 를 쉼표로 (양식 규칙)."""
    return re.sub("\\s*\u2014\\s*", ", ", s)


def md(s):
    """글자 → HTML. 이스케이프 뒤 **굵게**, `코드` 만 살린다."""
    t = html.escape(no_em_dash(str(s if s is not None else "")))
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t.replace("\n", "<br>")


def as_list(v):
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


def fmt_tc(t):
    """초 → m:ss.s"""
    t = max(0.0, float(t))
    return f"{int(t // 60)}:{t % 60:04.1f}"


def fmt_total(t):
    """초 → 'N분 M초' (1분 아래는 'M초')"""
    t = float(t)
    return f"{int(t // 60)}분 {t % 60:.0f}초" if t >= 60 else f"{t:.0f}초"


def fmt_speed(sp):
    sp = float(sp)
    return f"×{int(sp)}" if sp.is_integer() else f"×{sp:g}"


def next_version(base, ext=".html"):
    base = re.sub(r"(_v\d+)?(\.html)?$", "", base)
    v = 1
    while os.path.exists(f"{base}_v{v}{ext}"):
        v += 1
    return f"{base}_v{v}{ext}"


def verdict_tone(v):
    s = str(v or "").strip().lower()
    if s in ("pass", "ok", "통과", "yes", "사용", "추천"):
        return "ok"
    if s in ("fail", "no", "실패", "뺀다", "무효"):
        return "bad"
    return "warn"


def est_seconds(text, wpm=WPM, rate=1.0):
    """영어 단어 수로 읽는 시간 추정 (초). 한글만 있으면 글자 수 / 7."""
    words = len(re.findall(r"[A-Za-z0-9'’]+", text or ""))
    if words:
        return words / (wpm * rate) * 60
    return len(re.sub(r"\s", "", text or "")) / 7.0


def frame_times(a, b, edge=FRAME_EDGE_S):
    """구간 [a, b) 의 시작·가운데·끝 프레임 시각. 짧은 구간은 안쪽으로 줄인다."""
    e = min(edge, max(0.0, (b - a) / 4))
    return [a + e, (a + b) / 2, max(a, b - e - 1e-3)]


def seg_key_candidates(i, seg):
    return [str(i), str(seg.get("id", "")), str(seg.get("label", ""))]


def tag_html(t):
    if isinstance(t, dict):
        return f'<span class="tag {t.get("tone", "info")}">{md(t.get("text", ""))}</span>'
    return f'<span class="tag info">{md(t)}</span>'


def tags_html(tags):
    tags = as_list(tags)
    return f'<div class="tags">{"".join(tag_html(t) for t in tags)}</div>' if tags else ""


def narr_html(narr):
    items = as_list(narr)
    if not items:
        return '<div class="n none">나레이션 없음</div>'
    out = []
    for n in items:
        if isinstance(n, str):
            n = {"en": n}
        idb = f'<b>{md(n["id"])}</b>' if n.get("id") else ""
        ko = f'<p class="ko">{md(n["ko"])}</p>' if n.get("ko") else ""
        out.append(f'<div class="n">{idb}<p class="en">{md(n.get("en", ""))}</p>{ko}</div>')
    return "".join(out)


def note_html(note):
    items = as_list(note)
    return f'<div class="note">{"".join(f"<p>{md(x)}</p>" for x in items)}</div>' if items else ""


def card_html(card):
    if isinstance(card, dict):
        return f'<div class="card">{md(card.get("title", ""))}<small>{md(card.get("sub", ""))}</small></div>'
    lines = str(card).split("\n")
    sub = f"<small>{md(' '.join(lines[1:]))}</small>" if len(lines) > 1 else ""
    return f'<div class="card">{md(lines[0])}{sub}</div>'


def decisions_html(decs):
    if not decs:
        return ""
    rows = []
    for d in decs:
        opts = as_list(d.get("options"))
        o = md(opts[0]) if len(opts) == 1 else "<ul>" + "".join(f"<li>{md(x)}</li>" for x in opts) + "</ul>"
        mark = " ✓" if d.get("done") else ""
        rows.append(f'<tr class="{"done" if d.get("done") else ""}"><td><b>{md(d.get("id", ""))}{mark}</b></td>'
                    f'<td>{md(d.get("what", ""))}</td><td>{md(d.get("status", ""))}</td><td>{o}</td></tr>')
    return ('<h2>결정 사항</h2><table class="dec"><tr><th></th><th>무엇</th><th>지금 상태</th><th>선택지 · 결정</th></tr>'
            + "".join(rows) + "</table>")


def tables_html(tables):
    out = []
    for t in as_list(tables):
        head = "".join(f"<th>{md(c)}</th>" for c in t.get("columns", []))
        rows = "".join("<tr>" + "".join(f"<td>{md(c)}</td>" for c in r) + "</tr>" for r in t.get("rows", []))
        note = f'<p class="mut" style="font-size:13px">{md(t["note"])}</p>' if t.get("note") else ""
        out.append(f'<h2>{md(t.get("title", ""))}</h2><table><tr>{head}</tr>{rows}</table>{note}')
    return "".join(out)


def found_html(found):
    found = as_list(found)
    if not found:
        return ""
    return '<h2>제품 이상한 점</h2><ul class="found">' + "".join(f"<li>{md(f)}</li>" for f in found) + "</ul>"


def page(title, summary, body):
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{md(title)}</title>'
            f'<style>{CSS}</style></head><body><header><h1>{md(title)}</h1><p>{summary}</p></header>'
            f'<main>{body}</main>{ZOOM_JS}</body></html>')


def summary_line(spec, auto):
    parts = [md(x) for x in as_list(spec.get("summary"))] + [md(a) for a in auto if a]
    return " · ".join(parts) + (" · 그림을 누르면 크게 보인다" if spec.get("_has_img") else "")


# ── I/O: 이미지 ─────────────────────────────────────────
def img_uri(path, boxes=(), width=IMG_W, crop_top=0):
    from PIL import Image, ImageDraw
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    dash, period = MASK_DASH
    for x0, y0, x1, y1 in boxes or ():
        for i in range(int(x0), int(x1), period):          # 점선 상자 (원본 픽셀 기준)
            d.line([(i, y0), (min(i + dash, x1), y0)], fill=MASK_COLOR, width=MASK_WIDTH)
            d.line([(i, y1), (min(i + dash, x1), y1)], fill=MASK_COLOR, width=MASK_WIDTH)
        for j in range(int(y0), int(y1), period):
            d.line([(x0, j), (x0, min(j + dash, y1))], fill=MASK_COLOR, width=MASK_WIDTH)
            d.line([(x1, j), (x1, min(j + dash, y1))], fill=MASK_COLOR, width=MASK_WIDTH)
    if crop_top:
        im = im.crop((0, int(crop_top), im.width, im.height))
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=JPEG_Q)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def frame_uri(video, t, width=FRAME_W):
    """편집된 영상에서 t 초 프레임 한 장 (JPEG data URI). 비면 0.2초씩 앞당긴다."""
    while t >= 0:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
                            "-vf", f"scale={width}:-2,format=yuvj420p", "-f", "image2", "-c:v", "mjpeg", "-q:v", "5", "pipe:1"],
                           capture_output=True)
        if r.stdout:
            return "data:image/jpeg;base64," + base64.b64encode(r.stdout).decode()
        t -= 0.2
    raise RuntimeError(f"프레임을 못 뽑음: {video} {t:.2f}s")


# ── kind 별 본문 ────────────────────────────────────────
def build_storyboard(spec, rel):
    out, n_scene, speech, has_img = [], 0, 0.0, False
    top_crop = spec.get("crop_top", 0)
    for blk in spec.get("blocks", []):
        if blk.get("title"):
            out.append(f'<h2>{md(blk["title"])}</h2>')
        for s in blk.get("scenes", []):
            n_scene += 1
            if s.get("image"):
                has_img = True
                if not os.path.exists(rel(s["image"])):
                    sys.exit(f"이미지 없음 ({s.get('id', '')}): {rel(s['image'])} (spec 위치 기준 경로)")
                pic = (f'<img src="{img_uri(rel(s["image"]), s.get("boxes"), spec.get("img_w", IMG_W), s.get("crop_top", top_crop))}"'
                       f' alt="{md(s.get("id", ""))}" onclick="zoom(this)">')
            else:
                pic = card_html(s.get("card") or s.get("title", ""))
            narr = as_list(s.get("narration"))
            sec = sum(float(n.get("speech_sec") or 0) for n in narr if isinstance(n, dict))
            speech += sec
            dur = md(s.get("duration", "")) + (f" · 음성 {sec:.1f}초" if sec else "")
            act = f'<p class="act">{md(s["action"])}</p>' if s.get("action") else ""
            out.append(f'<section class="scene"><div class="pic">{pic}</div><div class="txt">'
                       f'<div class="head"><span class="sid">{md(s.get("id", ""))}</span><span class="ttl">{md(s.get("title", ""))}</span>'
                       f'<span class="dur">{dur}</span></div>{tags_html(s.get("tags"))}'
                       f'{act}'
                       f'{narr_html(narr)}{note_html(s.get("note"))}</div></section>')
    spec["_has_img"] = has_img
    auto = [f"장면 {n_scene}개"] + ([f"음성 합 {fmt_total(speech)}"] if speech else [])
    return "".join(out), auto


def build_cuts(spec, rel, video_override=None):
    tl = json.load(open(rel(spec["timeline"]), encoding="utf-8"))
    video = video_override or (rel(spec["video"]) if spec.get("video") else tl.get("out"))
    if not video or not os.path.exists(video):
        sys.exit(f"영상 없음: {video} (spec 의 video 또는 --video)")
    sources = spec.get("sources")
    if not sources and spec.get("config"):
        sources = json.load(open(rel(spec["config"]), encoding="utf-8")).get("sources")
    sources = [os.path.splitext(os.path.basename(s))[0] for s in (sources or [])]
    extra = spec.get("extra", {})
    thr = spec.get("badge_threshold", BADGE_OVER)
    segs = tl.get("segments", [])
    total = float(tl.get("duration") or (segs[-1]["out_end"] if segs else 0))
    out, cur, fast = [], object(), 0
    for i, s in enumerate(segs):
        a, b = float(s.get("out_start", 0)), float(s.get("out_end", 0))
        if s.get("scene") != cur:
            cur = s.get("scene")
            if cur is not None:
                n = sum(float(x["out_end"]) - float(x["out_start"]) for x in segs if x.get("scene") == cur)
                out.append(f'<h2>{md(cur)} <small>시작 {fmt_tc(a)} · 길이 {n:.1f}초</small></h2>')
        ex = next((extra[k] for k in seg_key_candidates(i, s) if k and k in extra), {})
        sp = float(s.get("speed", 1))
        on = s["badge"] if isinstance(s.get("badge"), bool) else sp > thr
        fast += on
        spd = f'<span class="badge">▶▶ {fmt_speed(sp)}</span>' if on else f'<span class="mut">{fmt_speed(sp)}</span>'
        src_i = s.get("src", 0)
        src_name = sources[src_i] if isinstance(src_i, int) and src_i < len(sources) else f"src #{src_i}"
        src = f'{md(src_name)} {float(s.get("a", 0)):g}–{float(s.get("b", 0)):g}초'
        frames = "".join(f'<img src="{frame_uri(video, t)}" alt="" onclick="zoom(this)">' for t in frame_times(a, b))
        sid = s.get("id") or f"#{i + 1}"
        desc = ex.get("desc") or s.get("label") or ""
        narr = narr_html(ex.get("narration")) if ex.get("narration") else ""
        mask = f'<div class="note">가림: {md(ex["mask"])}</div>' if ex.get("mask") else ""
        out.append(f'<section class="box"><div class="head"><b>{md(sid)}</b><span class="tc">{fmt_tc(a)} → {fmt_tc(b)}</span>'
                   f'<span>{b - a:.1f}초</span>{spd}<span class="src">{src}</span></div>'
                   f'<div class="desc">{md(desc)}</div><div class="fr">{frames}</div>{narr}{mask}</section>')
    spec["_has_img"] = bool(segs)
    auto = [f"전체 {fmt_tc(total)}", f"구간 {len(segs)}개", f"빨리 감기 {fast}개",
            "프레임은 구간의 시작·가운데·끝"]
    return "".join(out), auto


def build_questions(spec, rel):
    out, cnt = [], {"ok": 0, "bad": 0, "warn": 0}
    for q in spec.get("rows", []):
        tone = verdict_tone(q.get("verdict"))
        cnt[tone] += 1
        runs = as_list(q.get("runs"))
        nums = [json.dumps(r.get("numbers"), ensure_ascii=False, sort_keys=True) for r in runs if r.get("numbers") is not None]
        tags = [{"text": q.get("verdict") or "보류", "tone": tone}]
        if q.get("target"):
            tags.append({"text": q["target"], "tone": "info"})
        if len(nums) >= 2:
            tags.append({"text": f"{len(nums)}회 숫자 같음", "tone": "ok"} if len(set(nums)) == 1 else {"text": "숫자 다름", "tone": "bad"})
        rows = "".join(
            f'<tr><td>{md(r.get("n", k + 1))}</td><td>{md(r.get("path", ""))}</td><td>{md(r.get("secs", ""))}</td>'
            f'<td>{md(r.get("lang", ""))}</td><td>{md(", ".join(map(str, as_list(r.get("numbers")))))}</td>'
            f'<td><span class="tag {verdict_tone(r.get("verdict"))}">{md(r.get("verdict", ""))}</span></td></tr>'
            for k, r in enumerate(runs))
        table = ('<table><tr><th>회차</th><th>경로</th><th>응답 초</th><th>언어</th><th>숫자</th><th>판정</th></tr>'
                 f'{rows}</table>') if runs else '<p class="mut">아직 안 돌림</p>'
        op = f'<p class="act"><b>의견</b> {md(q["opinion"])}</p>' if q.get("opinion") else ""
        out.append(f'<section class="box"><div class="head"><span class="sid">{md(q.get("id", ""))}</span></div>{tags_html(tags)}'
                   f'{narr_html({"en": q.get("question", ""), "ko": q.get("ko", "")})}{op}{table}{note_html(q.get("note"))}</section>')
    auto = [f"질문 {sum(cnt.values())}개", f"통과 {cnt['ok']}", f"실패 {cnt['bad']}", f"보류 {cnt['warn']}"]
    return '<h2>질문</h2>' + "".join(out), auto


def build_narration(spec, rel):
    wpm, rate = spec.get("wpm", WPM), spec.get("rate", 1.0)
    rows, tot, bad = [], 0.0, 0
    for k, r in enumerate(spec.get("rows", []), 1):
        if r.get("sec") is not None:
            L, how = float(r["sec"]), "측정"
        elif r.get("est_sec") is not None:
            L, how = float(r["est_sec"]), "추정"
        else:
            L, how = est_seconds(r.get("en", ""), wpm, rate), "추정"
        tot += L
        slot = r.get("slot_sec")
        if slot is None:
            fit = '<span class="mut">-</span>'
        elif L <= float(slot):
            fit = f'<span class="yes">예</span> <span class="mut">({float(slot):g}초 칸)</span>'
        else:
            bad += 1
            fit = f'<span class="no">아니오</span> <span class="mut">({float(slot):g}초 칸, {L - float(slot):+.1f}초)</span>'
        at = r.get("out", "")
        at = fmt_tc(at) if isinstance(at, (int, float)) else md(at)
        rows.append(f'<tr><td><b>{md(r.get("id", k))}</b></td><td>{md(r.get("scene", ""))}<br><span class="mut">{at}</span></td>'
                    f'<td><div class="n" style="margin:0"><p class="en">{md(r.get("en", ""))}</p>'
                    f'<p class="ko">{md(r.get("ko", ""))}</p></div></td><td>{L:.1f}초 <span class="mut">{how}</span></td><td>{fit}</td></tr>')
    body = ('<h2>원고</h2><table class="nar"><tr><th>#</th><th>장면 (출력 시각)</th><th>문장 EN / KO</th><th>길이</th><th>맞음?</th></tr>'
            + "".join(rows) + "</table>")
    auto = [f"문장 {len(rows)}개", f"합 {fmt_total(tot)}", f"칸을 넘는 문장 {bad}개"]
    return body, auto


KINDS = {"storyboard": build_storyboard, "cuts": build_cuts, "questions": build_questions, "narration": build_narration}


def main():
    ap = argparse.ArgumentParser(description="검토 문서 HTML (storyboard · cuts · questions · narration)")
    ap.add_argument("spec")
    ap.add_argument("--out", help="출력 경로 (확장자·_vN 없이). spec 의 out 보다 우선")
    ap.add_argument("--video", help="cuts: 편집된 영상 경로 (spec 의 video 보다 우선)")
    a = ap.parse_args()
    spec = json.load(open(a.spec, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.spec))
    rel = lambda p: p if os.path.isabs(p) else os.path.join(base, os.path.expanduser(p))
    kind = spec.get("kind")
    if kind not in KINDS:
        sys.exit(f"kind 는 {' | '.join(KINDS)} 중 하나 (지금: {kind})")
    if kind == "cuts":
        body, auto = build_cuts(spec, rel, a.video)
    else:
        body, auto = KINDS[kind](spec, rel)
    head = decisions_html(spec.get("decisions"))
    doc = page(spec.get("title", kind), summary_line(spec, auto),
               head + tables_html(spec.get("tables")) + body + found_html(spec.get("found")))
    n_em = doc.count(EM_DASH)
    if n_em:   # 고정 문구에는 없다. 들어왔다면 위 처리에서 빠진 곳
        print(f"경고: em dash {n_em}개", file=sys.stderr)
    out = next_version(os.path.abspath(a.out) if a.out else rel(spec.get("out") or os.path.splitext(os.path.basename(a.spec))[0]))
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print("WROTE", out, f"{os.path.getsize(out) / 1024:.0f}KB", " · ".join(auto))


if __name__ == "__main__":
    main()
