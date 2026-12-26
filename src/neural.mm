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

// ---------------------------------------------------------------------------------------------- programs
using Shape = std::array<int, 3>; // products at once, rows, columns
enum Type { BOOL = 1, STRING = 2, HALF = 10, INT = 23 };

std::string tensor(Type t, const std::vector<int>& shape) {
    std::string o = number(1, t) + number(2, shape.size());
    for (int n : shape) o += part(3, part(1, number(1, uint64_t(n))));
    return part(1, o);
}

class Program {
public:
    std::string constant(Type t, const std::vector<int>& shape, int field, const std::string& values) {
        return add("const", "", t, shape, item(5, "val", part(2, tensor(t, shape)) + part(3, part(1, part(field, part(1, values))))));
    }
    std::string ints(const std::vector<int>& v) {
        std::string o;
        for (int i : v) o += varint(uint64_t(i));
        return constant(INT, {int(v.size())}, 2, o);
    }
    std::string half(float v) {
        const __fp16 h = __fp16(v);
        return constant(HALF, {1, 1, 1, 1}, 7, std::string(reinterpret_cast<const char*>(&h), 2));
    }
    std::string no() { return constant(BOOL, {}, 3, varint(0)); }

    std::string call(const char* kind, const std::vector<std::pair<const char*, std::string>>& in, Shape s, const char* name = nullptr) {
        std::string o;
        for (const auto& [k, v] : in) o += item(2, k, part(1, part(1, v)));
        return add(kind, o, HALF, {1, s[0], s[1], s[2]}, "", name);
    }
    std::string product(const std::string& x, const std::string& w, Shape s, const char* name = nullptr) {
        const std::string f = no();
        return call("matmul", {{"x", x}, {"y", w}, {"transpose_x", f}, {"transpose_y", f}}, s, name);
    }

    // The whole model.
    std::string model(const std::vector<std::pair<const char*, Shape>>& in, Shape out) const {
        const auto shape = [](Shape s) { return std::vector<int>{1, s[0], s[1], s[2]}; };
        const auto feature = [&](const char* name, Shape s) {
            std::string o;
            for (int n : shape(s)) o += varint(uint64_t(n));
            return part(1, name) + part(3, part(5, part(1, o) + number(2, 65552)));
        };
        std::string about, function;
        for (const auto& [name, s] : in) {
            about += part(1, feature(name, s));
            function += part(1, part(1, name) + part(2, tensor(HALF, shape(s))));
        }
        about += part(10, feature("y", out));
        function += part(2, "CoreML8") + item(3, "CoreML8", part(2, "y") + code);
        return number(1, 9) + part(2, about) + part(502, number(1, 1) + item(2, "main", function));
    }

private:
    std::string add(const char* kind, const std::string& in, Type t, const std::vector<int>& shape, const std::string& more, const char* name = nullptr) {
        const std::string n = name ? name : "v" + std::to_string(count++),
                          label = part(2, tensor(STRING, {})) + part(3, part(1, part(4, part(1, n))));
        code += part(3, part(1, kind) + in + part(3, part(1, n) + part(2, tensor(t, shape))) + item(5, "name", label) + more);
        return n;
    }
    std::string code;
    int count = 0;
};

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
        return run({0, x.rows, x.columns, w.columns, parts}, {{"x", &x}, {"w", &w}}, y);
    }

    const char* expert(const Sheet& x, const Sheet& w, const Sheet& r, const Sheet& s, const Sheet& b, const Sheet& m, const Sheet& v,
                       const Sheet& y) override {
        return run({1, x.rows, x.columns, w.columns, 1}, {{"x", &x}, {"w", &w}, {"r", &r}, {"s", &s}, {"b", &b}, {"m", &m}, {"v", &v}}, y);
    }

private:
    using Key = std::array<int, 5>;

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

    MLModel* program(const Key& k, const std::vector<std::pair<const char*, const Sheet*>>& in, const Sheet& y) {
        std::lock_guard<std::mutex> g(lock);
        const auto i = programs.find(k);
        if (i != programs.end()) return i->second;
        Program p;
        const int rows = k[1], units = k[3] / 2, parts = k[4];
        if (!k[0])
            p.product("x", "w", {parts, rows / parts, k[3]}, "y");
        else {
            const Shape both{1, rows, k[3]}, one{1, rows, units};
            const std::string size = p.ints({1, 1, rows, units}),
                              q = p.call("mul", {{"x", p.call("mul", {{"x", p.product("x", "w", both)}, {"y", "r"}}, both)}, {"y", "s"}}, both),
                              t = p.call("add", {{"x", q}, {"y", "b"}}, both),
                              gate = p.call("slice_by_size", {{"x", t}, {"begin", p.ints({0, 0, 0, 0})}, {"size", size}}, one),
                              up = p.call("slice_by_size", {{"x", t}, {"begin", p.ints({0, 0, 0, units})}, {"size", size}}, one),
                              // silu(g) = g/2 (1 + tanh(g/2)): the engine's own functions for it are three times less exact.
                              half = p.call("mul", {{"x", gate}, {"y", p.half(.5f)}}, one),
                              open = p.call("add", {{"x", p.call("tanh", {{"x", half}}, one)}, {"y", p.half(1)}}, one),
                              h = p.call("mul", {{"x", p.call("mul", {{"x", half}, {"y", open}}, one)}, {"y", up}}, one);
            p.product(p.call("sub", {{"x", h}, {"y", "m"}}, one), "v", {1, rows, y.columns}, "y");
        }
        std::vector<std::pair<const char*, Shape>> shapes;
        for (const auto& [name, s] : in) shapes.push_back({name, {parts, s->rows / parts, s->columns}});
        const std::string text = p.model(shapes, {parts, y.rows / parts, y.columns});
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

    const char* run(const Key& k, const std::vector<std::pair<const char*, const Sheet*>>& in, const Sheet& y) {
        @autoreleasepool {
            MLModel* const m = program(k, in, y);
            if (!m) return "the neural engine cannot compute this";
            NSMutableDictionary* const d = [NSMutableDictionary new];
            for (const auto& [name, s] : in) {
                CVPixelBufferUnlockBaseAddress(static_cast<Room*>(s->own)->buffer, 0);
                d[@(name)] = view(*s, k[4]);
            }
            Room* const to = static_cast<Room*>(y.own);
            MLMultiArray* const back = view(y, k[4]);
            CVPixelBufferUnlockBaseAddress(to->buffer, 0);
            NSError* e = nil;
            MLPredictionOptions* const o = [MLPredictionOptions new];
            o.outputBackings = @{@"y" : back};
            const id<MLFeatureProvider> f = [[MLDictionaryFeatureProvider alloc] initWithDictionary:d error:&e],
                                        got = f ? [m predictionFromFeatures:f options:o error:&e] : nil;
            const bool good = got && [got featureValueForName:@"y"].multiArrayValue == back;
            for (const auto& [name, s] : in) CVPixelBufferLockBaseAddress(static_cast<Room*>(s->own)->buffer, 0);
            CVPixelBufferLockBaseAddress(to->buffer, 0);
            return good ? nullptr : "the neural engine failed";
        }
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
