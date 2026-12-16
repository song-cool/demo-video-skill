#!/usr/bin/env python3
"""build_release.py: 스킬 zip 과 설명서 HTML 을 dist/ 에 만든다 (표준 라이브러리만).

사용 (저장소 맨 위에서):  python3 tools/build_release.py
결과:
  dist/demo-video-skill_<판>.zip      사내 Notion 배포용 스킬 (맨 위 폴더 demo-video/, MANUAL.html · CHANNEL=notion 포함). 판 목록에 붙인다
  dist/DEMO_VIDEO_MANUAL_<판>.html     설명서만 (Notion 페이지에 붙인다)
- 판은 skill/demo-video/VERSION 에서 읽는다. 같은 판의 결과물이 이미 있으면 멈춘다 (덮어쓰지 않음, --force 로만).
- zip 은 파일 순서·시각을 고정해 같은 내용이면 같은 SHA-256 이 나온다.
- 사내 설치는 Notion 페이지의 '설치 순서'(docs/INSTALL_GUIDE.md 와 같은 글)를 Claude 가 읽고 한다.
- 공개 GitHub 경로는 이 도구가 필요 없다: 태그 vX.Y.Z 를 올리면 install.sh · update.sh 가 그 태그를 받는다.
- 사내 페이지 주소는 tools/notion_source.local (git 에 안 올림)에서 읽어 zip 의 NOTION_SOURCE 에만 넣는다.
"""
import argparse, hashlib, io, os, sys, zipfile

# ── 설정값 ──────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_DIR = os.path.join(ROOT, "skill", "demo-video")
MANUAL_SRC = os.path.join(ROOT, "docs", "MANUAL.html")
DIST = os.path.join(ROOT, "dist")
ZIP_TOP = "demo-video"
SKIP_NAMES = {".DS_Store", "__pycache__", "MANUAL.html"}   # MANUAL.html 은 docs/ 에서 판을 채워 넣는다
SKIP_EXT = {".pyc"}
FIXED_TIME = (2026, 1, 1, 0, 0, 0)
EXEC_EXT = {".sh", ".py"}


NOTION_SOURCE_FILE = os.path.join(ROOT, "tools", "notion_source.local")


def notion_source():
    """사내 Notion 페이지 주소와 판 목록(collection://…) 두 줄. git 에 올리지 않는 로컬 파일에서 읽는다."""
    if not os.path.exists(NOTION_SOURCE_FILE):
        sys.exit("tools/notion_source.local 없음: 첫 줄 Notion 페이지 주소, 둘째 줄 판 목록 collection://… 을 적는다 (git 에 안 올라감)")
    lines = [l.strip() for l in open(NOTION_SOURCE_FILE, encoding="utf-8") if l.strip()]
    if len(lines) < 2 or not lines[1].startswith("collection://"):
        sys.exit("tools/notion_source.local 형식: 1줄 페이지 주소, 2줄 collection://…")
    return ("\n".join(lines[:2]) + "\n").encode("utf-8")


def read_version():
    v = open(os.path.join(SKILL_DIR, "VERSION"), encoding="utf-8").read().strip()
    if not v or v.count(".") != 2:
        sys.exit(f"VERSION 형식이 X.Y.Z 가 아님: {v!r}")
    return v


def manual_html(version):
    return open(MANUAL_SRC, encoding="utf-8").read().replace("{{VERSION}}", version)


def build_zip(version):
    """고정된 순서·시각으로 zip 을 만들어 bytes 로 돌려준다."""
    files = []
    for d, dirs, names in os.walk(SKILL_DIR):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_NAMES)
        for n in sorted(names):
            if n in SKIP_NAMES or os.path.splitext(n)[1] in SKIP_EXT:
                continue
            full = os.path.join(d, n)
            files.append((os.path.relpath(full, SKILL_DIR), full))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def add(arc, data, exe=False):
            zi = zipfile.ZipInfo(f"{ZIP_TOP}/{arc}", FIXED_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = ((0o755 if exe else 0o644) | 0o100000) << 16
            z.writestr(zi, data)
        for arc, full in files:
            exe = os.path.splitext(full)[1] in EXEC_EXT or os.access(full, os.X_OK)
            add(arc, open(full, "rb").read(), exe)
        add("MANUAL.html", manual_html(version).encode("utf-8"))
        add("CHANNEL", b"notion\n")   # 사내 Notion 배포본 표시: 판 확인을 GitHub 이 아니라 Notion 페이지로 한다
        add("NOTION_SOURCE", notion_source())   # 사내 페이지 주소 · 판 목록. 공개 저장소에는 없다 (tools/notion_source.local)
    return buf.getvalue(), len(files) + 1


def main():
    ap = argparse.ArgumentParser(description="demo-video 스킬 zip · 설명서 만들기")
    ap.add_argument("--force", action="store_true", help="같은 판 결과물이 있어도 다시 만든다")
    a = ap.parse_args()
    version = read_version()
    os.makedirs(DIST, exist_ok=True)
    out_zip = os.path.join(DIST, f"demo-video-skill_{version}.zip")
    out_man = os.path.join(DIST, f"DEMO_VIDEO_MANUAL_{version}.html")
    if not a.force and any(os.path.exists(p) for p in (out_zip, out_man)):
        sys.exit(f"판 {version} 결과물이 이미 dist/ 에 있음. 판을 올리거나(skill/demo-video/VERSION) --force")
    data, nfiles = build_zip(version)
    open(out_zip, "wb").write(data)
    open(out_man, "w", encoding="utf-8").write(manual_html(version))
    print(f"판 {version}")
    print(f"  {os.path.relpath(out_zip, ROOT)}  ({round(len(data)/1024)} KB, {nfiles}개 파일)")
    print(f"  {os.path.relpath(out_man, ROOT)}")
    print(f"SHA-256 {hashlib.sha256(data).hexdigest()}  (참고용)")


if __name__ == "__main__":
    main()
