#!/usr/bin/env python3
"""cgwin.py: macOS 창 번호(CGWindowID) 찾기·감시 (창 단위 녹화용, 표준 라이브러리만)

record.sh · window.sh 가 쓴다. 직접 쓸 수도 있다.
  python3 cgwin.py list                         Aside 창 목록 (번호, 화면 표시 여부, 위치·크기, 제목)
  python3 cgwin.py resolve --config shoot.config.json
                                                녹화할 창 번호 하나를 출력 (없으면 종료 코드 1)
  python3 cgwin.py watch <id> <out.txt> [--interval 0.1]
                                                녹화 중 감시: 창 상태가 바뀔 때 "epochms on|OFF x,y,w,h",
                                                사용자 마우스가 보이는 녹화 창 위에 오르내릴 때 "epochms MOUSE 1|0"
- 창 번호는 창이 살아 있는 동안 바뀌지 않는다. 창을 닫았다 열면 바뀐다 → resolve 가 config 의 위치·크기로 다시 찾는다.
- "onscreen=false" 는 가려진 게 아니라 최소화·다른 데스크톱(Space)·숨김이다. 다른 앱 창에 가려진 것은 true 그대로이고 녹화도 된다.
"""
import argparse, json, subprocess, sys, time

# ── 설정값 ──────────────────────────────────────────────
OWNER_MATCH = "Aside"   # 창 주인 앱 이름에 들어 있는 문자열
MIN_W, MIN_H = 300, 200 # 이보다 작은 창(메뉴 막대 조각 등)은 무시
MATCH_TOL = 6           # 위치·크기 매칭 허용 오차 (포인트)

JXA = r'''
ObjC.import("CoreGraphics"); ObjC.import("Foundation");
const r = $.CGWindowListCopyWindowInfo($.kCGWindowListOptionAll, 0);
const a = ObjC.deepUnwrap(ObjC.castRefToObject(r)) || [];
JSON.stringify(a.filter(w => (w.kCGWindowOwnerName || "").includes("%s") && w.kCGWindowLayer === 0)
  .map(w => ({id: w.kCGWindowNumber, onscreen: !!w.kCGWindowIsOnscreen, owner: w.kCGWindowOwnerName,
              title: w.kCGWindowName || "", x: w.kCGWindowBounds.X, y: w.kCGWindowBounds.Y,
              w: w.kCGWindowBounds.Width, h: w.kCGWindowBounds.Height})));
''' % OWNER_MATCH


def list_windows():
    r = subprocess.run(["osascript", "-l", "JavaScript", "-e", JXA], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError("창 목록을 못 읽음: " + r.stderr.strip())
    return [w for w in json.loads(r.stdout.strip() or "[]") if w["w"] >= MIN_W and w["h"] >= MIN_H]


def rect(w):
    return [w["x"], w["y"], w["w"], w["h"]]


def same_rect(a, b, tol=MATCH_TOL):
    return all(abs(a[i] - b[i]) <= tol for i in range(4))


def match_by_rect(wins, region):
    """region 과 위치·크기가 같은 창. 여럿이면 화면에 보이는 것 우선."""
    c = [w for w in wins if same_rect(rect(w), region)]
    c.sort(key=lambda w: not w["onscreen"])
    return c[0] if c else None


def resolve(cfg):
    """config 의 cgWindowId 가 살아 있으면 그것, 아니면 region 으로 다시 찾는다."""
    wins = list_windows()
    want = cfg.get("cgWindowId")
    if want is not None:
        for w in wins:
            if w["id"] == want:
                return w, None
    region = cfg.get("region")
    w = match_by_rect(wins, region) if region else None
    note = None
    if w and want is not None:
        note = f"config 의 창 번호 {want} 가 없어 같은 위치·크기의 창 {w['id']} 를 씀 (window.sh config --force 로 다시 만들 것)"
    return w, note


def describe(w):
    return f"{'on ' if w['onscreen'] else 'OFF'} {int(w['x'])},{int(w['y'])},{int(w['w'])},{int(w['h'])}"


def main():
    ap = argparse.ArgumentParser(prog="cgwin.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("resolve"); p.add_argument("--config", required=True)
    p = sub.add_parser("watch"); p.add_argument("id", type=int); p.add_argument("out")
    p.add_argument("--interval", type=float, default=0.1)
    a = ap.parse_args()

    if a.cmd == "list":
        for w in list_windows():
            print(f"{w['id']}\t{describe(w)}\t{w['title']}")
    elif a.cmd == "resolve":
        cfg = json.load(open(a.config, encoding="utf-8"))
        w, note = resolve(cfg)
        if note:
            print("경고: " + note, file=sys.stderr)
        if not w:
            sys.exit("녹화할 창을 찾지 못함: 창을 닫았거나 옮겼다 → window.sh config <out> --force 로 다시 만들 것")
        if not w["onscreen"]:
            print("경고: 창이 최소화됐거나 다른 데스크톱(Space)에 있음 → 화면이 멈춘 채 녹화된다. 창을 지금 데스크톱으로 돌려놓을 것",
                  file=sys.stderr)
        print(w["id"])
    elif a.cmd == "watch":
        watch(a.id, a.out, a.interval)


# 녹화 중 감시: osascript 하나가 계속 돌며 interval 마다 한 줄 ("epochms on x,y,w,h 0|1" 또는 "epochms OFF 0").
# 마지막 칸 1 = 사용자의 실제 마우스가 "보이는" 녹화 창 위에 있다 → 그 커서가 녹화되고 페이지가 호버에 반응한다 (실측).
# 녹화 창이 다른 창에 가려진 자리면 0 이다 (가려진 창에는 커서가 안 찍힌다, 실측 0/15).
WATCH_JXA = r'''
ObjC.import('CoreGraphics'); ObjC.import('AppKit'); ObjC.import('Foundation');
function run(argv) {
  const want = parseInt(argv[0]), interval = parseFloat(argv[1]);
  const out = $.NSFileHandle.fileHandleWithStandardOutput;
  while (true) {
    const mainH = $.NSScreen.screens.objectAtIndex(0).frame.size.height;
    const ws = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(
      $.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0))) || [];
    const m = $.NSEvent.mouseLocation, mx = m.x, my = mainH - m.y;
    let mine = null, top = 0;
    for (const w of ws) {
      if (w.kCGWindowLayer !== 0) continue;
      const b = w.kCGWindowBounds;
      if (!top && mx >= b.X && mx < b.X + b.Width && my >= b.Y && my < b.Y + b.Height) top = w.kCGWindowNumber;
      if (w.kCGWindowNumber === want) mine = b;
    }
    const st = mine ? "on " + [mine.X, mine.Y, mine.Width, mine.Height].map(Math.round).join(",") : "OFF";
    out.writeData($(Date.now() + " " + st + " " + ((mine && top === want) ? 1 : 0) + "\n").dataUsingEncoding($.NSUTF8StringEncoding));
    delay(interval);
  }
}'''


def watch(wid, out, interval):
    """바뀔 때만 기록: "epochms on x,y,w,h" / "epochms OFF" (창 상태), "epochms MOUSE 1|0" (사용자 커서가 보이는 녹화 창 위)."""
    import signal
    p = subprocess.Popen(["osascript", "-l", "JavaScript", "-e", WATCH_JXA, str(wid), str(interval)],
                         stdout=subprocess.PIPE, text=True)

    def stop(*_):   # record.sh 가 이 프로세스를 끄면 osascript 도 같이 끈다
        p.terminate()
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    last_st, last_m = None, None
    with open(out, "a", encoding="utf-8") as f:
        for ln in p.stdout:
            parts = ln.split()
            if len(parts) < 3:
                continue
            ts, over = parts[0], parts[-1]
            st = " ".join(parts[1:-1])
            if st != last_st:
                f.write(f"{ts} {st}\n"); last_st = st
            if over != last_m:
                f.write(f"{ts} MOUSE {over}\n"); last_m = over
            f.flush()


if __name__ == "__main__":
    main()
