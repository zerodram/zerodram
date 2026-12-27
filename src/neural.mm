// See neural.hpp. The programs are written here in the language of Core ML (specification 9), and the system compiles them.
#include "neural.hpp"
#import <CoreML/CoreML.h>
#import <CoreVideo/CoreVideo.h>
#import <Foundation/Foundation.h>
#include <array>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace {
using zd::Neural;

// ---------------------------------------------------------------------------------------------- protocol buffers
std::string varint(uint64_t n) {
    std::string o;
    for (; n > 127; n >>= 7) o += char(n | 128);
    return o + char(n);
}
std::string number(int field, uint64_t n) { return varint(uint64_t(field) << 3) + varint(n); }
std::string part(int field, const std::string& b) { return varint(uint64_t(field) << 3 | 2) + varint(b.size()) + b; }
std::string item(int field, const std::string& key, const std::string& value) { return part(field, part(1, key) + part(2, value)); }

// ---------------------------------------------------------------------------------------------- the program
using Shape = std::array<int, 3>; // products at once, rows, columns
enum Type { BOOL = 1, STRING = 2, HALF = 10 };

std::string tensor(Type t, const std::vector<int>& shape) {
    std::string o = number(1, t) + number(2, shape.size());
    for (int n : shape) o += part(3, part(1, number(1, uint64_t(n))));
    return part(1, o);
}
std::string halves(Shape s) { return part(2, tensor(HALF, {1, s[0], s[1], s[2]})); }
// A constant with one value.
std::string constant(Type t, int field, const std::string& value) { return part(2, tensor(t, {})) + part(3, part(1, part(field, part(1, value)))); }

// y = x w, for some products at once.
std::string write(Shape x, Shape w, Shape y) {
    const auto feature = [](const char* name, Shape s) {
        return part(1, name) + part(3, part(5, part(1, varint(1) + varint(uint64_t(s[0])) + varint(uint64_t(s[1])) + varint(uint64_t(s[2]))) + number(2, 65552)));
    };
    const auto name = [](const char* n) { return item(5, "name", constant(STRING, 4, n)); };
    const auto input = [](const char* key, const char* from) { return item(2, key, part(1, part(1, from))); };
    const std::string no = part(3, part(1, "const") + part(3, part(1, "no") + part(2, tensor(BOOL, {}))) + name("no") + item(5, "val", constant(BOOL, 3, varint(0)))),
                      product = part(3, part(1, "matmul") + input("x", "x") + input("y", "w") + input("transpose_x", "no") + input("transpose_y", "no") +
                                            part(3, part(1, "y") + halves(y)) + name("y")),
                      about = part(1, feature("x", x)) + part(1, feature("w", w)) + part(10, feature("y", y)),
                      function = part(1, part(1, "x") + halves(x)) + part(1, part(1, "w") + halves(w)) + part(2, "CoreML8") +
                                 item(3, "CoreML8", part(2, "y") + no + product);
    return number(1, 9) + part(2, about) + part(502, number(1, 1) + item(2, "main", function));
}

// ---------------------------------------------------------------------------------------------- the engine
struct Room {
    CVPixelBufferRef buffer;
    std::map<int, MLMultiArray*> view; // for so many products at once
};

class API_AVAILABLE(macos(15.0)) Engine : public Neural {
public:
    ~Engine() override {
        for (Room* r : rooms) free(r);
    }

    const char* sheet(int rows, int columns, Sheet& o) override {
        @autoreleasepool {
            CVPixelBufferRef b = nullptr;
            CVPixelBufferCreate(nullptr, size_t(columns), size_t(rows), kCVPixelFormatType_OneComponent16Half,
                                (__bridge CFDictionaryRef) @{(id)kCVPixelBufferIOSurfacePropertiesKey : @{}}, &b);
            if (!b) return "no memory for the neural engine";
            if (CVPixelBufferLockBaseAddress(b, 0)) return "no memory for the neural engine";
            Room* const r = new Room{b, {}};
            {
                std::lock_guard<std::mutex> g(lock);
                rooms.insert(r);
            }
            o = {CVPixelBufferGetBaseAddress(b), CVPixelBufferGetBytesPerRow(b) / 2, rows, columns, r};
            return nullptr;
        }
    }

    void forget(Sheet& o) override {
        Room* const r = static_cast<Room*>(o.own);
        o = {};
        if (!r) return;
        {
            std::lock_guard<std::mutex> g(lock);
            rooms.erase(r);
        }
        free(r);
    }

    const char* product(const Sheet& x, const Sheet& w, const Sheet& y, int parts) override {
        @autoreleasepool {
            MLModel* const m = program({x.rows, x.columns, w.columns, parts});
            if (!m) return "the neural engine cannot compute this";
            Room* const all[] = {static_cast<Room*>(x.own), static_cast<Room*>(w.own), static_cast<Room*>(y.own)};
            NSDictionary* const in = @{@"x" : view(x, parts), @"w" : view(w, parts)};
            MLMultiArray* const back = view(y, parts);
            for (Room* r : all) CVPixelBufferUnlockBaseAddress(r->buffer, 0);
            NSError* e = nil;
            MLPredictionOptions* const o = [MLPredictionOptions new];
            o.outputBackings = @{@"y" : back};
            const id<MLFeatureProvider> f = [[MLDictionaryFeatureProvider alloc] initWithDictionary:in error:&e],
                                        got = f ? [m predictionFromFeatures:f options:o error:&e] : nil;
            const bool good = got && [got featureValueForName:@"y"].multiArrayValue == back;
            for (Room* r : all) CVPixelBufferLockBaseAddress(r->buffer, 0);
            return good ? nullptr : "the neural engine failed";
        }
    }

    void rest() override {
        @autoreleasepool {
            std::lock_guard<std::mutex> g(lock);
            programs.clear();
        }
    }

private:
    using Key = std::array<int, 4>; // rows, inputs and columns, parts

    static void free(Room* r) {
        CVPixelBufferUnlockBaseAddress(r->buffer, 0);
        CVPixelBufferRelease(r->buffer);
        delete r;
    }

    MLMultiArray* view(const Sheet& s, int parts) {
        Room* const r = static_cast<Room*>(s.own);
        std::lock_guard<std::mutex> g(lock);
        MLMultiArray* __strong& a = r->view[parts];
        if (!a) a = [[MLMultiArray alloc] initWithPixelBuffer:r->buffer shape:@[ @1, @(parts), @(s.rows / parts), @(s.columns) ]];
        return a;
    }

    MLModel* program(const Key& k) {
        std::lock_guard<std::mutex> g(lock);
        const auto i = programs.find(k);
        if (i != programs.end()) return i->second;
        const auto [rows, inputs, columns, parts] = k;
        const std::string text = write({parts, rows / parts, inputs}, {parts, inputs, columns}, {parts, rows / parts, columns});
        NSError* e = nil;
        MLModelAsset* const asset = [MLModelAsset modelAssetWithSpecificationData:[NSData dataWithBytes:text.data() length:text.size()] error:&e];
        MLModelConfiguration* const c = [MLModelConfiguration new];
        c.computeUnits = MLComputeUnitsCPUAndNeuralEngine;
        __block MLModel* model = nil;
        __block bool there = false;
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        if (asset) {
            [MLModel loadModelAsset:asset configuration:c completionHandler:^(MLModel* m, NSError*) {
                model = m;
                dispatch_semaphore_signal(done);
            }];
            dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
        }
        // The system decides who computes it. The processor would be less exact, and slower than the engine's own code.
        if (model) {
            [MLComputePlan loadModelAsset:asset configuration:c completionHandler:^(MLComputePlan* plan, NSError*) {
                there = plan;
                for (MLModelStructureProgramOperation* o in plan.modelStructure.program.functions[@"main"].block.operations) {
                    MLComputePlanDeviceUsage* const u = [plan computeDeviceUsageForMLProgramOperation:o];
                    if (u && ![o.operatorName containsString:@"const"] && ![u.preferredComputeDevice isKindOfClass:MLNeuralEngineComputeDevice.class]) there = false;
                }
                dispatch_semaphore_signal(done);
            }];
            dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
        }
        return programs[k] = there ? model : nil;
    }

    std::mutex lock;
    std::map<Key, MLModel*> programs;
    std::set<Room*> rooms;
};
} // namespace

extern "C" __attribute__((visibility("default"))) zd::Neural* zd_neural() {
    @autoreleasepool {
        if (@available(macOS 15.0, *)) {
            for (id<MLComputeDeviceProtocol> d in MLAllComputeDevices())
                if ([d isKindOfClass:MLNeuralEngineComputeDevice.class]) return new Engine;
        }
        return nullptr;
    }
}
