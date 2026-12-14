// vdisplay: 가상 모니터(레티나, 2배)를 만들고 이 프로세스가 살아 있는 동안 유지한다 (CGVirtualDisplay, macOS 비공개 API)
// 사용: vdisplay <폭pt> <높이pt> [이름]
//   → "READY id=<displayID> x,y,w,h scale=2.0 arranged=<remembered|fixed>" 출력 후 SIGTERM/SIGINT 까지 대기
// - 가장 오른쪽 화면의 오른쪽에 붙인다. 기존 화면은 원래 자리 그대로 다시 고정한다 (미러링 끔).
// - arranged=remembered: macOS 가 기억한 자리에 바로 붙었다 (다른 화면 영향 없음).
//   arranged=fixed: 처음 보는 배치라 macOS 가 잠깐 주 모니터 자리에 놓았다가(맥북 화면이 몇 초 미러링) 고쳤다
//   → vscreen.sh pin 으로 자리를 저장해 두면 다음부터는 remembered 가 된다.
// - 설정은 kCGConfigureForAppOnly: 이 프로그램이 끝나면 macOS 가 되돌린다. 일련번호가 고정이라 자리 기억이 이어진다.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <AppKit/AppKit.h>
@interface CGVirtualDisplayDescriptor : NSObject
@property(retain, nonatomic) dispatch_queue_t queue;
@property(retain, nonatomic) NSString *name;
@property(nonatomic) unsigned int maxPixelsHigh;
@property(nonatomic) unsigned int maxPixelsWide;
@property(nonatomic) CGSize sizeInMillimeters;
@property(nonatomic) unsigned int serialNum;
@property(nonatomic) unsigned int productID;
@property(nonatomic) unsigned int vendorID;
@property(copy, nonatomic) void (^terminationHandler)(id, id);
@end
@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(unsigned int)w height:(unsigned int)h refreshRate:(double)r;
@end
@interface CGVirtualDisplaySettings : NSObject
@property(retain, nonatomic) NSArray *modes;
@property(nonatomic) unsigned int hiDPI;
@end
@interface CGVirtualDisplay : NSObject
@property(readonly, nonatomic) unsigned int displayID;
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)d;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)s;
@end

static volatile sig_atomic_t stop = 0;
static void onsig(int s) { stop = 1; }

int main(int argc, const char **argv) {
  @autoreleasepool {
    if (argc < 3) { fprintf(stderr, "usage: vdisplay W H [name]\n"); return 2; }
    unsigned w = atoi(argv[1]), h = atoi(argv[2]);
    NSString *name = argc > 3 ? [NSString stringWithUTF8String:argv[3]] : @"Demo Video Virtual";
    // 기존 화면 배치 기록 (가상 화면을 붙인 뒤 이 값 그대로 다시 고정한다)
    CGDirectDisplayID orig[16]; uint32_t norig = 0; CGGetOnlineDisplayList(16, orig, &norig);
    CGPoint origAt[16]; double maxRight = -1e9, topOfRight = 0;
    for (uint32_t i = 0; i < norig; i++) { CGRect r = CGDisplayBounds(orig[i]); origAt[i] = r.origin;
      if (CGRectGetMaxX(r) > maxRight) { maxRight = CGRectGetMaxX(r); topOfRight = r.origin.y; } }
    CGVirtualDisplayDescriptor *d = [CGVirtualDisplayDescriptor new];
    d.queue = dispatch_get_main_queue();
    d.name = name;
    d.maxPixelsWide = w * 2; d.maxPixelsHigh = h * 2;
    d.sizeInMillimeters = CGSizeMake(w * 0.2, h * 0.2);
    d.vendorID = 0xEEEE; d.productID = 0x1235; d.serialNum = 0x0002;
    d.terminationHandler = ^(id a, id b) { stop = 1; };
    CGVirtualDisplay *vd = [[CGVirtualDisplay alloc] initWithDescriptor:d];
    if (!vd) { fprintf(stderr, "가상 화면 생성 실패\n"); return 1; }
    CGVirtualDisplaySettings *s = [CGVirtualDisplaySettings new];
    s.hiDPI = 1;
    s.modes = @[[[CGVirtualDisplayMode alloc] initWithWidth:w height:h refreshRate:60]];
    if (![vd applySettings:s]) { fprintf(stderr, "설정 실패\n"); return 1; }
    signal(SIGINT, onsig); signal(SIGTERM, onsig);
    CGDirectDisplayID did = vd.displayID;
    // 화면이 잡힐 때까지 기다린다
    for (int i = 0; i < 60; i++) { [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.05]]; if (CGDisplayPixelsWide(did) > 0) break; }
    [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.3]];
    // 기억된 자리에 붙었는지: 미러 아님 + 기존 화면이 모두 제자리
    BOOL ok = CGDisplayMirrorsDisplay(did) == kCGNullDirectDisplay;
    for (uint32_t i = 0; i < norig && ok; i++) {
      CGRect r = CGDisplayBounds(orig[i]);
      if ((int)r.origin.x != (int)origAt[i].x || (int)r.origin.y != (int)origAt[i].y || CGDisplayMirrorsDisplay(orig[i]) != kCGNullDirectDisplay) ok = NO;
    }
    const char *arranged = ok ? "remembered" : "fixed";
    // 아니면 한 번의 설정으로: 모든 화면 미러링 끔, 기존 화면은 원래 자리, 가상 화면은 가장 오른쪽 화면 오른쪽에.
    for (int attempt = 0; !ok && attempt < 20; attempt++) {
      CGDisplayConfigRef cfg; CGBeginDisplayConfiguration(&cfg);
      CGDirectDisplayID now[16]; uint32_t nnow = 0; CGGetOnlineDisplayList(16, now, &nnow);
      for (uint32_t i = 0; i < nnow; i++) CGConfigureDisplayMirrorOfDisplay(cfg, now[i], kCGNullDirectDisplay);
      for (uint32_t i = 0; i < norig; i++) CGConfigureDisplayOrigin(cfg, orig[i], (int32_t)origAt[i].x, (int32_t)origAt[i].y);
      CGConfigureDisplayOrigin(cfg, did, (int32_t)maxRight, (int32_t)topOfRight);
      CGError e = CGCompleteDisplayConfiguration(cfg, kCGConfigureForAppOnly);
      [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
      CGRect vb = CGDisplayBounds(did);
      if (e == kCGErrorSuccess && (int)vb.origin.x == (int)maxRight && CGDisplayMirrorsDisplay(did) == kCGNullDirectDisplay) break;
    }
    CGRect b = CGDisplayBounds(did);
    CGDisplayModeRef m = CGDisplayCopyDisplayMode(did);
    double sc = m ? (double)CGDisplayModeGetPixelWidth(m) / CGDisplayModeGetWidth(m) : 0;
    if (m) CGDisplayModeRelease(m);
    printf("READY id=%u %d,%d,%d,%d scale=%.1f arranged=%s\n", did, (int)b.origin.x, (int)b.origin.y, (int)b.size.width, (int)b.size.height, sc, arranged);
    fflush(stdout);
    while (!stop) { [[NSRunLoop mainRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.2]]; }
    printf("BYE\n");
  }
  return 0;
}
