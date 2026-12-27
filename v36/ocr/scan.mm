// scan IN.pdf OUT.pdf [dots per inch]: a PDF of pictures only, as from a scanner
#import <AppKit/AppKit.h>
#import <PDFKit/PDFKit.h>
int main(int n, char** v) { @autoreleasepool {
    PDFDocument* const d = [[PDFDocument alloc] initWithURL:[NSURL fileURLWithPath:@(v[1])]]; PDFDocument* const o = [PDFDocument new];
    const double scale = (n > 3 ? atof(v[3]) : 200) / 72;
    for (NSUInteger i = 0; i < d.pageCount; i++) @autoreleasepool {
        PDFPage* const p = [d pageAtIndex:i]; const CGRect box = [p boundsForBox:kPDFDisplayBoxCropBox];
        const size_t w = size_t(box.size.width * scale), h = size_t(box.size.height * scale);
        CGColorSpaceRef const c = CGColorSpaceCreateDeviceRGB(); CGContextRef const x = CGBitmapContextCreate(nil, w, h, 8, 0, c, kCGImageAlphaNoneSkipLast);
        CGContextSetRGBFillColor(x, 1, 1, 1, 1); CGContextFillRect(x, CGRectMake(0, 0, w, h)); CGContextScaleCTM(x, scale, scale); [p drawWithBox:kPDFDisplayBoxCropBox toContext:x];
        CGImageRef const im = CGBitmapContextCreateImage(x); NSBitmapImageRep* const r = [[NSBitmapImageRep alloc] initWithCGImage:im];
        NSData* const j = [r representationUsingType:NSBitmapImageFileTypeJPEG properties:@{NSImageCompressionFactor : @.75}]; NSImage* const s = [[NSImage alloc] initWithData:j]; s.size = NSMakeSize(box.size.width, box.size.height);
        [o insertPage:[[PDFPage alloc] initWithImage:s] atIndex:o.pageCount]; CGImageRelease(im); CGContextRelease(x); CGColorSpaceRelease(c);
    }
    [o writeToURL:[NSURL fileURLWithPath:@(v[2])]]; printf("%lu pages\n", (unsigned long)o.pageCount); } }
