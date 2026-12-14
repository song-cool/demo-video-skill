// pinperm <displayID> <x> <y>: 그 화면 자리를 macOS 에 영구 저장 (미러 끔). 다른 화면은 지금 자리 그대로 함께 저장된다.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
int main(int argc, const char **argv) { @autoreleasepool {
  CGDirectDisplayID did = atoi(argv[1]); int x = atoi(argv[2]), y = atoi(argv[3]);
  CGDisplayConfigRef cfg; CGBeginDisplayConfiguration(&cfg);
  CGConfigureDisplayMirrorOfDisplay(cfg, did, kCGNullDirectDisplay);
  CGConfigureDisplayOrigin(cfg, did, x, y);
  CGError e = CGCompleteDisplayConfiguration(cfg, kCGConfigurePermanently);
  printf("permanent config err=%d\n", e);
} return 0; }
