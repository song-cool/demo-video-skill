#!/usr/bin/env python3
"""build_installer.py: 스킬 zip · 설치 파일 HTML · 설명서 HTML 을 dist/ 에 만든다 (표준 라이브러리만).

사용 (저장소 맨 위에서):  python3 tools/build_installer.py
결과:
  dist/demo-video-skill_<판>.zip          스킬 (맨 위 폴더 demo-video/, MANUAL.html 포함)
  dist/DEMO_VIDEO_INSTALL_<판>.html        설치 파일: zip 을 품고 있고, 설치 문구 복사 버튼과 설명서가 들어 있다
  dist/DEMO_VIDEO_MANUAL_<판>.html         설명서만 (Notion 에 따로 붙일 때)
- 판은 skill/demo-video/VERSION 에서 읽는다. 같은 판의 결과물이 이미 있으면 멈춘다 (덮어쓰지 않음, --force 로만).
- zip 은 파일 순서·시각을 고정해 같은 내용이면 같은 SHA-256 이 나온다.
"""
import argparse, base64, datetime, hashlib, html, io, json, os, sys, zipfile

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
    return buf.getvalue(), len(files) + 1


def install_prompt(version, zip_name, sha):
    return f"""demo-video 스킬 {version} 을 설치해 줘.

1. 내려받기 폴더(~/Downloads)에서 {zip_name} 을 찾아 SHA-256 이 아래 값과 같은지 확인해. 같은 이름 뒤에 (1) 같은 번호가 붙은 파일이면 가장 최근 것을 봐. 값이 다르면 아무것도 하지 말고 알려 줘.
   {sha}
2. ~/.claude/skills/demo-video 가 이미 있으면 지우지 말고 휴지통으로 옮겨 줘.
3. zip 을 ~/.claude/skills/ 아래에 풀어 줘. zip 맨 위 폴더가 demo-video 야.
4. zsh ~/.claude/skills/demo-video/scripts/doctor.sh 를 돌려 결과를 보여 줘. 빠진 게 있으면 '고치는 법'을 알려 주고, brew 처럼 컴퓨터 전체에 까는 것은 내가 확인한 뒤에 해 줘.
5. 끝나면 Claude Code 를 다시 열고 /demo-video 로 부르면 된다고 알려 줘."""


INSTALL_TMPL = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>demo-video 설치 {version}</title>
<style>
:root{{--bg:#f6f6f4;--fg:#1d1d1f;--mut:#6b6b70;--line:#e2e2de;--card:#fff;--n:#f1f4fb;--acc:#b4321f;--ok:#1f7a4d;--code:#f0f0ec;--ptfg:#2347a8}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151516;--fg:#ececee;--mut:#9a9aa2;--line:#2c2c30;--card:#1e1e20;--n:#1d2330;--acc:#ff7a5c;--ok:#7ad3a3;--code:#26262a;--ptfg:#9db8ff}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15.5px/1.7 -apple-system,"Apple SD Gothic Neo","Pretendard",sans-serif;word-break:keep-all}}
main{{max-width:860px;margin:0 auto;padding:28px 24px 40px}}h1{{margin:0;font-size:24px}}.mut{{color:var(--mut)}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin:18px 0}}
.btns{{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0 6px}}
button{{font:600 15px/1 -apple-system,"Apple SD Gothic Neo",sans-serif;border-radius:9px;padding:12px 18px;cursor:pointer;border:1px solid var(--line);background:var(--card);color:var(--fg)}}
button.pri{{background:var(--acc);border-color:var(--acc);color:#fff}}
#msg{{min-height:1.5em;color:var(--ok);font-size:14px}}
ol{{padding-left:22px}}li{{margin:4px 0}}
code{{background:var(--code);border-radius:4px;padding:1px 5px;font:13.5px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-all}}
pre{{background:var(--code);border-radius:8px;padding:12px 14px;white-space:pre-wrap;font:13px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace}}
table{{border-collapse:collapse;font-size:14px}}td{{padding:3px 14px 3px 0;vertical-align:top}}td:first-child{{color:var(--mut);white-space:nowrap}}
iframe{{width:100%;height:80vh;border:1px solid var(--line);border-radius:12px;background:var(--card)}}
details summary{{cursor:pointer;color:var(--ptfg)}}
</style></head><body><main>
<h1>demo-video 설치</h1>
<p class="mut">웹 서비스 시연 영상을 Claude Code 가 찍고 편집하는 스킬 · 판 {version} · {date}</p>

<div class="card">
<div class="btns">
<button class="pri" id="dl">1. 설치 파일 받기</button>
<button id="cp">2. 설치 문구 복사</button>
</div>
<div id="msg"></div>
<ol>
<li><b>설치 파일 받기</b>를 누르면 <code>{zip_name}</code> 이 내려받기 폴더에 저장됩니다.</li>
<li><b>설치 문구 복사</b>를 누르고 Claude Code 에 붙여 넣습니다. Claude 가 파일 지문(SHA-256)을 확인하고, 이미 깔린 판은 휴지통으로 옮긴 뒤 풀고, 점검 도구를 돌려 빠진 것을 알려 줍니다. 명령마다 허락을 묻습니다.</li>
<li>끝나면 Claude Code 를 다시 열고 <code>/demo-video</code> 로 부릅니다.</li>
</ol>
<details><summary>복사되는 문구 보기</summary><pre id="prompt">{prompt_html}</pre></details>
<table style="margin-top:12px">
<tr><td>파일</td><td><code>{zip_name}</code> ({size_kb} KB, {nfiles}개 파일)</td></tr>
<tr><td>SHA-256</td><td><code>{sha}</code></td></tr>
<tr><td>필요한 것</td><td>macOS · Claude Code · Aside 브라우저와 CLI(촬영할 때) · python3 · uv · ffmpeg</td></tr>
</table>
<p class="mut" style="font-size:14px;margin-bottom:0">새 판도 같은 방법으로 덮어 깝니다. 앞 판은 휴지통에 남으니 필요하면 되살릴 수 있습니다.</p>
</div>

<h2 style="font-size:19px">사용 설명서</h2>
<iframe title="demo-video 사용 설명서" srcdoc="{manual_attr}"></iframe>
</main>
<script>
const ZIP_B64 = "{zip_b64}";
const ZIP_NAME = {zip_name_js};
const PROMPT = {prompt_js};
const msg = (t) => document.getElementById('msg').textContent = t;
document.getElementById('dl').onclick = () => {{
  const bin = atob(ZIP_B64), u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([u], {{type: 'application/zip'}}));
  a.download = ZIP_NAME; document.body.appendChild(a); a.click(); a.remove();
  msg('내려받기 폴더에 ' + ZIP_NAME + ' 을 저장했습니다. 이제 설치 문구를 복사하세요.');
}};
document.getElementById('cp').onclick = async () => {{
  try {{ await navigator.clipboard.writeText(PROMPT); msg('복사했습니다. Claude Code 에 붙여 넣으세요.'); }}
  catch (e) {{
    const r = document.createRange(); r.selectNodeContents(document.getElementById('prompt'));
    document.querySelector('details').open = true;
    const s = getSelection(); s.removeAllRanges(); s.addRange(r);
    msg('자동 복사가 막혀 문구를 선택해 두었습니다. Cmd+C 로 복사하세요.');
  }}
}};
</script>
</body></html>
"""


def main():
    ap = argparse.ArgumentParser(description="demo-video 설치 파일 만들기")
    ap.add_argument("--force", action="store_true", help="같은 판 결과물이 있어도 다시 만든다")
    a = ap.parse_args()
    version = read_version()
    os.makedirs(DIST, exist_ok=True)
    zip_name = f"demo-video-skill_{version}.zip"
    out_zip = os.path.join(DIST, zip_name)
    out_inst = os.path.join(DIST, f"DEMO_VIDEO_INSTALL_{version}.html")
    out_man = os.path.join(DIST, f"DEMO_VIDEO_MANUAL_{version}.html")
    if not a.force and any(os.path.exists(p) for p in (out_zip, out_inst, out_man)):
        sys.exit(f"판 {version} 결과물이 이미 dist/ 에 있음. 판을 올리거나(skill/demo-video/VERSION) --force")
    data, nfiles = build_zip(version)
    sha = hashlib.sha256(data).hexdigest()
    man = manual_html(version)
    prompt = install_prompt(version, zip_name, sha)
    page = INSTALL_TMPL.format(
        version=version, date=datetime.date.today().isoformat(), zip_name=zip_name,
        size_kb=round(len(data) / 1024), nfiles=nfiles, sha=sha,
        prompt_html=html.escape(prompt), prompt_js=json.dumps(prompt, ensure_ascii=False),
        zip_name_js=json.dumps(zip_name), zip_b64=base64.b64encode(data).decode("ascii"),
        manual_attr=html.escape(man, quote=True))
    open(out_zip, "wb").write(data)
    open(out_inst, "w", encoding="utf-8").write(page)
    open(out_man, "w", encoding="utf-8").write(man)
    print(f"판 {version}")
    print(f"  {os.path.relpath(out_zip, ROOT)}  ({round(len(data)/1024)} KB, {nfiles}개 파일)")
    print(f"  {os.path.relpath(out_inst, ROOT)}  ({round(os.path.getsize(out_inst)/1024)} KB)")
    print(f"  {os.path.relpath(out_man, ROOT)}")
    print(f"SHA-256 {sha}")


if __name__ == "__main__":
    main()
