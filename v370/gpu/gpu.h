// The energy that the GPU has used so far in joules (IOReport), only for measurements
#include <CoreFoundation/CoreFoundation.h>
extern "C" { typedef struct IOReportSubscription* Sub4;
CFDictionaryRef IOReportCopyChannelsInGroup(CFStringRef, CFStringRef, uint64_t, uint64_t, uint64_t); Sub4 IOReportCreateSubscription(void*, CFMutableDictionaryRef, CFMutableDictionaryRef*, uint64_t, CFTypeRef);
CFDictionaryRef IOReportCreateSamples(Sub4, CFMutableDictionaryRef, CFTypeRef); CFStringRef IOReportChannelGetChannelName(CFDictionaryRef); CFStringRef IOReportChannelGetUnitLabel(CFDictionaryRef); int64_t IOReportSimpleGetIntegerValue(CFDictionaryRef, int32_t); }
static double gpu_joules() {
    static CFMutableDictionaryRef sub; static Sub4 s = [] { CFDictionaryRef c = IOReportCopyChannelsInGroup(CFSTR("Energy Model"), NULL, 0, 0, 0); CFMutableDictionaryRef m = CFDictionaryCreateMutableCopy(NULL, 0, c); return IOReportCreateSubscription(NULL, m, &sub, 0, NULL); }();
    CFDictionaryRef a = IOReportCreateSamples(s, sub, NULL); CFArrayRef r = (CFArrayRef)CFDictionaryGetValue(a, CFSTR("IOReportChannels")); double sum = 0;
    for (CFIndex i = 0; i < CFArrayGetCount(r); i++) { CFDictionaryRef x = (CFDictionaryRef)CFArrayGetValueAtIndex(r, i); if (CFStringCompare(IOReportChannelGetChannelName(x), CFSTR("GPU Energy"), 0) != kCFCompareEqualTo) continue;
        char u[32] = ""; CFStringRef l = IOReportChannelGetUnitLabel(x); if (l) CFStringGetCString(l, u, sizeof u, kCFStringEncodingUTF8); char* q = u; while (*q == ' ') q++; sum += double(IOReportSimpleGetIntegerValue(x, 0)) * (!strncmp(q, "mJ", 2) ? 1e-3 : !strncmp(q, "uJ", 2) ? 1e-6 : !strncmp(q, "nJ", 2) ? 1e-9 : 1); }
    CFRelease(a); return sum;
}
