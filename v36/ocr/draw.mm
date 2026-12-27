#import <AppKit/AppKit.h>
int main(int, char** v) { @autoreleasepool {
    NSData* data = [NSData dataWithContentsOfFile:@(v[1])];
    CGDataProviderRef s = CGDataProviderCreateWithCFData((__bridge CFDataRef)data);
    CGPDFDocumentRef d = CGPDFDocumentCreateWithProvider(s);
    CGPDFPageRef p = CGPDFDocumentGetPage(d, 3);
    CGRect b = CGPDFPageGetBoxRect(p, kCGPDFCropBox);
    printf("pages %zu page %p box %g %g %g %g encrypted %d unlocked %d\n", CGPDFDocumentGetNumberOfPages(d), p, b.origin.x, b.origin.y, b.size.width, b.size.height, CGPDFDocumentIsEncrypted(d), CGPDFDocumentIsUnlocked(d));
    double scale = 1000 / MAX(b.size.width, b.size.height);
    size_t w = ceil(b.size.width * scale), h = ceil(b.size.height * scale);
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    CGContextRef c = CGBitmapContextCreate(nil, w, h, 8, 0, gray, kCGImageAlphaNone);
    CGContextSetGrayFillColor(c, 1, 1); CGContextFillRect(c, CGRectMake(0, 0, w, h));
    CGContextScaleCTM(c, scale, scale);
    CGContextConcatCTM(c, CGPDFPageGetDrawingTransform(p, kCGPDFCropBox, CGRectMake(0, 0, b.size.width, b.size.height), 0, true));
    CGContextDrawPDFPage(c, p);
    CGImageRef i = CGBitmapContextCreateImage(c);
    NSBitmapImageRep* r = [[NSBitmapImageRep alloc] initWithCGImage:i];
    [[r representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:@(v[2]) atomically:YES];
} }
