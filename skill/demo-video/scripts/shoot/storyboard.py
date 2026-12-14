#!/usr/bin/env python3
"""스토리보드 콘택트 시트(PNG)와 장면 표(Markdown)를 만든다. 녹화 전 검토용.

사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
  uv run --no-project --with pillow python3 $SH/storyboard.py storyboard.json [--out storyboard] [--cols 3] [--title "제목"]

storyboard.json (이미지 경로는 이 파일 위치 기준):
  [ {"id": "S1", "title": "요청 입력", "image": "shots/S1_input.png",
     "action": "입력창 클릭 → '지난주 견적 승인율 알려줘' 타이핑 → 보내기", "duration_s": 6,
     "note": "브라우저 바 포함 / 기다림 ×20"}, … ]
  또는 {"title": "…", "scenes": [ … ]}

출력: <out>_v1.png, <out>_v1.md (기본 out = json 옆 storyboard). 이미 있으면 _v2, _v3 … (덮어쓰지 않음).
  --out 끝에 _vN 이 붙어 있어도 떼고 다음 빈 번호를 쓴다.
- 시트 폭 1920px. 칸마다: 장면 스틸(16:9 칸에 맞춤) + "S1 · 제목 · ~6s" + 동작(줄바꿈) + 메모(회색).
- 한글 폰트: ~/Library/Fonts, /Library/Fonts 의 Pretendard → 없으면 Apple SD Gothic Neo.
"""
import argparse
import json
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

# ── 설정값 ──────────────────────────────────────────────
SHEET_W = 1920
MARGIN = 40
GUTTER = 28
HEADER_H = 92
TILE_ASPECT = 16 / 9
CAPTION_SIZE = 24
BODY_SIZE = 19
NOTE_SIZE = 17
LINE_GAP = 1.38
MAX_ACTION_LINES = 4
MAX_NOTE_LINES = 2
BG = (250, 250, 250)
CARD = (255, 255, 255)
BORDER = (226, 226, 230)
TEXT = (24, 24, 27)
SUB = (113, 113, 122)
PLACEHOLDER = (236, 236, 240)


# ── 순수 함수 ───────────────────────────────────────────
def fit_rect(iw, ih, bw, bh):
    """이미지를 상자 안에 비율 유지로 맞춘 (x, y, w, h), 정수."""
    s = min(bw / iw, bh / ih)
    w, h = int(round(iw * s)), int(round(ih * s))
    return (bw - w) // 2, (bh - h) // 2, w, h


def fmt_dur(d):
    if d is None or d == "":
        return ""
    d = float(d)
    return f"~{int(d)}s" if d.is_integer() else f"~{d:g}s"


def wrap(text, font, max_w):
    lines = []
    for para in str(text or "").split("\n"):
        cur = ""
        for word in para.split(" "):
            cand = (cur + " " + word) if cur else word
            if font.getlength(cand) <= max_w:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:
                if cur and font.getlength(cur + ch) > max_w:
                    lines.append(cur); cur = ch
                else:
                    cur += ch
        if cur or not lines:
            lines.append(cur)
    return [ln for ln in lines]


def clip_lines(lines, n, font, max_w):
    if len(lines) <= n:
        return lines
    out = lines[:n]
    last = out[-1]
    while last and font.getlength(last + "…") > max_w:
        last = last[:-1]
    out[-1] = last + "…"
    return out


def next_version(base):
    base = re.sub(r"_v\d+$", "", base)
    v = 1
    while os.path.exists(f"{base}_v{v}.png") or os.path.exists(f"{base}_v{v}.md"):
        v += 1
    return f"{base}_v{v}"


def md_cell(s):
    return str(s or "").replace("|", "\\|").replace("\n", "<br>")


# ── 폰트 ────────────────────────────────────────────────
def font(weight, size):
    for d in (os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"):
        p = os.path.join(d, f"Pretendard-{weight}.ttf")
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    sd = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
    if os.path.exists(sd):
        return ImageFont.truetype(sd, size, index={"Regular": 0, "Medium": 2, "SemiBold": 4, "Bold": 6}.get(weight, 0))
    return ImageFont.load_default()


# ── 렌더 ────────────────────────────────────────────────
def load_scenes(path):
    d = json.load(open(path, encoding="utf-8"))
    title = None
    if isinstance(d, dict):
        title, d = d.get("title"), d["scenes"]
    base = os.path.dirname(os.path.abspath(path))
    for i, s in enumerate(d, 1):
        s.setdefault("id", f"S{i}")
        img = s.get("image")
        s["_img"] = (img if os.path.isabs(img) else os.path.join(base, img)) if img else None
    return title, d


def render_sheet(scenes, title, cols, out_png):
    f_cap, f_body, f_note = font("SemiBold", CAPTION_SIZE), font("Regular", BODY_SIZE), font("Regular", NOTE_SIZE)
    f_head, f_sub = font("Bold", 34), font("Regular", 20)
    tile_w = (SHEET_W - MARGIN * 2 - GUTTER * (cols - 1)) // cols
    img_h = int(round(tile_w / TILE_ASPECT))
    pad = 16
    text_w = tile_w - pad * 2
    lh = lambda f: int(round(f.size * LINE_GAP))
    # 칸마다 텍스트 줄 미리 계산 → 행 높이 = 그 행에서 가장 긴 칸
    blocks = []
    for s in scenes:
        act = clip_lines(wrap(s.get("action", ""), f_body, text_w), MAX_ACTION_LINES, f_body, text_w)
        note = clip_lines(wrap(s.get("note", ""), f_note, text_w), MAX_NOTE_LINES, f_note, text_w) if s.get("note") else []
        th = pad + lh(f_cap) + 6 + len(act) * lh(f_body) + (6 + len(note) * lh(f_note) if note else 0) + pad
        blocks.append((act, note, th))
    rows = [blocks[i:i + cols] for i in range(0, len(blocks), cols)]
    row_h = [img_h + max(b[2] for b in r) for r in rows]
    H = HEADER_H + MARGIN + sum(row_h) + GUTTER * (len(rows) - 1) + MARGIN
    sheet = Image.new("RGB", (SHEET_W, H), BG)
    d = ImageDraw.Draw(sheet)
    total = sum(float(s.get("duration_s") or 0) for s in scenes)
    d.text((MARGIN, 30), title or "스토리보드", font=f_head, fill=TEXT)
    d.text((SHEET_W - MARGIN, 42), f"{len(scenes)}장면 · 예상 {fmt_dur(total)}", font=f_sub, fill=SUB, anchor="ra")
    y = HEADER_H + MARGIN
    k = 0
    for r, rh in zip(rows, row_h):
        for c, (act, note, _) in enumerate(r):
            s = scenes[k]; k += 1
            x = MARGIN + c * (tile_w + GUTTER)
            d.rounded_rectangle([x, y, x + tile_w, y + rh], radius=12, fill=CARD, outline=BORDER)
            # 스틸
            box = Image.new("RGB", (tile_w - 2, img_h - 1), PLACEHOLDER)
            if s["_img"] and os.path.exists(s["_img"]):
                im = Image.open(s["_img"]).convert("RGB")
                fx, fy, fw, fh = fit_rect(im.width, im.height, box.width, box.height)
                box.paste(im.resize((fw, fh), Image.LANCZOS), (fx, fy))
            else:
                ImageDraw.Draw(box).text((box.width // 2, box.height // 2), "이미지 없음", font=f_body, fill=SUB,
                                         anchor="mm")
            mask = Image.new("L", box.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, box.width, box.height + 14], radius=11, fill=255)
            sheet.paste(box, (x + 1, y + 1), mask)
            d.line([x, y + img_h, x + tile_w, y + img_h], fill=BORDER)
            # 캡션
            ty = y + img_h + pad
            cap = " · ".join(p for p in (s["id"], s.get("title", ""), fmt_dur(s.get("duration_s"))) if p)
            cap = clip_lines([cap], 1, f_cap, text_w)[0] if f_cap.getlength(cap) > text_w else cap
            d.text((x + pad, ty), cap, font=f_cap, fill=TEXT)
            ty += lh(f_cap) + 6
            for ln in act:
                d.text((x + pad, ty), ln, font=f_body, fill=TEXT); ty += lh(f_body)
            if note:
                ty += 6
                for ln in note:
                    d.text((x + pad, ty), ln, font=f_note, fill=SUB); ty += lh(f_note)
        y += rh + GUTTER
    sheet.save(out_png)
    return sheet.size


def write_md(scenes, title, out_md, out_png):
    md_dir = os.path.dirname(os.path.abspath(out_md))
    total = sum(float(s.get("duration_s") or 0) for s in scenes)
    L = [f"# {title or '스토리보드'}", "", f"{len(scenes)}장면 · 예상 {fmt_dur(total)} · 시트: "
         f"[{os.path.basename(out_png)}]({os.path.basename(out_png)})", "",
         "| # | 장면 | 화면 | 동작 | 예상 길이 | 메모 |", "|---|---|---|---|---|---|"]
    for s in scenes:
        img = ""
        if s["_img"]:
            rel = os.path.relpath(s["_img"], md_dir)
            if rel.startswith(os.path.join("..", "..", "..")):   # 너무 멀면 절대 경로가 읽기 쉽다
                rel = os.path.abspath(s["_img"])
            img = f"![{s['id']}]({rel.replace(' ', '%20')})"
        L.append(f"| {md_cell(s['id'])} | {md_cell(s.get('title'))} | {img} | {md_cell(s.get('action'))} | "
                 f"{fmt_dur(s.get('duration_s'))} | {md_cell(s.get('note'))} |")
    open(out_md, "w", encoding="utf-8").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser(description="스토리보드 콘택트 시트 + 장면 표")
    ap.add_argument("json")
    ap.add_argument("--out", help="출력 이름 기준 (확장자 없이). 기본: json 옆 storyboard")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--title")
    a = ap.parse_args()
    title, scenes = load_scenes(a.json)
    if not scenes:
        sys.exit("장면이 없음")
    base = a.out or os.path.join(os.path.dirname(os.path.abspath(a.json)), "storyboard")
    base = os.path.splitext(base)[0] if base.endswith((".png", ".md")) else base
    os.makedirs(os.path.dirname(os.path.abspath(base)) or ".", exist_ok=True)
    stem = next_version(base)
    missing = [s["id"] for s in scenes if s["_img"] and not os.path.exists(s["_img"])]
    size = render_sheet(scenes, a.title or title, max(1, min(a.cols, len(scenes))), stem + ".png")
    write_md(scenes, a.title or title, stem + ".md", stem + ".png")
    print(f"시트 {size[0]}x{size[1]} → {stem}.png")
    print(f"표 → {stem}.md")
    if missing:
        print(f"경고: 이미지 없음 {missing}", file=sys.stderr)


if __name__ == "__main__":
    main()
