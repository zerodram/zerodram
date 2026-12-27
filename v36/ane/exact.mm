#import <CoreML/CoreML.h>
#import <CoreVideo/CoreVideo.h>
#import <Foundation/Foundation.h>
#include <cstdio>
#include <vector>
// PACKAGE X.bin W.bin Y.bin: half precision numbers, row by row
int main(int n, char** v) {
    @autoreleasepool {
        NSError* e = nil;
        NSURL* c = [MLModel compileModelAtURL:[NSURL fileURLWithPath:@(v[1])] error:&e];
        MLModelConfiguration* k = [MLModelConfiguration new];
        k.computeUnits = MLComputeUnits(n > 5 ? atoi(v[5]) : 3);
        MLModel* m = [MLModel modelWithContentsOfURL:c configuration:k error:&e];
        if (!m) { printf("%s\n", e.description.UTF8String); return 1; }
        const auto room = [](NSArray<NSNumber*>* s) {
            CVPixelBufferRef b = nullptr;
            CVPixelBufferCreate(nullptr, s[3].unsignedLongValue, s[1].unsignedLongValue * s[2].unsignedLongValue, kCVPixelFormatType_OneComponent16Half, (__bridge CFDictionaryRef)@{(id)kCVPixelBufferIOSurfacePropertiesKey : @{}}, &b);
            return b;
        };
        const auto copy = [](CVPixelBufferRef b, const char* name, bool out) {
            CVPixelBufferLockBaseAddress(b, 0);
            const size_t w = CVPixelBufferGetWidth(b) * 2, h = CVPixelBufferGetHeight(b), s = CVPixelBufferGetBytesPerRow(b);
            char* p = (char*)CVPixelBufferGetBaseAddress(b);
            FILE* f = fopen(name, out ? "wb" : "rb");
            for (size_t i = 0; i < h; i++) out ? fwrite(p + i * s, 1, w, f) : fread(p + i * s, 1, w, f);
            fclose(f);
            CVPixelBufferUnlockBaseAddress(b, 0);
        };
        NSArray *a = m.modelDescription.inputDescriptionsByName[@"x"].multiArrayConstraint.shape, *w = m.modelDescription.inputDescriptionsByName[@"w"].multiArrayConstraint.shape,
                *y = m.modelDescription.outputDescriptionsByName[@"y"].multiArrayConstraint.shape;
        CVPixelBufferRef p = room(a), q = room(w), r = room(y);
        copy(p, v[2], false);
        copy(q, v[3], false);
        MLPredictionOptions* o = [MLPredictionOptions new];
        o.outputBackings = @{@"y" : [[MLMultiArray alloc] initWithPixelBuffer:r shape:y]};
        id f = [[MLDictionaryFeatureProvider alloc] initWithDictionary:@{@"x" : [[MLMultiArray alloc] initWithPixelBuffer:p shape:a], @"w" : [[MLMultiArray alloc] initWithPixelBuffer:q shape:w]} error:&e];
        if (![m predictionFromFeatures:f options:o error:&e]) { printf("%s\n", e.description.UTF8String); return 1; }
        copy(r, v[4], true);
    }
}
