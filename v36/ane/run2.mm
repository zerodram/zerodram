#import <CoreML/CoreML.h>
#import <CoreVideo/CoreVideo.h>
#import <Foundation/Foundation.h>
#include <chrono>
#include <cstdio>
#include <vector>
static double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static MLMultiArray* room(NSArray<NSNumber*>* shape) { // [1, C, 1, rows] in a surface that the engine reads without a copy
    CVPixelBufferRef b = nullptr;
    const size_t w = shape[3].unsignedLongValue, h = shape[1].unsignedLongValue * shape[2].unsignedLongValue;
    CVPixelBufferCreate(nullptr, w, h, kCVPixelFormatType_OneComponent16Half, (__bridge CFDictionaryRef)@{(id)kCVPixelBufferIOSurfacePropertiesKey : @{}}, &b);
    NSError* e = nil;
    MLMultiArray* a = [[MLMultiArray alloc] initWithPixelBuffer:b shape:shape];
    if (!a) printf("no array %s\n", e.description.UTF8String);
    return a;
}
int main(int n, char** v) { // PACKAGE UNITS SECONDS
    @autoreleasepool {
        NSError* e = nil;
        double t = now();
        NSURL* c = [MLModel compileModelAtURL:[NSURL fileURLWithPath:@(v[1])] error:&e];
        if (!c) { printf("compile: %s\n", e.description.UTF8String); return 1; }
        printf("compiled %.2f s\n", now() - t);
        MLModelConfiguration* k = [MLModelConfiguration new];
        k.computeUnits = MLComputeUnits(atoi(v[2])); // 0 CPU, 1 CPU and GPU, 2 all, 3 CPU and neural engine
        t = now();
        MLModel* m = [MLModel modelWithContentsOfURL:c configuration:k error:&e];
        if (!m) { printf("load: %s\n", e.description.UTF8String); return 1; }
        printf("loaded %.2f s\n", now() - t);
        __block int done = 0;
        [MLComputePlan loadContentsOfURL:c configuration:k completionHandler:^(MLComputePlan* p, NSError*) {
            for (MLModelStructureProgramOperation* o in p.modelStructure.program.functions[@"main"].block.operations) {
                MLComputePlanDeviceUsage* u = [p computeDeviceUsageForMLProgramOperation:o];
                if (u && ![o.operatorName containsString:@"const"]) printf("%s on %s\n", o.operatorName.UTF8String, NSStringFromClass([u.preferredComputeDevice class]).UTF8String);
            }
            fflush(stdout);
            done = 1;
        }];
        while (!done) usleep(10000);
        NSMutableDictionary* in = [NSMutableDictionary new], *back = [NSMutableDictionary new];
        for (NSString* s in m.modelDescription.inputDescriptionsByName) {
            MLMultiArray* a = room(m.modelDescription.inputDescriptionsByName[s].multiArrayConstraint.shape);
            [a getMutableBytesWithHandler:^(void* p, NSInteger size, NSArray* strides) {
                for (NSInteger i = 0; i < size / 2; i++) ((__fp16*)p)[i] = __fp16((i * 2654435761u % 2001) / 1000. - 1);
            }];
            in[s] = a;
        }
        double macs = atof(v[4]);
        for (NSString* s in m.modelDescription.outputDescriptionsByName) back[s] = room(m.modelDescription.outputDescriptionsByName[s].multiArrayConstraint.shape);
        MLDictionaryFeatureProvider* f = [[MLDictionaryFeatureProvider alloc] initWithDictionary:in error:&e];
        MLPredictionOptions* o = [MLPredictionOptions new];
        o.outputBackings = back;
        for (int i = 0; i < 2; i++) if (![m predictionFromFeatures:f options:o error:&e]) { printf("run: %s\n", e.description.UTF8String); return 1; }
        t = now();
        int count = 0;
        while (now() - t < atof(v[3])) {
            @autoreleasepool { [m predictionFromFeatures:f options:o error:&e]; }
            count++;
        }
        t = (now() - t) / count;
        printf("%.3f ms each, %.2f TMAC/s\n", t * 1e3, macs / t / 1e3);
        [NSFileManager.defaultManager removeItemAtURL:c error:nil];
    }
}
