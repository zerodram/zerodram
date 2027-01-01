// zerodram-reader: the text of a document or a picture, for models that can only read text. It works on this computer, with
// what macOS brings along: PDFKit, the text recognition of the Vision framework, and the readers for office files.
//
//   zerodram-reader NAME < FILE
//   zerodram-reader --ready     prepares the text recognition, which takes a while after an update
//   zerodram-reader --pixels N < FILE     a picture as PPM, for models that can see. It becomes smaller if it has more than N pixels
//   zerodram-reader --words LANGUAGE < FILE     of these words, one in a line, those that the spelling checker does not know. Behind each,
//                         after tabs, up to five others that it proposes
//
// NAME tells the kind of the file. Every page becomes a line of JSON:
//   {"page": 1, "pages": 3, "text": "..", "seen": true}      seen: the text comes from a picture of the page
// or, if nothing can be read, {"error": ".."}. The pages of a PDF whose text is in the file come first: they take no time. The
// others follow as soon as they are recognised, mostly in their order. If there are many, a quick look at them comes first, with
// "rough": true: it finds about two thirds of the words, enough to know which pages a question is about. The program that started
// this one can then ask for some pages first: their numbers in a line on file 3, if that is a pipe.
#import <AppKit/AppKit.h>
#import <PDFKit/PDFKit.h>
#import <Vision/Vision.h>
#include <mach-o/dyld.h>
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

// In the system, but not in its headers: libarchive among them.
struct archive;
struct archive_entry;
extern "C" {
__attribute__((weak_import)) bool _set_user_dir_suffix(const char* name);
__attribute__((weak_import)) int sandbox_init_with_parameters(const char* rules, uint64_t flags, const char* const* more, char** problem);
archive* archive_read_new();
int archive_read_free(archive*);
int archive_read_open_memory(archive*, const void*, size_t);
int archive_read_next_header(archive*, archive_entry**);
ssize_t archive_read_data(archive*, void*, size_t);
int archive_format(archive*);
const char* archive_entry_pathname_utf8(archive_entry*);
const char* archive_entry_pathname(archive_entry*);
int64_t archive_entry_size(archive_entry*);
int archive_entry_size_is_set(archive_entry*);
mode_t archive_entry_filetype(archive_entry*);
int archive_read_support_filter_gzip(archive*);
int archive_read_support_filter_bzip2(archive*);
int archive_read_support_filter_xz(archive*);
int archive_read_support_filter_lzma(archive*);
int archive_read_support_filter_zstd(archive*) __attribute__((weak_import));
int archive_read_support_filter_lz4(archive*) __attribute__((weak_import));
int archive_read_support_format_zip(archive*);
int archive_read_support_format_7zip(archive*);
int archive_read_support_format_rar(archive*);
int archive_read_support_format_rar5(archive*) __attribute__((weak_import));
int archive_read_support_format_tar(archive*);
int archive_read_support_format_cab(archive*);
int archive_read_support_format_raw(archive*);
}

namespace {
constexpr NSUInteger PAGES = 2000;
constexpr double SIDE = 2000;  // longest side in pixels of a page that is recognised. More takes longer, and finds nothing more
constexpr NSUInteger FEW = 24; // a page with fewer letters is a scan
constexpr size_t CREW = 3;     // pages that are recognised at the same time. The neural engine has enough to do then
constexpr size_t MANY = 12;    // more pages than this get a quick look first, by so many threads:
constexpr int LOOKS = 4;
constexpr double PAUSE = 3; // so many seconds the others wait meanwhile: together both would take much longer

bool wishes; // somebody may ask for pages on file 3
FILE* out; // The frameworks print messages now and then. They go to the errors, not between these lines.

void say(NSDictionary* d) {
    NSData* const j = [NSJSONSerialization dataWithJSONObject:d options:NSJSONWritingWithoutEscapingSlashes error:nil];
    fwrite(j.bytes, 1, j.length, out);
    fputc('\n', out);
    if (fflush(out)) exit(1); // nobody listens
}

int refuse(NSString* why) {
    say(@{@"error" : why});
    return 1;
}

// language: it, de, ... The dictionary is that of the system, with the words that the user has added to it.
int unknown(NSData* data, NSString* language) {
    NSSpellChecker* const c = NSSpellChecker.sharedSpellChecker;
    NSString* one = nil;
    for (NSString* const l in c.availableLanguages)
        if ([l isEqualToString:language] || (!one && [l hasPrefix:[language stringByAppendingString:@"_"]])) one = l;
    NSString* const text = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (!one || !text) return refuse(@"there is no dictionary of this language");
    c.automaticallyIdentifiesLanguages = NO;
    const auto known = [&](NSString* w) {
        for (int i = 0;; i++) {
            const auto start = std::chrono::steady_clock::now();
            if ([c checkSpellingOfString:w startingAt:0 language:one wrap:NO inSpellDocumentWithTag:0 wordCount:nullptr].length) return false;
            if (i == 2 || std::chrono::steady_clock::now() - start < std::chrono::milliseconds(200)) return true; // else the service was perhaps too late
        }
    };
    // The service with the dictionary starts with the first question. As long as it does not answer every word counts as right, and on a slow computer it
    // first knows only which letters do not go together.
    const auto asleep = [&] { return known(@"qwzxkvj") || known(@"hoouse") || known(@"blemmonade"); };
    for (int i = 0; i < 60 && asleep(); i++) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    for (NSString* const w in [text componentsSeparatedByString:@"\n"])
        if (w.length && !known(w)) {
            fputs(w.UTF8String, out);
            NSArray<NSString*>* const others = [c guessesForWordRange:NSMakeRange(0, w.length) inString:w language:one inSpellDocumentWithTag:0];
            for (NSUInteger i = 0; i < MIN(others.count, 5u); i++) fprintf(out, "\t%s", others[i].UTF8String);
            fputs("\n", out);
        }
    return fflush(out);
}

// Letters of other alphabets that look like Latin ones, in words that have Latin letters or digits, too: H3K9 is no Russian word.
void latin(std::u16string& s) {
    static constexpr std::u16string_view OTHER = u"\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425\u0417\u0430\u0435\u043e\u0440\u0441\u0443\u0445\u0456\u0458\u0455\u0442",
                                       OURS = u"ABEKMHOPCTX3aeopcyxijsm";
    const auto theirs = [](char16_t c) { return c >= 0x400 && c < 0x500; };
    const auto word = [&](char16_t c) { return theirs(c) || (c < 128 && isalnum(c)); };
    if (std::count_if(s.begin(), s.end(), theirs) * 5 > std::ptrdiff_t(s.size())) return; // it is Russian
    for (size_t i = 0, e; i < s.size(); i = e + 1) {
        for (e = i; e < s.size() && word(s[e]); e++) {}
        const auto from = s.begin() + std::ptrdiff_t(i), to = s.begin() + std::ptrdiff_t(e);
        if (std::all_of(from, to, theirs) || std::none_of(from, to, theirs)) continue;
        for (auto c = from; c < to; c++)
            if (const size_t k = OTHER.find(*c); k != OTHER.npos) *c = OURS[k];
    }
}

// A page has a line break wherever its paper ends. Here the lines of a paragraph become one again, and letters that a font has
// joined become two. That is easier to understand for a model, and there is less to read. Lists, tables and programs stay.
NSString* flowing(NSString* page) {
    NSString* const composed = page.precomposedStringWithCanonicalMapping;
    std::u16string s(composed.length, 0), o;
    [composed getCharacters:reinterpret_cast<unichar*>(s.data()) range:NSMakeRange(0, s.size())];
    for (const char16_t c : s) {
        static constexpr std::u16string_view JOINED[] = {u"ff", u"fi", u"fl", u"ffi", u"ffl", u"st", u"st"};
        if (c >= 0xfb00 && c <= 0xfb06)
            o += JOINED[c - 0xfb00];
        else if (c == 0xa0 || c == 0x202f)
            o += u' ';
        else if (c != 0xad || o.empty()) // a hyphen that shows only at the end of a line
            o += c == '\r' || c == 0x2028 || c == 0x2029 ? u'\n' : c;
    }
    latin(o);
    std::vector<std::u16string> line;
    for (size_t i = 0, e; i <= o.size(); i = e + 1) {
        e = std::min(o.find(u'\n', i), o.size());
        std::u16string v = o.substr(i, e - i);
        while (!v.empty() && (v.back() == ' ' || v.back() == '\t')) v.pop_back();
        line.push_back(std::move(v));
    }
    std::vector<size_t> length;
    size_t code = 0;
    for (const auto& v : line) {
        if (v.empty()) continue;
        length.push_back(v.size());
        code += v.back() == ';' || v.back() == '{' || v.back() == '}' || v[0] == '#' || v.rfind(u"//", 0) == 0;
    }
    const auto in = [](std::u16string_view set, char16_t c) { return set.find(c) != set.npos; };
    std::u16string text;
    size_t full = 1000;
    if (length.size() > 4 && code * 10 < length.size()) {
        std::sort(length.begin(), length.end());
        full = std::max<size_t>(30, length[length.size() * 9 / 10] * 6 / 10); // a shorter line ends where it wants to
    }
    size_t from = 0; // where the last line of `text` begins
    for (size_t i = 0; i < line.size(); i++) {
        const std::u16string& v = line[i];
        const size_t before = text.size() - from;
        const auto many = [&](char16_t c) { return std::count(text.begin() + std::ptrdiff_t(from), text.end(), c); };
        if (i && !v.empty() && (before >= full || (full < 1000 && before > 20 && (many('(') > many(')') || many(0xab) > many(0xbb))))) {
            const char16_t last = text.back(), next = v[0];
            const bool small = [NSCharacterSet.lowercaseLetterCharacterSet characterIsMember:next];
            if (last == '-' && small && before > 2) {
                const auto letter = [&](size_t k) { return bool([NSCharacterSet.lowercaseLetterCharacterSet characterIsMember:text[text.size() - k]]); };
                if (letter(2) && letter(3)) text.pop_back(); // a word in two parts. Not S-adenosyl
                text += v;
                continue;
            }
            if (in(u".,;:)]\u00bb\u201d", next)) {
                text += v;
                continue;
            }
            if (small || (in(u"\u00ab\u201c(", next) && !in(u".!?:;", last)) || in(u"\u00ab(", last)) {
                if (!in(u"\u00ab(", last)) text += u' ';
                text += v;
                continue;
            }
        }
        if (i) text += u'\n';
        from = text.size();
        text += v;
    }
    return [NSString stringWithCharacters:reinterpret_cast<const unichar*>(text.data()) length:text.size()];
}

// The lines in reading order. Vision gives them in this order, columns included; an empty line where there is a gap.
NSString* lines(NSArray<VNRecognizedTextObservation*>* all) {
    NSMutableString* const s = [NSMutableString string];
    CGRect before = CGRectNull;
    for (VNRecognizedTextObservation* x in all) {
        NSString* const t = [x topCandidates:1].firstObject.string;
        if (!t.length) continue;
        const CGRect b = x.boundingBox;
        if (!CGRectIsNull(before)) {
            const double middle = CGRectGetMidY(before) - CGRectGetMidY(b), high = MAX(before.size.height, b.size.height);
            if (middle > -.5 * high && middle < .5 * high)
                [s appendString:@"\t"]; // the same line of the page, such as the cells of a table
            else
                [s appendString:middle > 2.2 * high || middle < 0 ? @"\n\n" : @"\n"];
        }
        [s appendString:t];
        before = b;
    }
    return s;
}

// Those of the user first: the first one decides when a text is short.
NSArray<NSString*>* languages(VNRecognizeTextRequest* r) {
    static NSArray<NSString*>* const all = [&] {
        NSArray<NSString*>* const known = [r supportedRecognitionLanguagesAndReturnError:nil];
        NSMutableOrderedSet<NSString*>* const wanted = [NSMutableOrderedSet orderedSet];
        for (NSString* mine in [NSLocale.preferredLanguages arrayByAddingObject:@"en-US"])
            for (NSString* k in known)
                if ([[k substringToIndex:2] isEqualToString:[mine substringToIndex:MIN(2u, mine.length)]]) [wanted addObject:k];
        return wanted.array;
    }();
    return all;
}

// What is written in a picture. about: also codes, and what it shows.
NSString* look(CGImageRef image, bool about) {
    VNImageRequestHandler* const h = [[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
    // Which script is it? The system can find out line by line, but then it takes drawings and formulas for Arabic or Hindi, and what
    // it needs for every script takes a quarter of a minute the first time. So it looks for the languages of the user and English
    // first, and for others only if it finds nothing that it is sure of, and if the pages before had no such text either.
    static std::atomic<int> known{0}; // so many pages with a text in these languages
    static std::atomic<bool> other{false};
    VNRecognizeTextRequest* text = nil;
    NSUInteger sure = 0, unsure = 0; // letters
    for (int any = other; any < 2; any++) {
        VNRecognizeTextRequest* const now = [VNRecognizeTextRequest new];
        now.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        now.usesLanguageCorrection = about; // on scans it finds nothing more, but takes a third of the time and most of the work
        now.recognitionLanguages = languages(now);
        if (@available(macOS 13.0, *)) now.automaticallyDetectsLanguage = any;
        NSError* e = nil;
        for (int i = 0; ![h performRequests:@[ now ] error:&e]; i++) {
            NSLog(@"%@", e);
            if (i == 2) return nil;
            sleep(1);
        }
        NSUInteger better = 0;
        for (VNRecognizedTextObservation* o in now.results) {
            VNRecognizedText* const t = [o topCandidates:1].firstObject;
            if (t.confidence >= .5f)
                better += t.string.length;
            else if (!any)
                unsure += t.string.length;
        }
        if (!text || better > sure) text = now;
        if (any && better > sure && better > 40) other = true;
        sure = std::max(sure, better);
        if (!any && sure > 40) known++;
        if (sure > 10 || (known > 2 && unsure < 40)) break;
        if (!any && !sure && !unsure) { // is there anything written at all?
            VNDetectTextRectanglesRequest* const some = [VNDetectTextRectanglesRequest new];
            if ([h performRequests:@[ some ] error:nil] && !some.results.count) break;
        }
    }
    NSMutableString* const s = [lines(text.results) mutableCopy];
    if (!about) return s;
    VNDetectBarcodesRequest* const codes = [VNDetectBarcodesRequest new];
    VNClassifyImageRequest* const kinds = [VNClassifyImageRequest new];
    [h performRequests:@[ codes ] error:nil];
    for (VNBarcodeObservation* c in codes.results)
        if (c.payloadStringValue.length) [s appendFormat:@"%@[code in the picture: %@]", s.length ? @"\n" : @"", c.payloadStringValue];
    [h performRequests:@[ kinds ] error:nil];
    NSMutableArray<NSString*>* const names = [NSMutableArray array];
    for (VNClassificationObservation* k in kinds.results)
        if (names.count < 8 && k.hasPrecisionRecallCurve && [k hasMinimumRecall:.01f forPrecision:.9f])
            [names addObject:[k.identifier stringByReplacingOccurrencesOfString:@"_" withString:@" "]];
    if (names.count) [s appendFormat:@"%@[the picture seems to show: %@]", s.length ? @"\n\n" : @"", [names componentsJoinedByString:@", "]];
    return s;
}

// The system translates its recognition for the neural engine once for every version of this program, and stores that in the cache.
// It takes half a minute. Two processes that do it at the same time get errors, and what one that ends too early has begun stays
// there, and everything is done again the next time. So one does it, and the others wait. A file says that it has been done.
// Who recognises something waits as well, and holds up who wants to do it until it ends: it may be another version of this program.
NSString* cache;

// Parts that a process has not finished. Those of processes that are gone are removed.
bool unfinished() {
    NSFileManager* const files = NSFileManager.defaultManager;
    NSString* const all = [cache stringByAppendingPathComponent:@"com.apple.e5rt.e5bundlecache"];
    NSDirectoryEnumerator<NSString*>* const e = [files enumeratorAtPath:all];
    bool some = false;
    for (NSString* path in e) {
        if (e.level > 2) [e skipDescendants];
        const NSRange at = [path.lastPathComponent rangeOfString:@".tmp."];
        if (at.location == NSNotFound) continue;
        const pid_t who = [path.lastPathComponent substringFromIndex:NSMaxRange(at)].intValue;
        if (who > 0 && (!kill(who, 0) || errno != ESRCH))
            some = some || who == getpid();
        else
            [files removeItemAtPath:[all stringByAppendingPathComponent:path] error:nil];
    }
    return some;
}

// What a quick look finds: the old way of recognition, without the neural engine.
NSString* glance(CGImageRef image) {
    VNRecognizeTextRequest* const text = [VNRecognizeTextRequest new];
    text.recognitionLevel = VNRequestTextRecognitionLevelFast;
    text.usesLanguageCorrection = NO;
    [[[VNImageRequestHandler alloc] initWithCGImage:image options:@{}] performRequests:@[ text ] error:nil];
    return lines(text.results);
}

bool prepare() {
    char own[PATH_MAX];
    uint32_t room = sizeof own;
    struct stat s;
    if (_NSGetExecutablePath(own, &room) || stat(own, &s)) return false;
    const NSOperatingSystemVersion system = NSProcessInfo.processInfo.operatingSystemVersion;
    NSString* const name = [NSString stringWithFormat:@"ready-%lld-%ld-%ld.%ld.%ld", int64_t(s.st_size), s.st_mtimespec.tv_sec, long(system.majorVersion),
                                                      long(system.minorVersion), long(system.patchVersion)];
    NSString* const done = [cache stringByAppendingPathComponent:name];
    NSFileManager* const files = NSFileManager.defaultManager;
    const int turn = open([cache stringByAppendingPathComponent:@"turn"].fileSystemRepresentation, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    if (turn < 0) return false;
    bool good = !flock(turn, LOCK_SH);
    if (good && ![files fileExistsAtPath:done]) good = !flock(turn, LOCK_EX);
    if (good && ![files fileExistsAtPath:done]) @autoreleasepool {
            unfinished();
            // A whole page with lines of all sizes and lengths: the system prepares other parts for them than for a few words.
            constexpr int WIDE = 1414, HIGH = 2000;
            CGColorSpaceRef const colors = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
            CGContextRef const c = CGBitmapContextCreate(nil, WIDE, HIGH, 8, 0, colors, CGBitmapInfo(kCGImageAlphaNoneSkipFirst) | CGBitmapInfo(kCGBitmapByteOrder32Little));
            CGColorSpaceRelease(colors);
            CGContextSetRGBFillColor(c, 1, 1, 1, 1);
            CGContextFillRect(c, CGRectMake(0, 0, WIDE, HIGH));
            NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithCGContext:c flipped:NO];
            NSString* const words = @"The bridge is 312 metres long, and in 1874 somebody counted 26 lamps on it: 13 on every side. ";
            double y = HIGH - 90;
            for (int i = 0; y > 60; i++) {
                const double size = i == 0 ? 64 : i % 7 == 3 ? 40 : 18 + i % 5 * 3;
                [[words substringToIndex:MIN(words.length, NSUInteger(12 + i * 37 % 85))] drawAtPoint:NSMakePoint(70 + i % 4 * 30, y) withAttributes:@{NSFontAttributeName : [NSFont systemFontOfSize:size]}];
                y -= size * 1.7;
            }
            CGImageRef const image = CGBitmapContextCreateImage(c);
            CGContextRelease(c);
            good = look(image, false).length && look(image, true).length && glance(image).length;
            CGImageRelease(image);
            for (int i = 0; good && i < 300 && unfinished(); i++) usleep(200000); // the system stores some of it later
            for (NSString* old in good ? [files contentsOfDirectoryAtPath:cache error:nil] : @[])
                if ([old hasPrefix:@"ready-"]) [files removeItemAtPath:[cache stringByAppendingPathComponent:old] error:nil];
            const int mark = good ? open(done.fileSystemRepresentation, O_CREAT | O_WRONLY | O_CLOEXEC, 0600) : -1;
            good = mark >= 0;
            if (good) close(mark);
        }
    return !flock(turn, LOCK_SH) && good; // it is open until this process ends
}

// What one of the pictures in a file says. Turned as the camera was held, and not larger than useful.
NSString* seen(CGImageSourceRef source, size_t i, int most) {
    NSDictionary* const how = @{
        (id)kCGImageSourceCreateThumbnailFromImageAlways : @YES,
        (id)kCGImageSourceCreateThumbnailWithTransform : @YES,
        (id)kCGImageSourceThumbnailMaxPixelSize : @(most)
    };
    CGImageRef const image = CGImageSourceCreateThumbnailAtIndex(source, i, (__bridge CFDictionaryRef)how);
    if (!image) return nil;
    NSString* const s = MIN(CGImageGetWidth(image), CGImageGetHeight(image)) < 24 ? @"" : look(image, true); // an icon
    CGImageRelease(image);
    return s;
}

// The picture upright, on white, with the colours of a screen.
int pixels(NSData* data, double most) {
    CGImageSourceRef const source = CGImageSourceCreateWithData((__bridge CFDataRef)data, nil);
    NSDictionary* const about = source ? CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source, 0, nil)) : nil;
    const double wide = [about[(id)kCGImagePropertyPixelWidth] doubleValue], high = [about[(id)kCGImagePropertyPixelHeight] doubleValue];
    if (!(wide >= 1 && high >= 1)) return refuse(@"this file cannot be read");
    const double by = MIN(1, sqrt(most / (wide * high)));
    NSDictionary* const how = @{
        (id)kCGImageSourceCreateThumbnailFromImageAlways : @YES,
        (id)kCGImageSourceCreateThumbnailWithTransform : @YES,
        (id)kCGImageSourceThumbnailMaxPixelSize : @(MAX(1, floor(MAX(wide, high) * by)))
    };
    CGImageRef const image = CGImageSourceCreateThumbnailAtIndex(source, 0, (__bridge CFDictionaryRef)how);
    if (!image) return refuse(@"this picture cannot be read");
    const size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image);
    CGColorSpaceRef const space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef const to = CGBitmapContextCreate(nil, w, h, 8, 4 * w, space, uint32_t(kCGImageAlphaNoneSkipLast) | uint32_t(kCGBitmapByteOrder32Big));
    if (!to) return refuse(@"this picture is too large");
    const CGRect all = CGRectMake(0, 0, double(w), double(h));
    CGContextSetRGBFillColor(to, 1, 1, 1, 1);
    CGContextFillRect(to, all);
    CGContextDrawImage(to, all, image);
    const uint8_t* const v = static_cast<const uint8_t*>(CGBitmapContextGetData(to));
    std::vector<uint8_t> o(3 * w * h);
    for (size_t i = 0; i < w * h; i++)
        for (size_t c = 0; c < 3; c++) o[3 * i + c] = v[4 * i + c];
    fprintf(out, "P6\n%zu %zu\n255\n", w, h);
    return fwrite(o.data(), 1, o.size(), out) == o.size() && !fflush(out) ? 0 : 1;
}

int picture(NSData* data) {
    CGImageSourceRef const source = CGImageSourceCreateWithData((__bridge CFDataRef)data, nil);
    const size_t pages = source ? MIN(CGImageSourceGetCount(source), PAGES) : 0;
    NSString* const type = source ? (__bridge NSString*)CGImageSourceGetType(source) : nil;
    const bool many = [type isEqualToString:@"public.tiff"]; // in other files these are smaller versions, or a film
    if (!pages) return refuse(@"this file cannot be read");
    prepare();
    for (size_t i = 0; i < (many ? pages : 1); i++) @autoreleasepool {
            NSString* const s = seen(source, i, 4000);
            if (!s) return refuse(@"this picture cannot be read");
            say(@{@"page" : @(i + 1), @"pages" : @(many ? pages : 1), @"text" : s, @"seen" : @YES});
        }
    CFRelease(source);
    return 0;
}

// Pictures one behind the other, and before them a line with their sizes. Those of an archive come like this: to start for every one
// of them would take longer than to read it.
int album(NSData* data) {
    const char *const all = static_cast<const char*>(data.bytes), *const end = static_cast<const char*>(memchr(all, '\n', MIN(data.length, 65536u)));
    std::vector<std::pair<size_t, size_t>> part; // where it begins, bytes
    size_t at = end ? size_t(end + 1 - all) : 0;
    for (const char* p = all; end && p < end;) {
        char* next;
        const size_t size = strtoul(p, &next, 10);
        if (next == p || size > data.length - at) return refuse(@"this file cannot be read");
        part.emplace_back(at, size);
        at += size;
        p = next;
    }
    if (part.empty() || at != data.length) return refuse(@"this file cannot be read");
    prepare();
    std::atomic<size_t> next{0};
    std::mutex one;
    std::vector<std::thread> crew;
    while (crew.size() < size_t(CREW))
        crew.emplace_back([&] {
            for (size_t i; (i = next++) < part.size();) @autoreleasepool {
                    NSData* const own = [NSData dataWithBytesNoCopy:const_cast<char*>(all) + part[i].first length:part[i].second freeWhenDone:NO];
                    CGImageSourceRef const source = own.length ? CGImageSourceCreateWithData((__bridge CFDataRef)own, nil) : nil;
                    NSString* const s = source && CGImageSourceGetCount(source) ? seen(source, 0, 2600) : nil;
                    if (source) CFRelease(source);
                    std::lock_guard<std::mutex> g(one);
                    say(@{@"page" : @(i + 1), @"pages" : @(part.size()), @"text" : s ?: @"", @"seen" : @YES});
                }
        });
    for (std::thread& t : crew) t.join();
    return 0;
}

// Letters and digits that are not leftovers of a font without a table of its characters.
NSUInteger useful(NSString* s) {
    NSUInteger n = 0;
    NSCharacterSet* const good = NSCharacterSet.alphanumericCharacterSet;
    for (NSUInteger i = 0; i < s.length; i++) {
        const unichar c = [s characterAtIndex:i];
        n += [good characterIsMember:c] && !(c >= 0xe000 && c <= 0xf8ff);
    }
    return n;
}

// A page as a picture. Every thread has a document of its own. most: about so many pixels, or 0 for what the recognition needs.
CGImageRef drawn(CGPDFDocumentRef d, size_t number, double most = 0) {
    CGPDFPageRef const p = CGPDFDocumentGetPage(d, number);
    if (!p) return nil;
    CGSize box = CGPDFPageGetBoxRect(p, kCGPDFCropBox).size;
    if (CGPDFPageGetRotationAngle(p) % 180) std::swap(box.width, box.height);
    const double scale = most > 0 ? sqrt(most / MAX(1, box.width * box.height)) : SIDE / MAX(1, MAX(box.width, box.height));
    const size_t w = size_t(MAX(1, ceil(box.width * scale))), h = size_t(MAX(1, ceil(box.height * scale)));
    CGColorSpaceRef const colors = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); // the recognition refuses shades of gray
    CGContextRef const c = CGBitmapContextCreate(nil, w, h, 8, 0, colors, CGBitmapInfo(kCGImageAlphaNoneSkipFirst) | CGBitmapInfo(kCGBitmapByteOrder32Little));
    CGColorSpaceRelease(colors);
    if (!c) return nil;
    CGContextSetRGBFillColor(c, 1, 1, 1, 1);
    CGContextFillRect(c, CGRectMake(0, 0, w, h));
    CGContextScaleCTM(c, scale, scale);
    CGContextConcatCTM(c, CGPDFPageGetDrawingTransform(p, kCGPDFCropBox, CGRectMake(0, 0, box.width, box.height), 0, true));
    CGContextDrawPDFPage(c, p);
    CGImageRef const image = CGBitmapContextCreateImage(c);
    CGContextRelease(c);
    return image;
}

// The pages with a text at once, and those that are scans when they have been recognised, several at a time.
int pdf(NSData* data) {
    PDFDocument* const d = [[PDFDocument alloc] initWithData:data];
    if (!d) return refuse(@"this PDF is damaged");
    if (d.isLocked && ![d unlockWithPassword:@""]) return refuse(@"this PDF asks for a password");
    const size_t pages = MIN(d.pageCount, PAGES);
    if (!pages) return refuse(@"this PDF has no pages");
    struct Scan {
        size_t page;
        NSString* little; // what little text it has
    };
    std::mutex lock, voice;
    std::condition_variable change;
    std::deque<Scan> scans;
    bool over = false, looking = false;
    size_t urgent = 0; // so many at the front are waited for
    const auto tell = [&](size_t i, NSString* s, bool seen, bool rough) {
        NSMutableDictionary* const line = [@{@"page" : @(i + 1), @"pages" : @(pages), @"text" : flowing(s), @"seen" : @(seen)} mutableCopy];
        if (rough) line[@"rough"] = @YES;
        std::lock_guard<std::mutex> g(voice);
        say(line);
    };
    const auto book = [&] { // every thread needs its own
        CGDataProviderRef const source = CGDataProviderCreateWithCFData((__bridge CFDataRef)data);
        CGPDFDocumentRef const own = CGPDFDocumentCreateWithProvider(source);
        CGDataProviderRelease(source);
        return own;
    };
    std::once_flag ready;
    const auto recognise = [&] {
        std::call_once(ready, prepare);
        CGPDFDocumentRef const own = book();
        for (;;) {
            std::unique_lock<std::mutex> g(lock);
            change.wait(g, [&] { return (over || !scans.empty()) && (!looking || urgent); });
            if (scans.empty()) break;
            const auto [i, little] = scans.front();
            scans.pop_front();
            if (urgent) urgent--;
            g.unlock();
            @autoreleasepool {
                NSString* t = nil;
                if (CGImageRef const c = own ? drawn(own, i + 1) : nil) {
                    t = look(c, false);
                    CGImageRelease(c);
                }
                const bool better = useful(t ?: @"") > useful(little);
                tell(i, better ? t : little, better, false);
            }
        }
        CGPDFDocumentRelease(own);
    };
    std::vector<std::thread> crew;
    for (size_t i = 0; i < pages; i++) @autoreleasepool {
            NSString* const s = [d pageAtIndex:i].string ?: @"";
            if (useful(s) >= FEW) {
                tell(i, s, false, false);
                continue;
            }
            std::lock_guard<std::mutex> g(lock);
            scans.push_back({i, s});
            if (crew.size() < CREW && crew.size() < scans.size()) crew.emplace_back(recognise);
            change.notify_one();
        }
    std::vector<size_t> many;
    {
        std::lock_guard<std::mutex> g(lock);
        over = true;
        if (scans.size() > MANY)
            for (auto& s : scans) many.push_back(s.page);
        looking = !many.empty();
    }
    change.notify_all();
    std::atomic<size_t> next{0};
    const auto start = std::chrono::steady_clock::now();
    if (!many.empty())
        for (int k = 0; k < LOOKS; k++)
            crew.emplace_back([&] {
                CGPDFDocumentRef const own = book();
                for (size_t i; own && (i = next++) < many.size();) @autoreleasepool {
                        {
                            std::lock_guard<std::mutex> g(lock);
                            if (looking && std::chrono::steady_clock::now() - start > std::chrono::duration<double>(PAUSE)) {
                                looking = false;
                                change.notify_all();
                            }
                            // Is there something better already, or soon?
                            if (std::none_of(scans.begin(), scans.end(), [&](const Scan& s) { return s.page == many[i]; })) continue;
                        }
                        CGImageRef const c = drawn(own, many[i] + 1);
                        tell(many[i], c ? glance(c) : @"", true, true);
                        CGImageRelease(c);
                    }
                CGPDFDocumentRelease(own);
                std::lock_guard<std::mutex> g(lock);
                looking = false;
                change.notify_all();
            });
    // Pages that somebody waits for.
    int bell[2] = {-1, -1};
    std::thread listener;
    if (wishes && !pipe(bell)) listener = std::thread([&] {
        std::string line;
        for (char part[4096];;) {
            pollfd p[2] = {{3, POLLIN, 0}, {bell[0], POLLIN, 0}};
            if (poll(p, 2, -1) < 0 && errno != EINTR) return;
            if (p[1].revents) return;
            if (!p[0].revents) continue;
            const ssize_t n = read(3, part, sizeof part);
            if (n <= 0) return;
            line.append(part, size_t(n));
            for (size_t end; (end = line.find('\n')) != line.npos; line.erase(0, end + 1)) {
                std::vector<size_t> wanted;
                for (const char* s = line.c_str(); s < line.c_str() + end;) {
                    char* rest;
                    const unsigned long page = strtoul(s, &rest, 10);
                    if (rest == s) break;
                    wanted.push_back(page);
                    s = rest;
                }
                std::lock_guard<std::mutex> g(lock);
                urgent = size_t(std::stable_partition(scans.begin(), scans.end(), [&](const Scan& s) { return std::find(wanted.begin(), wanted.end(), s.page + 1) != wanted.end(); }) - scans.begin());
                change.notify_all();
            }
        }
    });
    for (auto& t : crew) t.join();
    if (listener.joinable()) {
        close(bell[1]);
        listener.join();
    }
    return 0;
}

// One page of a PDF as a picture (JPEG), for a model that sees.
int sheet(NSData* data, size_t number) {
    CGDataProviderRef const source = CGDataProviderCreateWithCFData((__bridge CFDataRef)data);
    CGPDFDocumentRef const d = CGPDFDocumentCreateWithProvider(source);
    if (!d) return refuse(@"this PDF is damaged");
    if (!CGPDFDocumentIsUnlocked(d)) return refuse(@"this PDF asks for a password");
    CGImageRef const image = drawn(d, number, 1.6e6);
    if (!image) return refuse(@"this PDF has no such page");
    NSMutableData* const to = [NSMutableData data];
    CGImageDestinationRef const file = CGImageDestinationCreateWithData((__bridge CFMutableDataRef)to, CFSTR("public.jpeg"), 1, nil);
    CGImageDestinationAddImage(file, image, (__bridge CFDictionaryRef)@{(id)kCGImageDestinationLossyCompressionQuality : @.85});
    return CGImageDestinationFinalize(file) && fwrite(to.bytes, 1, to.length, out) == to.length && !fflush(out) ? 0 : 1;
}

int office(NSData* data, NSString* ending) {
    NSDictionary<NSString*, NSAttributedStringDocumentType>* const kinds = @{
        @"rtf" : NSRTFTextDocumentType,
        @"doc" : NSDocFormatTextDocumentType,
        @"docx" : NSOfficeOpenXMLTextDocumentType,
        @"odt" : NSOpenDocumentTextDocumentType,
        @"xml" : NSWordMLTextDocumentType
    };
    NSError* e = nil;
    NSAttributedString* const s = [[NSAttributedString alloc] initWithData:data
                                                                   options:@{NSDocumentTypeDocumentOption : kinds[ending]}
                                                        documentAttributes:nil
                                                                     error:&e];
    if (!s) return refuse(@"this document cannot be opened");
    NSString* const plain = [s.string stringByReplacingOccurrencesOfString:@"\uFFFC" withString:@""]; // pictures
    say(@{@"page" : @1, @"pages" : @1, @"text" : plain, @"seen" : @NO});
    return 0;
}
// The files in an archive, one line for each. The page opens the common kinds itself, see src/page.inc. This process has no way to
// the network and writes nowhere, so a damaged archive can do no harm.
int unpack(NSData* data, NSString* name) {
    constexpr int64_t MOST = 100 << 20, ALL = 400 << 20; // bytes of one file, and of all of them. Of larger ones only the name is said
    constexpr int RAW = 0x90000;
    archive* const a = archive_read_new();
    for (const auto f : {archive_read_support_filter_gzip, archive_read_support_filter_bzip2, archive_read_support_filter_xz, archive_read_support_filter_lzma,
                         archive_read_support_filter_zstd, archive_read_support_filter_lz4, archive_read_support_format_zip, archive_read_support_format_7zip,
                         archive_read_support_format_rar, archive_read_support_format_rar5, archive_read_support_format_tar, archive_read_support_format_cab,
                         archive_read_support_format_raw}) // a single file that is only compressed
        if (f) f(a);
    if (archive_read_open_memory(a, data.bytes, data.length)) return refuse(@"this archive cannot be opened");
    int64_t all = 0;
    int count = 0;
    bool bad = false;
    for (archive_entry* e; !bad && count < 20000;) @autoreleasepool {
            const int r = archive_read_next_header(a, &e);
            if (r == 1) break;           // the end
            if (r < -20) bad = true;     // damaged
            if (bad || archive_entry_filetype(e) != S_IFREG) continue;
            const char* const path = archive_entry_pathname_utf8(e) ?: archive_entry_pathname(e);
            NSString* const called = archive_format(a) == RAW ? name.stringByDeletingPathExtension : path ? @(path) : nil;
            int64_t size = archive_entry_size_is_set(e) ? archive_entry_size(e) : 0;
            NSMutableData* const content = [NSMutableData data];
            bool whole = size <= MOST && all + size <= ALL;
            static char block[1 << 16];
            while (whole) {
                const ssize_t n = archive_read_data(a, block, sizeof block);
                if (n <= 0) {
                    whole = !n;
                    break;
                }
                [content appendBytes:block length:size_t(n)];
                whole = int64_t(content.length) <= MOST && all + int64_t(content.length) <= ALL;
            }
            if (whole) size = int64_t(content.length), all += size;
            if (!called.length) continue;
            count++;
            NSMutableDictionary* const line = [@{@"name" : called, @"size" : @(size)} mutableCopy];
            if (whole) line[@"bytes"] = [content base64EncodedStringWithOptions:0];
            say(line);
        }
    archive_read_free(a);
    return count ? 0 : refuse(@"this archive cannot be opened");
}
} // namespace

int main(int n, char** v) {
    @autoreleasepool {
        const bool page = n == 3 && !strcmp(v[1], "--page"), dots = n == 3 && !strcmp(v[1], "--pixels"), words = n == 3 && !strcmp(v[1], "--words");
        if (n != 2 && !words && !((page || dots) && atof(v[2]) >= 1)) {
            fputs("zerodram-reader NAME < FILE\n", stderr);
            return 2;
        }
        struct stat three;
        wishes = !fstat(3, &three) && S_ISFIFO(three.st_mode);
        const int own = dup(1);
        if (own < 0 || dup2(2, 1) < 0 || !(out = fdopen(own, "w"))) return 1;
        // The recognition asks for the working folder. It might be one that macOS lets a program open only with the user's
        // permission (the desktop, the documents), and this one needs none of them.
        chdir("/");
        // A file may come from anywhere: this process cannot use the network, and does not live long. It can write only to
        // its own caches, where the system puts the text recognition when it has prepared it for this computer. One of them is for
        // Metal, which would compile some 250 functions again for every document. This name gives the process its own folder there.
        if (_set_user_dir_suffix) _set_user_dir_suffix("zerodram-reader");
        char metal[PATH_MAX] = "", there[PATH_MAX];
        confstr(_CS_DARWIN_USER_CACHE_DIR, metal, sizeof metal);
        const bool apart = strstr(metal, "/zerodram-reader") && realpath(metal, there);
        char* problem = nullptr;
        cache = [NSHomeDirectory() stringByAppendingPathComponent:@"Library/Caches/zerodram-reader"];
        [NSFileManager.defaultManager createDirectoryAtPath:cache withIntermediateDirectories:YES attributes:nil error:nil];
        char real[PATH_MAX];
        const char* const more[] = {"CACHE", realpath(cache.fileSystemRepresentation, real) ? real : "/dev/null", "METAL", apart ? there : "/dev/null", nullptr};
        if (sandbox_init_with_parameters)
            sandbox_init_with_parameters("(version 1)(allow default)(deny network*)(deny file-write*)"
                                         "(allow file-write* (subpath (param \"CACHE\")) (subpath (param \"METAL\")))", 0, more, &problem);
        const rlimit seconds{1800, 1800};
        setrlimit(RLIMIT_CPU, &seconds);
        if (!strcmp(v[1], "--ready")) return prepare() ? 0 : 1; // before somebody has to wait for it
        struct stat s;
        if (fstat(0, &s) || !S_ISREG(s.st_mode) || s.st_size <= 0) return refuse(@"the file is empty");
        void* const p = mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_PRIVATE, 0, 0);
        if (p == MAP_FAILED) return refuse(@"the file cannot be read");
        NSData* const data = [NSData dataWithBytesNoCopy:p length:size_t(s.st_size) freeWhenDone:NO];
        if (words) return unknown(data, @(v[2]) ?: @"");
        if (dots) return pixels(data, atof(v[2]));
        if (page) return sheet(data, size_t(MIN(1e6, atof(v[2]))));
        NSString* const ending = (@(v[1]) ?: @"").pathExtension.lowercaseString;
        const auto begins = [&](const char* with) { return size_t(s.st_size) >= strlen(with) && !memcmp(p, with, strlen(with)); };
        if (begins("%PDF") || [ending isEqualToString:@"pdf"]) return pdf(data);
        for (const char* const x : {"Rar!\x1a\x07", "7z\xbc\xaf\x27\x1c", "\xfd" "7zXZ", "BZh", "\x28\xb5\x2f\xfd", "\x04\x22\x4d\x18", "MSCF", "PK\x03\x04", "\x1f\x8b"})
            if (begins(x) && ![ending isEqualToString:@"docx"] && ![ending isEqualToString:@"odt"]) return unpack(data, @(v[1]) ?: @"");
        if ([@[ @"rtf", @"doc", @"docx", @"odt" ] containsObject:ending]) return office(data, ending);
        if ([ending isEqualToString:@"pictures"]) return album(data);
        return picture(data);
    }
}
