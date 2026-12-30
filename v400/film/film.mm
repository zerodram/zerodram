// film URL FOLDER WIDTH HEIGHT SCRIPT [RATE]: opens a page without a window on the screen, runs a script in it, and keeps what the page looks like meanwhile, at real speed.
// The script says film('go') and film('stop'). FOLDER gets the pictures and list.txt for ffmpeg, with the real time that every picture was there.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#import <mach/mach_time.h>
static double now() { return CACurrentMediaTime(); }
@interface Film : NSObject <NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler, WKScriptMessageHandlerWithReply>
@end
@implementation Film {
    NSWindow* window;
    WKWebView* view;
    NSString *folder, *script;
    NSMutableArray<NSNumber*>* times;
    dispatch_queue_t files;
    double rate;
    bool rolling;
}
- (void)applicationDidFinishLaunching:(NSNotification*)__unused n {
    NSArray<NSString*>* const a = NSProcessInfo.processInfo.arguments;
    folder = a[2], script = a[5], rate = a.count > 6 ? a[6].doubleValue : 12, times = [NSMutableArray new];
    files = dispatch_queue_create("files", dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_UTILITY, 0));
    WKWebViewConfiguration* const c = [WKWebViewConfiguration new];
    c.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    if (@available(macOS 14, *)) c.preferences.inactiveSchedulingPolicy = WKInactiveSchedulingPolicyNone;
    [c.userContentController addScriptMessageHandler:self name:@"film"];
    [c.userContentController addScriptMessageHandlerWithReply:self contentWorld:WKContentWorld.pageWorld name:@"wait"];
    [c.userContentController addUserScript:[[WKUserScript alloc] initWithSource:@"Object.defineProperty(document, 'hidden', {get: () => false}); window.film = x => window.webkit.messageHandlers.film.postMessage(x); window.wait = ms => window.webkit.messageHandlers.wait.postMessage(ms); "
        "{ let due = [], id = 0; window.requestAnimationFrame = f => { due.push([++id, f]); return id; }; window.cancelAnimationFrame = n => { due = due.filter(x => x[0] !== n); }; window.oneframe = () => { const now = due; due = []; for (const x of now) x[1](performance.now()); }; }"
                                                                  injectionTime:WKUserScriptInjectionTimeAtDocumentStart forMainFrameOnly:YES]];
    const NSRect size = NSMakeRect(0, 0, a[3].doubleValue, a[4].doubleValue);
    view = [[WKWebView alloc] initWithFrame:size configuration:c];
    view.navigationDelegate = self;
    window = [[NSWindow alloc] initWithContentRect:size styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
    window.appearance = [NSAppearance appearanceNamed:getenv("DARK") ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
    window.contentView = view;
    [view loadRequest:[NSURLRequest requestWithURL:[NSURL URLWithString:a[1]]]];
}
- (void)webView:(WKWebView*)__unused w didFinishNavigation:(WKNavigation*)__unused n {
    [view callAsyncJavaScript:script arguments:nil inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id text, NSError* e) {
        puts(e ? e.description.UTF8String : [text description].UTF8String);
        self->rolling = false;
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            dispatch_sync(self->files, ^{});
            NSMutableString* const s = [NSMutableString stringWithString:@"ffconcat version 1.0\n"];
            for (NSUInteger i = 0; i < self->times.count; i++)
                [s appendFormat:@"file %05lu.jpg\nduration %.4f\n", (unsigned long)i, i + 1 < self->times.count ? self->times[i + 1].doubleValue - self->times[i].doubleValue : 0.1];
            [s writeToFile:[self->folder stringByAppendingPathComponent:@"list.txt"] atomically:YES encoding:NSUTF8StringEncoding error:nil];
            printf("%lu pictures in %.1f s\n", (unsigned long)self->times.count, self->times.lastObject.doubleValue - self->times.firstObject.doubleValue);
            exit(e ? 1 : 0);
        });
    }];
}
- (void)userContentController:(WKUserContentController*)__unused c didReceiveScriptMessage:(WKScriptMessage*)m {
    const bool go = [m.body isEqual:@"go"];
    if (go && !rolling) rolling = true, [self picture];
    if (!go) rolling = false;
}
- (void)userContentController:(WKUserContentController*)__unused c didReceiveScriptMessage:(WKScriptMessage*)m replyHandler:(void (^)(id, NSString*))reply {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t([m.body doubleValue] * NSEC_PER_MSEC)), dispatch_get_main_queue(), ^{ reply(@YES, nil); });
}
- (void)picture { // a window that nobody sees gets no animation frames, so the page gets one from here before every picture
    if (rolling) [view evaluateJavaScript:@"oneframe(), 1" completionHandler:^(id __unused r, NSError* __unused e) { [self snapshot]; }];
}
- (void)snapshot {
    const double begin = now();
    [view takeSnapshotWithConfiguration:nil completionHandler:^(NSImage* i, NSError* e) {
        if (i && !e) {
            const NSUInteger n = self->times.count;
            [self->times addObject:@(begin)];
            CGImageRef const image = CGImageRetain([i CGImageForProposedRect:nil context:nil hints:nil]);
            NSString* const path = [self->folder stringByAppendingPathComponent:[NSString stringWithFormat:@"%05lu.jpg", (unsigned long)n]];
            dispatch_async(self->files, ^{
                CGImageDestinationRef const d = CGImageDestinationCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:path], CFSTR("public.jpeg"), 1, nil);
                CGImageDestinationAddImage(d, image, (__bridge CFDictionaryRef)@{(__bridge NSString*)kCGImageDestinationLossyCompressionQuality: @0.95});
                CGImageDestinationFinalize(d);
                CFRelease(d);
                CGImageRelease(image);
            });
        }
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, int64_t(MAX(0, begin + 1 / self->rate - now()) * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ [self picture]; });
    }];
}
@end
int main() {
    @autoreleasepool {
        NSApplication* const a = NSApplication.sharedApplication;
        Film* const film = [Film new];
        a.delegate = film;
        a.activationPolicy = NSApplicationActivationPolicyProhibited;
        [a run];
    }
}
