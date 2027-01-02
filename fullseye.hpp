// Copyright (c) 2026 Kazufumi Furuse. Apache-2.0.
// C++ RAII convenience layer / C++ RAII の使いやすい層。
#pragma once

#include <cmath>
#include <cstddef>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// MSVC keeps __cplusplus at 199711L unless /Zc:__cplusplus is given; _MSVC_LANG has the real value.
// MSVC は /Zc:__cplusplus が無いと __cplusplus が 199711L のまま。本当の値は _MSVC_LANG に入る。
#if __cplusplus >= 202002L || (defined(_MSVC_LANG) && _MSVC_LANG >= 202002L)
#  define FULLSEYE_HPP_HAS_SPAN 1
#  include <span>
#endif

#include "fullseye.h"

namespace fullseye {

class Error : public std::runtime_error {
public:
    Error(fs_status_t status, std::string message)
        : std::runtime_error(std::move(message)), status_(status) {}
    fs_status_t status() const noexcept { return status_; }

private:
    fs_status_t status_;
};

enum class BufferOwnership {
    // The caller keeps the buffer alive and unchanged through the consuming
    // C ABI call. / 呼び出し側が消費する C ABI 呼び出しの終了まで、バッファを
    // 生存させ、変更しない。
    borrow,
    // Copy the pixels so the Image owns an immutable backing store.
    // 画素を複製し、Image が不変の backing storage を所有する。
    copy,
};

class Image {
public:
    Image() = default;
    Image(const Image &) = delete;
    Image &operator=(const Image &) = delete;
    Image(Image &&other) noexcept
        : data_(other.data_), height_(other.height_), width_(other.width_), count_(other.count_),
          owned_(std::move(other.owned_)) {
        if (owned_) data_ = owned_->data();
        other.data_ = nullptr;
        other.height_ = other.width_ = 0;
        other.count_ = 0;
    }
    Image &operator=(Image &&other) noexcept {
        if (this != &other) {
            data_ = other.data_;
            height_ = other.height_;
            width_ = other.width_;
            count_ = other.count_;
            owned_ = std::move(other.owned_);
            if (owned_) data_ = owned_->data();
            other.data_ = nullptr;
            other.height_ = other.width_ = 0;
            other.count_ = 0;
        }
        return *this;
    }

    static Image from_buffer(const double *data, int64_t height, int64_t width,
                             BufferOwnership ownership = BufferOwnership::borrow) {
        if (data == nullptr) {
            throw std::invalid_argument("Image::from_buffer needs a non-null, non-empty float64 buffer");
        }
        const size_t count = checked_element_count(height, width);
        Image image;
        image.height_ = height;
        image.width_ = width;
        image.count_ = count;
        if (ownership == BufferOwnership::copy) {
            image.owned_ = std::make_shared<const std::vector<double>>(data, data + image.count_);
            image.data_ = image.owned_->data();
        } else {
            image.data_ = data;
        }
        return image;
    }

#ifdef FULLSEYE_HPP_HAS_SPAN
    static Image from_buffer(std::span<const double> data, int64_t height, int64_t width,
                             BufferOwnership ownership = BufferOwnership::borrow) {
        const size_t count = checked_element_count(height, width);
        if (data.size() != count) {
            throw std::invalid_argument("Image::from_buffer span size does not match height * width");
        }
        return from_buffer(data.data(), height, width, ownership);
    }
#endif

    // The returned view borrows this Image and must not outlive it. A
    // PipelineInput made from a copied Image retains the copied backing store;
    // a borrowed Image still requires the caller's original buffer to remain
    // valid until pipeline.run() or Runtime::call() returns.
    // 返される view はこの Image を借用し、Image より長く生存させてはならない。
    // copy の Image から作った PipelineInput は複製済み storage を保持するが、
    // borrow の Image は pipeline.run() または Runtime::call() の戻りまで元の
    // バッファを有効に保つ必要がある。
    fs_input_n_t input() const noexcept {
        return make_input(data_, height_, width_);
    }

private:
    friend class PipelineInput;

    static fs_input_n_t make_input(const double *data, int64_t height, int64_t width) noexcept {
        fs_input_n_t value = FS_INPUT_N_INIT;
        value.image.data = data;
        value.image.data_bytes = static_cast<size_t>(height) * static_cast<size_t>(width) * sizeof(double);
        value.image.width = width;
        value.image.height = height;
        value.image.row_stride_bytes = width * static_cast<int64_t>(sizeof(double));
        value.image.dtype = FS_DTYPE_F64;
        value.image.range_lo = 0.0;
        value.image.range_hi = 1.0;
        return value;
    }

    static size_t checked_element_count(int64_t height, int64_t width) {
        if (height <= 0 || width <= 0) {
            throw std::invalid_argument("Image::from_buffer needs a non-null, non-empty float64 buffer");
        }
        const auto h = static_cast<size_t>(height);
        const auto w = static_cast<size_t>(width);
        if (h > std::numeric_limits<size_t>::max() / w
            || h * w > std::numeric_limits<size_t>::max() / sizeof(double)) {
            throw std::overflow_error("Image::from_buffer dimensions overflow size_t");
        }
        return h * w;
    }

    const double *data_ = nullptr;
    int64_t height_ = 0;
    int64_t width_ = 0;
    size_t count_ = 0;
    std::shared_ptr<const std::vector<double>> owned_;
};

inline const char *status_name(fs_status_t status) noexcept {
    switch (status) {
        case FS_OK: return "FS_OK";
        case FS_E_INVALID_ARG: return "FS_E_INVALID_ARG";
        case FS_E_TYPE: return "FS_E_TYPE";
        case FS_E_SHAPE: return "FS_E_SHAPE";
        case FS_E_RANGE: return "FS_E_RANGE";
        case FS_E_NO_BACKEND: return "FS_E_NO_BACKEND";
        case FS_E_UNSUPPORTED: return "FS_E_UNSUPPORTED";
        case FS_E_OUT_OF_MEMORY: return "FS_E_OUT_OF_MEMORY";
        case FS_E_DEADLINE: return "FS_E_DEADLINE";
        case FS_E_INTERNAL: return "FS_E_INTERNAL";
        case FS_E_NO_PYTHON: return "FS_E_NO_PYTHON";
        case FS_E_UNKNOWN_OP: return "FS_E_UNKNOWN_OP";
        case FS_E_BAD_PARAMS: return "FS_E_BAD_PARAMS";
        case FS_E_PY_EXCEPTION: return "FS_E_PY_EXCEPTION";
        case FS_E_BUSY: return "FS_E_BUSY";
        default: return "FS_E_INTERNAL";
    }
}

class ImageView {
public:
    const double *data() const noexcept { return data_; }
    int64_t height() const noexcept { return height_; }
    int64_t width() const noexcept { return width_; }
    double at(int64_t row, int64_t column) const {
        if (row < 0 || column < 0 || row >= height_ || column >= width_) {
            throw std::out_of_range("Fullseye ImageView index is outside the result image");
        }
        const auto *bytes = reinterpret_cast<const unsigned char *>(data_)
            + static_cast<size_t>(row) * static_cast<size_t>(stride_bytes_);
        return reinterpret_cast<const double *>(bytes)[column];
    }

private:
    friend class Result;
    ImageView(const double *data, int64_t height, int64_t width, int64_t stride_bytes)
        : data_(data), height_(height), width_(width), stride_bytes_(stride_bytes) {}

    const double *data_ = nullptr;
    int64_t height_ = 0;
    int64_t width_ = 0;
    int64_t stride_bytes_ = 0;
};

class Result {
public:
    ~Result() { if (value_ != 0u) (void)fs_result_release_n(value_); }
    Result(Result &&other) noexcept : value_(std::exchange(other.value_, 0u)) {}
    Result &operator=(Result &&other) noexcept {
        if (this != &other) {
            if (value_ != 0u) (void)fs_result_release_n(value_);
            value_ = std::exchange(other.value_, 0u);
        }
        return *this;
    }
    Result(const Result &) = delete;
    Result &operator=(const Result &) = delete;
    fs_result_id_t get() const noexcept { return value_; }
    size_t size() const {
        size_t count = 0u;
        const fs_status_t status = fs_result_count_n(value_, &count);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.size failed (") + status_name(status) + ")");
        }
        return count;
    }
    fs_points_view_t points(size_t index = 0u) const {
        fs_points_view_t view = FS_ARRAY_VIEW_INIT;
        const fs_status_t status = fs_result_points_n(value_, index, &view);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.points failed (") + status_name(status) + ")");
        }
        return view;
    }
    size_t contour_count(size_t index = 0u) const {
        size_t count = 0u;
        const fs_status_t status = fs_result_contour_count_n(value_, index, &count);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.contour_count failed (") + status_name(status) + ")");
        }
        return count;
    }
    fs_contour_part_t contour(size_t contour_index, int64_t &width, int64_t &height,
                              size_t index = 0u) const {
        fs_contour_part_t part = FS_CONTOUR_PART_INIT;
        const fs_status_t status = fs_result_contour_n(value_, index, contour_index, &part, &width, &height);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.contour failed (") + status_name(status) + ")");
        }
        return part;
    }
    // The returned pixels are borrowed and remain valid while *this remains
    // alive. / 返す画素は借用で、この Result の寿命まで有効。
    ImageView image(size_t index = 0u) const {
        fs_image_view_t value = FS_IMAGE_VIEW_INIT;
        const fs_status_t status = fs_result_image_n(value_, index, &value);
        if (status != FS_OK || value.dtype != FS_DTYPE_F64) {
            throw Error(status == FS_OK ? FS_E_TYPE : status,
                        std::string("Fullseye result.image failed (") +
                        status_name(status == FS_OK ? FS_E_TYPE : status) + ")");
        }
        return ImageView(static_cast<const double *>(value.data), value.height, value.width,
                         value.row_stride_bytes);
    }
    // A value-copy view of a region result.  Keeping the C result's borrowed
    // storage inside this RAII owner would make a Region outlive its Result,
    // so the natural C++ method returns its explicit run list instead.
    std::vector<fs_run_t> region_runs(size_t index = 0u) const {
        const fs_run_t *runs = nullptr;
        size_t count = 0u;
        const fs_status_t status = fs_result_region_runs_n(value_, index, &runs, &count);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.region_runs failed (") + status_name(status) + ")");
        }
        return std::vector<fs_run_t>(runs, runs + count);
    }
    double real(size_t index = 0u) const {
        double value = 0.0;
        const fs_status_t status = fs_result_real_n(value_, index, &value);
        if (status != FS_OK) {
            throw Error(status, std::string("Fullseye result.real failed (") + status_name(status) + ")");
        }
        return value;
    }

private:
    friend class Runtime;
    friend class Pipeline;
    explicit Result(fs_result_id_t value) noexcept : value_(value) {}

    fs_result_id_t value_ = 0u;
};

struct PipelineEndpoint {
    std::string name;
    fs_value_kind_t kind = FS_VALUE_IMAGE;
};

class PipelineInput {
public:
    // A copied Image's backing storage is shared until the pipeline run ends.
    // A borrowed Image is only safe while its original pixel buffer remains
    // alive and unchanged through run(); the temporary wrapper is not the owner,
    // so its rvalue-ness alone is not evidence of a dangling buffer.
    // 一時 wrapper の右辺値性だけでは dangling buffer と判定できない。
    // copy の Image は backing storage を共有して run() まで保持する。
    // borrow の Image は元の画素バッファを run() の終了まで生存・不変にする。
    // A temporary borrowed wrapper is accepted; the caller still owns the buffer.
    PipelineInput(std::string_view name, const Image &image)
        : name_(name), borrowed_data_(image.data_), height_(image.height_), width_(image.width_),
          backing_(image.owned_) {
        if (name.empty()) {
            throw std::invalid_argument("Fullseye Pipeline input needs a non-empty declared name");
        }
    }
    PipelineInput(std::string_view name, Image &&image)
        : PipelineInput(name, static_cast<const Image &>(image)) {
    }

private:
    friend class Pipeline;

    fs_input_n_t value() const noexcept {
        const double *data = backing_ ? backing_->data() : borrowed_data_;
        return Image::make_input(data, height_, width_);
    }

    std::string name_;
    const double *borrowed_data_ = nullptr;
    int64_t height_ = 0;
    int64_t width_ = 0;
    std::shared_ptr<const std::vector<double>> backing_;
};

class Pipeline {
public:
    ~Pipeline() { fs_pipeline_destroy(value_); }
    Pipeline(Pipeline &&other) noexcept
        : runtime_(std::move(other.runtime_)), value_(std::exchange(other.value_, nullptr)) {}
    Pipeline &operator=(Pipeline &&other) noexcept {
        if (this != &other) {
            fs_pipeline_destroy(value_);
            runtime_ = std::move(other.runtime_);
            value_ = std::exchange(other.value_, nullptr);
        }
        return *this;
    }
    Pipeline(const Pipeline &) = delete;
    Pipeline &operator=(const Pipeline &) = delete;

    size_t input_count() const noexcept { return fs_pipeline_input_count(value_); }
    size_t output_count() const noexcept { return fs_pipeline_output_count(value_); }
    PipelineEndpoint input(size_t index = 0u) const { return endpoint(index, true); }
    PipelineEndpoint output(size_t index = 0u) const { return endpoint(index, false); }

    Result run(std::initializer_list<PipelineInput> inputs) const {
        if (value_ == nullptr) {
            throw Error(FS_E_INVALID_ARG, "Fullseye Pipeline is empty or has been moved from; load a Studio JSON pipeline again");
        }
        std::vector<fs_pipeline_input_n_t> native;
        native.reserve(inputs.size());
        for (const PipelineInput &input_value : inputs) {
            fs_pipeline_input_n_t input = FS_PIPELINE_INPUT_N_INIT;
            input.name = input_value.name_.data();
            input.name_bytes = input_value.name_.size();
            input.value = input_value.value();
            native.push_back(input);
        }
        fs_result_id_t result = 0u;
        check(fs_pipeline_run_n(value_, native.empty() ? nullptr : native.data(), native.size(), &result),
              "pipeline run");
        return Result(result);
    }

private:
    friend class Runtime;
    Pipeline(std::shared_ptr<fs_runtime_t> runtime, fs_pipeline_t *value) noexcept
        : runtime_(std::move(runtime)), value_(value) {}

    PipelineEndpoint endpoint(size_t index, bool is_input) const {
        char *name = nullptr;
        size_t bytes = 0u;
        fs_value_kind_t kind = FS_VALUE_IMAGE;
        check(is_input ? fs_pipeline_input_info(value_, index, &name, &bytes, &kind)
                       : fs_pipeline_output_info(value_, index, &name, &bytes, &kind),
              is_input ? "pipeline input interface" : "pipeline output interface");
        const std::unique_ptr<char, decltype(&fs_free)> owned(name, &fs_free);
        return {std::string(owned.get(), bytes == 0u ? 0u : bytes - 1u), kind};
    }

    void check(fs_status_t status, const std::string &context) const {
        if (status != FS_OK) {
            const size_t needed = fs_last_error(runtime_.get(), nullptr, 0u);
            std::vector<char> message(needed ? needed : 1u, '\0');
            fs_last_error(runtime_.get(), message.data(), message.size());
            throw Error(status, "Fullseye " + context + " failed (" + status_name(status) + "): " +
                                std::string(message.data()));
        }
    }

    // A Pipeline is independently usable after its C++ Runtime owner leaves
    // scope.  The shared native handle is released only after this pipeline's
    // native destructor has released its C ABI reference. / Pipeline は C++ の
    // Runtime 所有者が scope を抜けても単独で使える。共有 native handle はこの
    // pipeline の C ABI 参照を解放した後にだけ解放する。
    std::shared_ptr<fs_runtime_t> runtime_;
    fs_pipeline_t *value_ = nullptr;
};

inline fs_input_n_t points_input(const fs_points_view_t &points) {
    fs_input_n_t input = FS_INPUT_N_INIT;
    input.kind = FS_VALUE_POINTS;
    input.points = points;
    return input;
}

inline fs_input_n_t contour_input(const fs_contour_view_t &contour) {
    fs_input_n_t input = FS_INPUT_N_INIT;
    input.kind = FS_VALUE_CONTOUR;
    input.contour = contour;
    return input;
}

class Runtime {
public:
    using Parameter = std::pair<std::string, double>;

    // Report the runtime candidates without starting CPython. / CPython を起動せず候補を報告する。
    static std::string diagnose() {
        const size_t needed = fs_runtime_diagnose(nullptr, 0u);
        std::vector<char> message(needed ? needed : 1u, '\0');
        fs_runtime_diagnose(message.data(), message.size());
        return std::string(message.data());
    }

    Runtime() {
        fs_init_options_t options = FS_INIT_OPTIONS_INIT;
        create(options);
    }
    explicit Runtime(const fs_init_options_t &options) { create(options); }
    ~Runtime() = default;
    Runtime(const Runtime &) = delete;
    Runtime &operator=(const Runtime &) = delete;
    Runtime(Runtime &&other) noexcept = default;
    Runtime &operator=(Runtime &&other) noexcept = default;

    Result call(const std::string &op_id, const std::vector<fs_input_n_t> &inputs,
                const std::string &params = "{}") {
        fs_result_id_t out = 0u;
        check(fs_call_id_n(value_.get(), op_id.data(), op_id.size(),
                           inputs.empty() ? nullptr : inputs.data(), inputs.size(),
                           params.data(), params.size(), &out), "op " + op_id);
        return Result(out);
    }

    Result call(std::string_view op_name, const Image &image,
                std::initializer_list<Parameter> parameters = {}) {
        const std::string op_id = scoped_op(op_name);
        return call(op_id, std::vector<fs_input_n_t>{image.input()}, params_json(parameters));
    }

    Pipeline load_pipeline(std::string_view path) {
        if (path.empty()) {
            throw std::invalid_argument("Fullseye load_pipeline needs a non-empty UTF-8 Studio .json path");
        }
        fs_pipeline_t *pipeline = nullptr;
        check(fs_pipeline_load_path_n(value_.get(), path.data(), path.size(), &pipeline),
              "pipeline load from " + std::string(path));
        return Pipeline(value_, pipeline);
    }

    std::string find(std::string_view query = "") {
        return find_ops(query.empty() ? "{}" : "{\"query\":" + json_string(query) + "}");
    }

    std::string find_ops(const std::string &query = "{}") {
        char *text = nullptr;
        size_t bytes = 0;
        check(fs_find_ops_json_n(value_.get(), query.data(), query.size(), &text, &bytes), "operator search");
        const std::unique_ptr<char, decltype(&fs_free)> owned_text(text, &fs_free);
        std::string result(owned_text.get(), bytes ? bytes - 1 : 0);
        return result;
    }

    fs_runtime_t *get() const noexcept { return value_.get(); }

private:
    static std::string json_string(std::string_view value) {
        std::string result{"\""};
        for (const unsigned char ch : value) {
            if (ch < 0x20u) throw std::invalid_argument("Fullseye parameter names and queries cannot contain control characters");
            if (ch == '\\' || ch == '\"') result += '\\';
            result += static_cast<char>(ch);
        }
        return result + "\"";
    }

    static std::string params_json(std::initializer_list<Parameter> parameters) {
        std::string result{"{"};
        bool first = true;
        for (const auto &parameter : parameters) {
            if (!std::isfinite(parameter.second)) {
                throw std::invalid_argument("Fullseye parameters must be finite JSON numbers");
            }
            if (!first) result += ',';
            first = false;
            result += json_string(parameter.first);
            result += ':';
            result += std::to_string(parameter.second);
        }
        return result + "}";
    }

    static std::string scoped_op(std::string_view op_name) {
        if (op_name.empty()) throw std::invalid_argument("Fullseye op name must not be empty");
        const std::string name(op_name);
        return name.find(':') == std::string::npos ? "registry:" + name : name;
    }

    void create(const fs_init_options_t &options) {
        fs_runtime_t *runtime = nullptr;
        const fs_status_t status = fs_runtime_create(&options, &runtime);
        if (status != FS_OK) {
            throw Error(status, "Fullseye runtime initialization failed (" +
                                std::string(status_name(status)) + "): " + last_error());
        }
        try {
            value_ = std::shared_ptr<fs_runtime_t>(runtime, &fs_runtime_destroy);
        } catch (...) {
            fs_runtime_destroy(runtime);
            throw;
        }
    }
    std::string last_error() const {
        const size_t needed = fs_last_error(value_.get(), nullptr, 0);
        std::vector<char> message(needed ? needed : 1, '\0');
        fs_last_error(value_.get(), message.data(), message.size());
        return std::string(message.data());
    }
    void check(fs_status_t status, const std::string &context) const {
        if (status != FS_OK) {
            throw Error(status, "Fullseye " + context + " failed (" + status_name(status) + "): " + last_error());
        }
    }

    std::shared_ptr<fs_runtime_t> value_;
};

}  // namespace fullseye
