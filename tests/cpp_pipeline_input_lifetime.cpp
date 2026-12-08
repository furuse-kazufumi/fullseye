// PipelineInput keeps copied Image storage alive / PipelineInput が copy Image の
// storage を保持することを検査する回帰試験。
#include <fullseye.hpp>

#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <vector>

int main(int argc, char **argv) {
    std::filesystem::path pipeline_path = std::filesystem::temp_directory_path()
        / "fullseye_pipeline_input_lifetime.json";
    try {
        std::ofstream pipeline_file(pipeline_path);
        pipeline_file << R"({"fullseye_pipeline":1,"name":"inspect","stages":[["threshold",0.5,1.0]]})";
        pipeline_file.close();

        fs_init_options_t options = FS_INIT_OPTIONS_INIT;
        if (argc > 1) {
            options.runtime_root = argv[1];
            options.runtime_root_bytes = std::strlen(argv[1]);
        }
        fullseye::Runtime runtime(options);
        auto pipeline = runtime.load_pipeline(pipeline_path.string());

        std::array<double, 4> control_pixels{{0.0, 1.0, 1.0, 0.0}};
        auto control_image = fullseye::Image::from_buffer(
            control_pixels.data(), 2, 2, fullseye::BufferOwnership::copy);
        fullseye::PipelineInput control_input("image", control_image);
        auto control_result = pipeline.run({control_input});
        if (control_result.region_runs().size() != 2u) return 2;

        std::array<double, 4> borrowed_pixels{{0.0, 1.0, 1.0, 0.0}};
        auto borrowed_result = pipeline.run({fullseye::PipelineInput(
            "image", fullseye::Image::from_buffer(
                borrowed_pixels.data(), 2, 2, fullseye::BufferOwnership::borrow))});
        if (borrowed_result.region_runs().size() != 2u) return 4;

        fullseye::PipelineInput saved_input = [&] {
            std::array<double, 4> pixels{{0.0, 1.0, 1.0, 0.0}};
            auto image = fullseye::Image::from_buffer(
                pixels.data(), 2, 2, fullseye::BufferOwnership::copy);
            return fullseye::PipelineInput("image", image);
        }();
        // The Image is gone; the copied storage must still be readable.
        std::vector<double> overwrite(4, 0.0);
        (void)overwrite;
        auto result = pipeline.run({saved_input});
        if (result.region_runs().size() != 2u) return 3;

        std::filesystem::remove(pipeline_path);
        return 0;
    } catch (const std::exception &exc) {
        std::cerr << exc.what() << '\n';
        std::error_code ignored;
        std::filesystem::remove(pipeline_path, ignored);
        return 1;
    }
}
