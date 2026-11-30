/* Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
 *
 * C consumer for tests/test_c_api_natural_sdk.py: several operators whose output differs from the
 * input, every output value printed as its exact IEEE-754 bit pattern so Python can compare all of
 * them bit for bit. hello_c prints one sum, and that sum (1.8) equals the sum of its input, so a
 * bridge that returned the input unfiltered would still pass that check.
 *
 * tests/test_c_api_natural_sdk.py 用の C の利用例。出力が入力と違う op を複数呼び、出力の全値を
 * IEEE-754 のビット列で出す(Python の側が 1 値ずつ突き合わせる)。hello_c が出す総和 1.8 は入力の
 * 総和と同じ値なので、フィルタを通さず入力を返す橋でもあの照合は通ってしまう。 */
#include <fullseye.h>

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#define H 12
#define W 16

static int fail(fs_runtime_t *runtime, const char *what) {
    char message[4096] = {0};
    fs_last_error(runtime, message, sizeof(message));
    fprintf(stderr, "FAILED %s: %s\n", what, message);
    return 1;
}

static int run_op(fs_runtime_t *runtime, const fs_input_n_t *image, const char *op, const char *params) {
    fs_result_id_t result = 0u;
    size_t count = 0u;
    fs_value_kind_t kind = FS_VALUE_IMAGE;
    if (fs_call_id_n(runtime, op, strlen(op), image, 1, params, strlen(params), &result) != FS_OK)
        return fail(runtime, op);
    if (fs_result_count_n(result, &count) != FS_OK || count != 1u) return fail(runtime, "result count");
    if (fs_result_kind_n(result, 0u, &kind) != FS_OK) return fail(runtime, "result kind");
    if (kind == FS_VALUE_IMAGE) {
        fs_image_view_t out = FS_IMAGE_VIEW_INIT;
        if (fs_result_image_n(result, 0u, &out) != FS_OK || out.dtype != FS_DTYPE_F64)
            return fail(runtime, "result image");
        printf("op=%s kind=image h=%" PRId64 " w=%" PRId64 " data=", op, out.height, out.width);
        for (int64_t row = 0; row < out.height; ++row) {
            const unsigned char *line = (const unsigned char *)out.data + row * out.row_stride_bytes;
            for (int64_t column = 0; column < out.width; ++column) {
                uint64_t bits = 0u;
                memcpy(&bits, line + column * (int64_t)sizeof(double), sizeof(bits));
                printf("%s%016" PRIx64, (row || column) ? "," : "", bits);
            }
        }
        printf("\n");
    } else if (kind == FS_VALUE_REGION) {
        const fs_run_t *runs = NULL;
        size_t run_count = 0u;
        if (fs_result_region_runs_n(result, 0u, &runs, &run_count) != FS_OK) return fail(runtime, "region runs");
        printf("op=%s kind=region runs=", op);
        for (size_t index = 0u; index < run_count; ++index)
            printf("%s%d:%d:%d", index ? "," : "", (int)runs[index].row, (int)runs[index].col_begin,
                   (int)runs[index].col_end);
        printf("\n");
    } else {
        fprintf(stderr, "FAILED unexpected kind %d for %s\n", (int)kind, op);
        return 1;
    }
    if (fs_result_release_n(result) != FS_OK) return fail(runtime, "release");
    return 0;
}

int main(void) {
    static double pixels[H * W];
    fs_init_options_t options = FS_INIT_OPTIONS_INIT;
    fs_runtime_t *runtime = NULL;
    fs_input_n_t image = FS_INPUT_N_INIT;
    fs_result_id_t unused = 0u;
    int status = 0;

    /* The same closed-form pattern is rebuilt in Python / 同じ式の模様を Python の側でも作る。 */
    for (int row = 0; row < H; ++row)
        for (int column = 0; column < W; ++column)
            pixels[row * W + column] = (double)((row * 37 + column * 101 + row * column * 7) % 256) / 255.0;
    image.image.data = pixels;
    image.image.data_bytes = sizeof(pixels);
    image.image.width = W;
    image.image.height = H;
    image.image.row_stride_bytes = W * (int64_t)sizeof(double);

    if (fs_runtime_create(&options, &runtime) != FS_OK) return fail(runtime, "fs_runtime_create");

    status |= run_op(runtime, &image, "registry:gaussian", "{\"a\":0.5}");
    status |= run_op(runtime, &image, "registry:median", "{\"a\":0.3,\"b\":0.7}");
    status |= run_op(runtime, &image, "registry:invert", "{}");
    status |= run_op(runtime, &image, "registry:threshold", "{\"a\":0.5}");

    /* Fail-closed paths: an unknown operator and an unknown JSON key are rejected with their own
     * status. / 未知の op と未知の JSON の鍵は、それぞれの状態コードで断られる。 */
    {
        const fs_status_t unknown = fs_call_id_n(runtime, "registry:no_such_operator_xyz",
                                                 sizeof("registry:no_such_operator_xyz") - 1u, &image, 1, "{}", 2u,
                                                 &unused);
        const fs_status_t bad_key = fs_call_id_n(runtime, "registry:gaussian", sizeof("registry:gaussian") - 1u,
                                                 &image, 1, "{\"zzz\":1}", sizeof("{\"zzz\":1}") - 1u, &unused);
        printf("reject unknown_op=%d bad_params=%d\n", unknown == FS_E_UNKNOWN_OP ? 1 : 0,
               bad_key == FS_E_BAD_PARAMS ? 1 : 0);
        if (unknown == FS_OK || bad_key == FS_OK) status |= 1;
    }
    fs_runtime_destroy(runtime);
    return status;
}
