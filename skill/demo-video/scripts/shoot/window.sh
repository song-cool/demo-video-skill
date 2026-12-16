#!/bin/zsh
# window.sh: Aside 창 위치·크기 조회/설정, 녹화 설정(shoot.config.json) 생성
#
# 사용 (SH=~/.claude/skills/demo-video/scripts/shoot):
#   $SH/window.sh get    [--account ID] [--tab TARGETID]
#   $SH/window.sh set W H [--x X --y Y] [--viewport] [--front] [--account ID] [--tab TARGETID] [--dry-run]
#   $SH/window.sh new    W H [--viewport] [--url URL] [--x X --y Y] [--account ID] [--dry-run]
#   $SH/window.sh config <out.json> [--account ID] [--tab TARGETID] [--force]
#   $SH/window.sh close  WINDOW_ID
#
# - new: 녹화 전용 Aside 창을 새로 만든다 (기본 촬영 방식). 사용자가 쓰는 창은 건드리지 않는다.
#        만드는 순간 Aside 가 잠깐 앞으로 오지만 바로 원래 앞에 있던 앱으로 돌려놓는다. 그 뒤로는 뒤에 깔려 있어도 된다.
#        --viewport: W H 를 페이지 보이는 영역 크기로 맞춘다 (한 번 재고 창 크기를 고친다).
#        창은 폭·높이 모두 한 화면 안에 들어가야 한다 (넘친 부분은 검게 찍히거나 영상이 어긋난다, 실측).
#        → 위치를 안 주면 창이 들어가는 화면을 고른다 (주 모니터 → 다른 실제 모니터 → vscreen.sh 가상 화면).
#          어디에도 안 들어가면 같은 비율로 줄이고, dry-run 이 vscreen.sh start 를 쓰라고 알려 준다.
#        결과의 asideWindowId·tab.targetId 를 run.sh 의 TAB 과 config 에 쓴다. 다른 계정(프로필) 창이면 경고한다.
# - close: new 로 만든 창을 닫는다 (촬영이 끝나고 사용자에게 물은 뒤).
# - 좌표는 모두 macOS 전역 "포인트", 왼쪽 위 원점 (screencapture -R 과 같은 좌표계). 보조 모니터는 음수일 수 있다.
# - 탭을 안 주면: 포커스된 창의 활성 탭 → 아무 활성 탭 → 첫 탭 순으로 고른다. --account 를 안 주면 aside 기본 계정.
# - 창 영역(region)은 페이지 안에서 잰 값(screenX/screenY/outerWidth/outerHeight)이 기준이다.
#   System Events 창 목록은 교차 확인용이다 (다른 Space·분리된 모니터의 창은 목록에 안 나올 수 있다).
# - set: 탭이 든 창을 System Events 에서 찾아 옮긴다. 못 찾으면 멈춘다 (--front 를 주면 Aside 맨 앞 창을 대상으로).
#        요청 크기가 창이 있는 화면(메뉴 막대·Dock 제외 영역)보다 크면 같은 비율로 들어가는 가장 큰 크기로 줄인다.
#        --viewport: W H 를 창 크기가 아니라 페이지 보이는 영역(innerWidth×innerHeight) 크기로 해석.
#        사용자의 작업 화면을 움직이는 일이다 → 먼저 --dry-run 으로 보여주고 동의를 받은 뒤 실행.
# - config: 이미 있는 파일은 덮어쓰지 않는다 (--force 로만).
#           창 번호(cgWindowId)와 mode: "window" 를 적는다 → record.sh 가 그 창만 녹화한다 (가려져도 됨).
# - 필요: aside, osascript, python3(표준 라이브러리만).

export DV_SHOOT_DIR=${0:A:h}
exec python3 - "$@" <<'PY'
import argparse, json, math, os, re, subprocess, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.environ.get("DV_SHOOT_DIR", "."))
import cgwin

# ── 설정값 ──────────────────────────────────────────────
PROC_MATCH = "Aside"      # System Events 프로세스 이름에 들어 있는 문자열
MATCH_TOL = 6             # 창 매칭 허용 오차 (포인트)
SETTLE_S = 0.8            # 크기 변경 후 다시 재기 전 대기
SENTINEL = "__JSON__"     # aside repl 출력에서 결과 줄 표시
VIDEO_MAX_PX = 4096       # screencapture 영상의 긴 변 최대값 (넘으면 같은 비율로 줄어든다, 실측)
NEW_X, NEW_Y = 40, 40     # new: 위치를 안 주면 기본 화면의 보이는 영역 왼쪽 위에서 이만큼 띄운다
NEW_URL = "about:blank"   # new: --url 을 안 주면 여는 주소
NEW_CHROME_H_EST = 90    # new: 주소창·북마크 바 높이 어림값 (pt, 실측 84)
NEW_CHROME_W_EST = 280   # new: 왼쪽 탭 사이드바 폭 어림값 (pt, 실측 265)
VSCREEN_NAME = "Demo Video Virtual"   # vscreen.sh 가 만드는 가상 화면 이름
VSCREEN_W, VSCREEN_H = 1600, 2100   # vscreen.sh 가상 화면 크기 (pt, 고정)
PAGE_MASK_MS = 2500      # config: 페이지 영역을 재려고 자홍색으로 덮는 시간 (repl 호출 + 스틸이 이 안에 끝나야 한다)


# ── 순수 함수 (좌표·크기 계산) ───────────────────────────
def to_top_left(frame, primary_h):
    """NSScreen 프레임(왼쪽 아래 원점) → 왼쪽 위 원점 [x, y, w, h]."""
    x, y, w, h = frame
    return [x, primary_h - (y + h), w, h]


def intersect_area(a, b):
    ax, ay, aw, ah = a; bx, by, bw, bh = b
    w = min(ax + aw, bx + bw) - max(ax, bx)
    h = min(ay + ah, by + bh) - max(ay, by)
    return max(0, w) * max(0, h)


def contains(outer, inner):
    ox, oy, ow, oh = outer; ix, iy, iw, ih = inner
    return ix >= ox and iy >= oy and ix + iw <= ox + ow and iy + ih <= oy + oh


def pick_screen(screens, rect):
    """rect 와 가장 많이 겹치는 화면. 하나도 안 겹치면 None."""
    best, area = None, 0
    for s in screens:
        a = intersect_area(s["frame"], rect)
        if a > area:
            best, area = s, a
    return best


def fit_same_ratio(w, h, max_w, max_h):
    """(w, h) 가 (max_w, max_h) 안에 들어가게 같은 비율로 줄인 정수 크기. 이미 들어가면 그대로."""
    if w <= max_w and h <= max_h:
        return int(w), int(h), 1.0
    s = min(max_w / w, max_h / h)
    return int(math.floor(w * s)), int(math.floor(h * s)), s


def clamp(v, lo, hi):
    return max(lo, min(hi, v)) if hi >= lo else lo


def match_window(windows, region):
    for w in windows:
        r = [w["x"], w["y"], w["w"], w["h"]]
        if all(abs(r[i] - region[i]) <= MATCH_TOL for i in range(4)):
            return w
    return None


# ── 외부 호출 ───────────────────────────────────────────
def run(cmd, timeout=150):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def jxa(src):
    code, out, err = run(["osascript", "-l", "JavaScript", "-e", src], timeout=30)
    if code != 0:
        raise RuntimeError(f"osascript 실패: {err.strip()}")
    return json.loads(out.strip() or "null")


def list_screens():
    src = r'''
ObjC.import('AppKit');
var s = $.NSScreen.screens, o = [];
for (var i = 0; i < s.count; i++) {
  var sc = s.objectAtIndex(i), f = sc.frame, v = sc.visibleFrame;
  o.push({index: i, frame: [f.origin.x, f.origin.y, f.size.width, f.size.height],
          visible: [v.origin.x, v.origin.y, v.size.width, v.size.height], scale: sc.backingScaleFactor,
          name: sc.localizedName ? ObjC.unwrap(sc.localizedName) : ''});
}
JSON.stringify(o);'''
    raw = jxa(src)
    if not raw:
        return []
    ph = raw[0]["frame"][3]   # 첫 화면 = 메뉴 막대가 있는 기본 화면 (전역 좌표 원점)
    for s in raw:
        s["frame"] = to_top_left(s["frame"], ph)
        s["visible"] = to_top_left(s["visible"], ph)
    return raw


def list_windows():
    src = r'''
var se = Application('System Events'), out = [];
var ps = se.processes.whose({name: {_contains: '%s'}})();
for (var k = 0; k < ps.length; k++) {
  var p = ps[k];
  try {
    if (p.backgroundOnly()) continue;
    var ws = p.windows();
    for (var i = 0; i < ws.length; i++) {
      var w = ws[i], pos = w.position(), sz = w.size();
      out.push({pid: p.unixId(), proc: p.name(), index: i + 1, title: w.name(),
                x: pos[0], y: pos[1], w: sz[0], h: sz[1], procFrontmost: p.frontmost()});
    }
  } catch (e) {}
}
JSON.stringify(out);''' % PROC_MATCH
    try:
        return jxa(src) or []
    except Exception as e:
        print(f"경고: System Events 창 목록을 못 읽음 ({e}). 손쉬운 사용 권한을 확인하세요.", file=sys.stderr)
        return []


def set_window(pid, index, x, y, w, h):
    src = r'''
var se = Application('System Events');
var p = se.processes.whose({unixId: %d})()[0];
var win = p.windows[%d];
win.position = [%d, %d];
win.size = [%d, %d];
JSON.stringify({ok: true});''' % (pid, index - 1, x, y, w, h)
    return jxa(src)


def probe_tab(account, tab, window=None):
    """tab(targetId) 또는 window(Aside 창 id, AppleScript 의 id)의 활성 탭을 잰다."""
    js = r'''
const tabs = await listBrowserTabs();
const want = %s, wantWin = %s;
const t = want ? tabs.find(x => x.targetId === want)
        : wantWin ? (tabs.find(x => String(x.windowId) === wantWin && x.active) || tabs.find(x => String(x.windowId) === wantWin))
               : (tabs.find(x => x.active && x.focusedWindow) || tabs.find(x => x.active) || tabs[0]);
if (!t) { console.log('%s' + JSON.stringify({error: 'tab not found', want, tabCount: tabs.length})); }
else {
  const p = await attachBrowserTab(t.targetId);
  const v = await p.evaluate(() => ({innerWidth, innerHeight, outerWidth, outerHeight,
    devicePixelRatio, screenX, screenY}));
  console.log('%s' + JSON.stringify({tab: {targetId: t.targetId, title: t.title, url: t.url, windowId: t.windowId,
    active: t.active, focusedWindow: t.focusedWindow}, viewport: v, tabCount: tabs.length}));
}''' % (json.dumps(tab or ""), json.dumps(str(window) if window else ""), SENTINEL, SENTINEL)
    cmd = ["aside", "repl"] + (["--account", account] if account else []) + [js]
    code, out, err = run(cmd)
    for ln in (out + "\n" + err).splitlines():
        ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
        i = ln.find(SENTINEL)
        if i >= 0:
            d = json.loads(ln[i + len(SENTINEL):])
            if "error" in d:
                raise SystemExit(f"탭을 찾지 못함: {d}")
            return d
    raise SystemExit(f"aside repl 결과를 읽지 못함 (exit {code}):\n{out}\n{err}")


# ── 상태 조립 ───────────────────────────────────────────
def gather(account, tab, window=None):
    pr = probe_tab(account, tab, window)
    v = pr["viewport"]
    region = [v["screenX"], v["screenY"], v["outerWidth"], v["outerHeight"]]
    screens = list_screens()
    windows = list_windows()
    scr = pick_screen(screens, region)
    win = match_window(windows, region)
    try:
        cg = cgwin.match_by_rect(cgwin.list_windows(), region)
    except Exception as e:
        cg = None
        print(f"경고: 창 번호 목록을 못 읽음 ({e})", file=sys.stderr)
    scale = scr["scale"] if scr else (screens[0]["scale"] if screens else v["devicePixelRatio"])
    zoom = round(v["devicePixelRatio"] / scale, 3) if scale else 1.0
    warn = []
    if scr is None:
        warn.append("창이 어느 화면과도 겹치지 않음 (분리된 모니터/화면 밖). 이 창은 녹화되지 않는다 → 창을 화면 안으로 옮기고 다시 재기")
    elif not contains(scr["frame"], region):
        warn.append("창 일부가 화면 밖에 있음 → 넘친 부분은 검게 찍히거나 영상이 어긋난다 (실측). 창을 화면 안으로 옮기거나 줄일 것")
    if cg is None:
        warn.append("이 탭의 창 번호(CGWindowID)를 찾지 못함 → 창 단위 녹화 불가, region 방식으로만 찍힌다 (화면 기록 권한·다른 Space 확인)")
    elif not cg["onscreen"]:
        warn.append("창이 최소화됐거나 다른 데스크톱(Space)에 있음 → 이 상태로 녹화하면 화면이 멈춘다. 지금 데스크톱으로 돌려놓을 것")
    if win is None and cg is None:
        warn.append("System Events 창 목록에서 이 탭의 창을 찾지 못함 (다른 Space 이거나 화면 밖일 수 있음)")
    if abs(zoom - 1.0) > 0.01:
        warn.append(f"페이지 확대/축소가 100%가 아님 (zoom≈{zoom}). CSS px 와 포인트가 다르다 → 녹화 전 100%로")
    return {
        "account": account, "tab": pr["tab"], "viewport": v,
        "region": region, "chromeTopPx": v["outerHeight"] - v["innerHeight"],
        "chromeSidePx": v["outerWidth"] - v["innerWidth"], "pageZoom": zoom,
        "screen": scr, "screens": screens, "matchedWindow": win, "asideWindows": windows, "warnings": warn,
    }


def cmd_get(a):
    st = gather(a.account, a.tab)
    print(json.dumps(st, ensure_ascii=False, indent=2))


def cmd_set(a):
    st = gather(a.account, a.tab)
    v = st["viewport"]
    win = st["matchedWindow"]
    if win is None:
        if not a.front:
            raise SystemExit("대상 탭의 창을 System Events 에서 찾지 못해 멈춤. Aside 맨 앞 창을 바꾸려면 --front")
        cands = [w for w in st["asideWindows"] if w["index"] == 1]
        cands.sort(key=lambda w: not w["procFrontmost"])
        if not cands:
            raise SystemExit("Aside 창이 없음")
        win = cands[0]
    cur = [win["x"], win["y"], win["w"], win["h"]]
    dw, dh = (v["outerWidth"] - v["innerWidth"], v["outerHeight"] - v["innerHeight"]) if a.viewport else (0, 0)
    tx = a.x if a.x is not None else cur[0]
    ty = a.y if a.y is not None else cur[1]
    scr = pick_screen(st["screens"], [tx, ty, max(1, a.W + dw), max(1, a.H + dh)]) or pick_screen(st["screens"], cur)
    if scr is None:
        scr = st["screens"][0]
    vx, vy, vw, vh = scr["visible"]
    notes = []
    fw, fh, s = fit_same_ratio(a.W, a.H, vw - dw, vh - dh)
    if s < 1.0:
        notes.append(f"요청 {a.W}×{a.H} 이 화면({int(vw)}×{int(vh)}, 메뉴 막대·Dock 제외)보다 커서 같은 비율 {fw}×{fh} 로 줄임")
    ww, wh = fw + dw, fh + dh
    nx = int(clamp(tx, vx, vx + vw - ww)) if a.x is None else int(tx)
    ny = int(clamp(ty, vy, vy + vh - wh)) if a.y is None else int(ty)
    if (a.x is None and nx != tx) or (a.y is None and ny != ty):
        notes.append(f"화면 밖으로 나가지 않게 위치를 {nx},{ny} 로 옮김")
    plan = {"window": {"pid": win["pid"], "index": win["index"], "title": win["title"]},
            "from": cur, "to": [nx, ny, int(ww), int(wh)],
            "viewportTarget": [fw, fh] if a.viewport else None, "screen": scr["frame"], "notes": notes,
            "dryRun": bool(a.dry_run)}
    if a.dry_run:
        print(json.dumps({"plan": plan}, ensure_ascii=False, indent=2))
        return
    set_window(win["pid"], win["index"], nx, ny, int(ww), int(wh))
    time.sleep(SETTLE_S)
    after = gather(a.account, st["tab"]["targetId"])
    # 이미 붙은 적 있는 탭은 aside 가 처음 크기로 뷰포트를 고정해 둔다 (실측: 창을 줄여도 innerWidth 가 그대로, 화면엔 가운데만 잘려 보임)
    bv, av = st.get("viewport") or {}, after.get("viewport") or {}
    if bv.get("innerWidth") == av.get("innerWidth") and bv.get("innerHeight") == av.get("innerHeight"):
        after.setdefault("warnings", []).append(
            "창 크기는 바뀌었지만 이 탭의 페이지 크기가 그대로다 (aside 가 붙은 탭은 처음 크기로 고정됨). "
            "바뀐 창에서 새 탭을 열어 대상 페이지를 다시 연 뒤 config 를 다시 만들 것")
    print(json.dumps({"plan": plan, "after": {k: after[k] for k in ("region", "viewport", "chromeTopPx", "warnings")}},
                     ensure_ascii=False, indent=2))


def video_scale(w_px, h_px):
    """screencapture 영상이 긴 변 VIDEO_MAX_PX 로 줄이는 비율 (1 이면 그대로)."""
    m = max(w_px, h_px)
    return 1.0 if m <= VIDEO_MAX_PX else VIDEO_MAX_PX / m


def bmp_bbox(path):
    """screencapture -t bmp 결과에서 자홍색(덮개) 픽셀의 바운딩 박스 [x, y, w, h] (표준 라이브러리만).
    모니터 색 공간에 따라 #ff00ff 가 (255, 3, 255) 처럼 조금 바뀌어 찍히므로 범위로 찾는다 (실측: LG HDR 모니터)."""
    import re
    b = open(path, "rb").read()
    off = int.from_bytes(b[10:14], "little")
    W = int.from_bytes(b[18:22], "little", signed=True)
    H = int.from_bytes(b[22:26], "little", signed=True)
    bpp = int.from_bytes(b[28:30], "little")
    if bpp not in (24, 32):
        return None
    bpx = bpp // 8
    row = (W * bpx + 3) // 4 * 4
    hi, lo = rb"[\xc8-\xff]", rb"[\x00-\x50]"          # 200 이상 / 80 이하
    fwd = re.compile(hi + lo + hi + (rb"[\x00-\xff]" if bpx == 4 else b""))          # B G R (A)
    rev = re.compile((rb"[\x00-\xff]" if bpx == 4 else b"") + hi + lo + hi)          # 뒤집은 줄: (A) R G B
    top_down = H < 0
    H = abs(H)
    xs0, xs1, ys = W, -1, []
    for y in range(0, H, 2):
        r0 = off + (y if top_down else H - 1 - y) * row
        line = b[r0:r0 + W * bpx]
        m = fwd.search(line)
        while m and m.start() % bpx:
            m = fwd.search(line, m.start() + 1)
        if not m:
            continue
        rl = line[::-1]
        n = rev.search(rl)
        while n and (len(rl) - n.start()) % bpx:
            n = rev.search(rl, n.start() + 1)
        last = (len(rl) - n.start()) // bpx - 1 if n else m.start() // bpx
        ys.append(y)
        xs0, xs1 = min(xs0, m.start() // bpx), max(xs1, last)
    if not ys:
        return None
    return [xs0, ys[0], xs1 - xs0 + 1, ys[-1] - ys[0] + 2]


def measure_page_rect(account, tab, cg_id):
    """창 스틸에서 페이지가 그려지는 영역을 잰다 (사이드바가 왼쪽에 있든 오른쪽에 있든).
    페이지 전체를 PAGE_MASK_MS 동안 자홍색으로 덮었다가 스스로 지운다. 덮개가 사라진 뒤에 돌아온다
    (바로 이어서 녹화해도 덮개가 안 찍히게)."""
    js = r'''
const pm = await attachBrowserTab(%s);
await pm.evaluate((ms) => { const d = document.createElement('div'); d.id = '__dvpage';
  d.style.cssText = 'position:fixed;inset:0;background:#ff00ff;z-index:2147483647;pointer-events:none';
  document.documentElement.appendChild(d); setTimeout(() => d.remove(), ms); }, %d);
await sleep(300);
console.log('%sOK');''' % (json.dumps(tab), PAGE_MASK_MS, SENTINEL)
    cmd = ["aside", "repl"] + (["--account", account] if account else []) + [js]
    code, out, err = run(cmd)
    t_mask = time.time()   # 덮개는 이 시각보다 앞서 씌워졌다 → 여기서부터 PAGE_MASK_MS 면 반드시 사라져 있다
    if SENTINEL + "OK" not in out + err:
        return None, "페이지 덮개를 못 씌움"
    tmp = f"/tmp/dv_page_{os.getpid()}.bmp"
    try:
        r = subprocess.run(["screencapture", "-x", "-o", "-t", "bmp", "-l", str(cg_id), tmp], capture_output=True, timeout=20)
        if r.returncode != 0 or not os.path.exists(tmp):
            return None, "창 스틸 실패"
        return bmp_bbox(tmp), None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
        # 덮개를 직접 지우고 남았는지 확인한다 (타이머는 예비. 덮개가 남으면 녹화가 자홍색으로 찍힌다, 실측)
        clear_js = r"""
const pc = await attachBrowserTab(%s);
const left = await pc.evaluate(() => { document.querySelectorAll('#__dvpage').forEach(d => d.remove());
  return document.querySelectorAll('#__dvpage').length; });
console.log('%sLEFT' + left);""" % (json.dumps(tab), SENTINEL)
        ok_clear = False
        for _ in range(3):
            code2, out2, err2 = run(["aside", "repl"] + (["--account", account] if account else []) + [clear_js])
            if SENTINEL + "LEFT0" in out2 + err2:
                ok_clear = True
                break
            time.sleep(0.5)
        if not ok_clear:
            left = PAGE_MASK_MS / 1000 + 0.2 - (time.time() - t_mask)
            if left > 0:
                time.sleep(left)
            print("경고: 페이지 덮개를 지웠는지 확인하지 못함 → 녹화 전에 그 창이 자홍색이 아닌지 snap 으로 확인할 것", file=sys.stderr)


def cmd_config(a):
    out = a.out
    if os.path.exists(out) and not a.force:
        raise SystemExit(f"이미 있음: {out} (덮어쓰려면 --force, 아니면 다른 이름)")
    st = gather(a.account, a.tab)
    v = st["viewport"]
    dpr = v["devicePixelRatio"]
    cg = None
    try:
        cg = cgwin.match_by_rect(cgwin.list_windows(), st["region"])
    except Exception:
        pass
    rec_px = [int(round(st["region"][2] * dpr)), int(round(st["region"][3] * dpr))]
    vs = video_scale(*rec_px) if cg else 1.0
    # 편집에서 브라우저 바·사이드바를 잘라낼 때 쓰는 녹화 영상 픽셀 기준 crop.
    crop, crop_src = [0, int(round(st["chromeTopPx"] * dpr)), int(round(v["innerWidth"] * dpr)),
                      int(round(v["innerHeight"] * dpr))], "guess-left"
    if cg:
        rect, why = measure_page_rect(a.account, st["tab"]["targetId"], cg["id"])
        pw, ph = int(round(v["innerWidth"] * dpr)), int(round(v["innerHeight"] * dpr))
        if rect:
            # Aside 는 툴바 배경을 페이지 색으로 물들인다 → 덮개 색이 툴바까지 번진다. 페이지는 창 아래쪽에 붙어 있으므로
            # 아래 끝에서 페이지 높이만큼을 페이지로 본다. 폭이 다르면 (옆 패널 등) 실측 왼쪽 끝 기준으로 두고 알린다.
            x0, y0, w0, h0 = rect
            if h0 > ph + 4:
                y0, h0 = y0 + h0 - ph, ph
            if abs(w0 - pw) > 4:
                st["warnings"].append(f"실측 페이지 폭 {w0}px 이 innerWidth×dpr {pw}px 와 다름 → shots 스틸로 cropHintPx 를 확인할 것")
            rect = [x0, y0, w0, h0]
        if rect:
            crop, crop_src = [int(round(x * vs)) for x in rect], "measured"
        else:
            st["warnings"].append(f"페이지 영역 실측 실패 ({why}) → cropHintPx 는 페이지가 왼쪽에 붙어 있다고 가정한 값. snap 으로 확인할 것")
    if vs < 1.0:
        st["warnings"].append(f"창이 {rec_px[0]}×{rec_px[1]}px 라 녹화 영상은 긴 변 {VIDEO_MAX_PX}px 로 줄어든다 (×{vs:.3f}). "
                              f"페이지 폭은 {int(v['innerWidth'] * dpr * vs)}px 로 남는다")
    cfg = {
        "account": a.account,
        "mode": "window" if cg else "region",   # record.sh 가 읽는다. window = 창만 녹화 (가려져도 됨)
        "cgWindowId": cg["id"] if cg else None,
        "asideWindowId": st["tab"].get("windowId"),
        "tabId": st["tab"]["targetId"],
        "tabTitle": st["tab"]["title"],
        "region": [int(round(x)) for x in st["region"]],
        "dpr": dpr,
        "viewport": {"w": v["innerWidth"], "h": v["innerHeight"]},
        "outer": {"w": v["outerWidth"], "h": v["outerHeight"]},
        "chromeTopPx": st["chromeTopPx"],
        "chromeSidePx": st["chromeSidePx"],
        "pageZoom": st["pageZoom"],
        "cropHintPx": crop,
        "cropHintSource": crop_src,    # measured = 창 스틸에서 잰 값, guess-left = 페이지가 왼쪽에 붙어 있다고 가정
        "recordPx": rec_px,
        "videoPx": [int(rec_px[0] * vs), int(rec_px[1] * vs)],
        "screen": st["screen"]["frame"] if st["screen"] else None,
        "warnings": st["warnings"],
        "createdAt": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    }
    d = os.path.dirname(os.path.abspath(out))
    os.makedirs(d, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
    print(f"저장: {os.path.abspath(out)}", file=sys.stderr)
    for w in st["warnings"]:
        print(f"경고: {w}", file=sys.stderr)


def osa(src):
    code, out, err = run(["osascript", "-e", src], timeout=30)
    if code != 0:
        raise RuntimeError(f"osascript 실패: {err.strip()}")
    return out.strip()


def frontmost_app():
    try:
        return osa('tell application "System Events" to get name of first process whose frontmost is true')
    except Exception:
        return None


def as_str(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def set_bounds_by_id(wid, x, y, w, h):
    osa(f'tell application "Aside" to set bounds of (first window whose id is {as_str(wid)}) to {{{x}, {y}, {x + w}, {y + h}}}')


def cmd_new(a):
    screens = list_screens()
    if not screens:
        raise SystemExit("화면 목록을 못 읽음")
    main_s = screens[0]
    need_w = a.W + (NEW_CHROME_W_EST if a.viewport else 0)
    need_h = a.H + (NEW_CHROME_H_EST if a.viewport else 0)

    def fits(sc):   # 창 전체가 그 화면의 보이는 영역 안에 들어가는가 (폭·높이 모두. 넘친 부분은 영상이 어긋나 찍힌다)
        return sc["visible"][2] >= need_w and sc["visible"][3] >= need_h

    def place(sc):  # 보이는 영역 왼쪽 위에서 NEW_X/NEW_Y 띄우되, 창이 넘치지 않게
        vx, vy, vw, vh = sc["visible"]
        return int(vx + max(0, min(NEW_X, vw - need_w))), int(vy + max(0, min(NEW_Y, vh - need_h)))

    if a.x is not None and a.y is not None:
        tgt = pick_screen(screens, [a.x, a.y, need_w, need_h]) or main_s
        x, y = a.x, a.y
    else:
        # 위치를 안 주면 창이 들어가는 화면을 고른다: 주 모니터 → 다른 실제 모니터(큰 순) → 가상 화면
        ok = [sc for sc in screens if fits(sc)]
        real = [sc for sc in ok if VSCREEN_NAME not in (sc.get("name") or "")]
        virt = [sc for sc in ok if VSCREEN_NAME in (sc.get("name") or "")]
        if main_s in real:
            tgt = main_s
        elif real:
            tgt = max(real, key=lambda sc: sc["visible"][2] * sc["visible"][3])
        elif virt:
            tgt = virt[0]
        else:   # 어디에도 안 들어가면 덜 줄어드는 화면
            tgt = max(screens, key=lambda sc: min(sc["visible"][2] / need_w, sc["visible"][3] / need_h))
        x, y = place(tgt)
    url = a.url or NEW_URL
    plan = {"create": {"x": x, "y": y, "w": a.W, "h": a.H, "url": url, "viewport": bool(a.viewport)},
            "screen": {"name": tgt.get("name"), "frame": [int(v) for v in tgt["frame"]],
                       "visible": [int(v) for v in tgt["visible"][2:]]},
            "windowNeeds": [need_w, need_h],
            "note": "Aside 가 잠깐 앞으로 왔다가 원래 앞에 있던 앱으로 돌아간다. 사용자 창은 건드리지 않는다."}
    if not fits(tgt):
        if need_w <= VSCREEN_W and need_h <= VSCREEN_H:
            plan["sizeNote"] = (f"창 {need_w}×{need_h} 이 들어가는 모니터가 없다. 이대로 만들면 같은 비율로 줄어든다. "
                                f"원래 크기가 필요하면 가상 화면을 쓴다: vscreen.sh start 후 new 를 다시 실행 "
                                f"(촬영 뒤 window.sh close → vscreen.sh stop)")
            plan["needVscreen"] = True
        else:
            plan["sizeNote"] = (f"창 {need_w}×{need_h} 은 실제 모니터에도 가상 화면({VSCREEN_W}×{VSCREEN_H})에도 안 들어간다. "
                                f"같은 비율로 줄여 찍고 편집에서 키운다")
    if a.dry_run:
        print(json.dumps({"plan": plan}, ensure_ascii=False, indent=2))
        return
    prev = frontmost_app()
    restore = ""
    if prev and PROC_MATCH not in prev:
        restore = f'\ntell application "System Events" to set frontmost of process {as_str(prev)} to true'
    wid = osa(f'''tell application "Aside"
  set w to make new window
  set bounds of w to {{{x}, {y}, {x + a.W}, {y + a.H}}}
  set URL of active tab of w to {as_str(url)}
  set wid to id of w
end tell{restore}
return wid''')
    time.sleep(SETTLE_S * 2)
    notes, warn = [], []
    try:
        st = gather(a.account, None, wid)
    except SystemExit as e:
        raise SystemExit(f"새 창(id {wid})을 만들었지만 계정 {a.account or '(기본)'} 의 탭 목록에 없다: 다른 프로필에 열렸을 수 있다. "
                         f"그 창은 window.sh close {wid} 로 닫고, 사용자에게 녹화할 프로필에서 새 창(Cmd+N)을 열어 달라고 한 뒤 "
                         f"window.sh set / config 로 진행할 것. ({e})")
    v = st["viewport"]
    if a.viewport:
        dw, dh = v["outerWidth"] - v["innerWidth"], v["outerHeight"] - v["innerHeight"]
        scr = pick_screen(screens, st["region"]) or main_s
        vx, vy, vw, vh = scr["visible"]
        aw, ah = vx + vw - x, vy + vh - y      # 창 왼쪽 위에서 화면 끝까지 쓸 수 있는 폭·높이
        tw, th = a.W, a.H
        sc_ = min(1.0, (aw - dw) / tw, (ah - dh) / th)
        if sc_ < 1.0:   # 창이 화면을 넘치면 넘친 부분이 어긋나거나 검게 찍힌다 (실측) → 같은 비율로 줄인다
            tw, th = int(math.floor(tw * sc_)), int(math.floor(th * sc_))
            notes.append(f"페이지 {a.W}×{a.H} 은 이 화면(보이는 {int(vw)}×{int(vh)})에 안 들어가 같은 비율 {tw}×{th} 로 줄임. "
                         f"원래 크기가 필요하면 더 큰 모니터나 vscreen.sh 가상 화면에 만들 것")
        set_bounds_by_id(wid, x, y, tw + dw, th + dh)
        time.sleep(SETTLE_S)
        st = gather(a.account, st["tab"]["targetId"])
        v = st["viewport"]
        if (v["innerWidth"], v["innerHeight"]) != (tw, th):
            warn.append(f"페이지 크기가 {v['innerWidth']}×{v['innerHeight']} 로 요청({tw}×{th})과 다르다")
    after_front = frontmost_app()
    if prev and after_front != prev:
        warn.append(f"맨 앞 앱이 {prev} → {after_front} 로 바뀜 (돌려놓기 실패). 사용자에게 알릴 것")
    dpr = v["devicePixelRatio"]
    rec_px = [int(st["region"][2] * dpr), int(st["region"][3] * dpr)]
    if video_scale(*rec_px) < 1.0:
        notes.append(f"창이 {rec_px[0]}×{rec_px[1]}px 라 녹화 영상은 긴 변 {VIDEO_MAX_PX}px 로 줄어든다. "
                     f"사이드바를 접으면 줄어들지 않을 수 있다")
    print(json.dumps({"asideWindowId": wid, "tab": st["tab"], "viewport": {"w": v["innerWidth"], "h": v["innerHeight"], "dpr": dpr},
                      "region": st["region"], "notes": notes, "warnings": st["warnings"] + warn,
                      "next": "run.sh 의 TAB_<계정> 에 tab.targetId 를 쓰고, window.sh config shoot.config.json --tab <targetId> 로 config 를 만든다"},
                     ensure_ascii=False, indent=2))


def cmd_close(a):
    osa(f'tell application "Aside" to close (first window whose id is {as_str(a.window_id)})')
    print(f"닫음: Aside 창 {a.window_id}")


def main():
    ap = argparse.ArgumentParser(prog="window.sh", description="Aside 창 조회/설정, shoot.config.json 생성")
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--account", help="aside 계정 id (없으면 기본 계정)")
    common.add_argument("--tab", help="대상 탭 targetId (없으면 포커스된 창의 활성 탭)")
    sub.add_parser("get", parents=[common])
    p = sub.add_parser("set", parents=[common])
    p.add_argument("W", type=int); p.add_argument("H", type=int)
    p.add_argument("--x", type=int); p.add_argument("--y", type=int)
    p.add_argument("--viewport", action="store_true", help="W H 를 페이지 보이는 영역 크기로 해석")
    p.add_argument("--front", action="store_true", help="탭의 창을 못 찾으면 Aside 맨 앞 창을 대상으로")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("new")
    p.add_argument("W", type=int); p.add_argument("H", type=int)
    p.add_argument("--account", help="aside 계정 id (없으면 기본 계정)")
    p.add_argument("--x", type=int); p.add_argument("--y", type=int)
    p.add_argument("--url", help=f"처음 열 주소 (기본 {NEW_URL})")
    p.add_argument("--viewport", action="store_true", help="W H 를 페이지 보이는 영역 크기로 맞춤")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("config", parents=[common])
    p.add_argument("out"); p.add_argument("--force", action="store_true")
    p = sub.add_parser("close")
    p.add_argument("window_id", help="new 가 알려 준 asideWindowId")
    a = ap.parse_args()
    {"get": cmd_get, "set": cmd_set, "new": cmd_new, "config": cmd_config, "close": cmd_close}[a.cmd](a)


main()
PY
