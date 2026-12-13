/* Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
 *
 * Native layout fault reproducer.  This is a manual diagnostic tool, not a pytest input:
 * compile it with rr_layouts.c's normal optimisation flags (for example,
 * `x86_64-w64-mingw32-gcc -O3 -march=x86-64-v3 -fopenmp tools/c_layout_native_fault.c`)
 * when investigating a compiler/runtime failure.  It includes the implementation so
 * AddressSanitizer can diagnose the same allocation and row-assembly paths used by the
 * layout comparison DLL.
 * native layout fault の再現器。pytest の入力ではなく、compiler/runtime failure を調べる
 * 手動診断用である。rr_layouts.c と同じ最適化 flag で compile し、実装を include して
 * AddressSanitizer が layout comparison DLL と同じ確保・行結合経路を診断できるようにする。
 */
#include <stdio.h>
#include <string.h>

#ifdef RR_LAYOUT_NATIVE_FAULT_EXTERNAL
#include <stdint.h>
typedef int64_t i64;
typedef struct
{
	i64 nrows, n;
	i64 *ptr;
	int32_t *cnt;
	i64 cap;
	void *s, *e, *key;
} lstore_t;
void lab_free(void *p);
#define DECLARE_LAYOUT(SUF) \
	int lab_from_dense_ ## SUF(const uint8_t *, i64, i64, i64, lstore_t *); \
	int lab_setop_ ## SUF(const lstore_t *, const lstore_t *, i64, int, lstore_t *); \
	int lab_to_dense_ ## SUF(const lstore_t *, i64, i64, i64, uint8_t *)
DECLARE_LAYOUT(keys64);
DECLARE_LAYOUT(csr64);
DECLARE_LAYOUT(csr32);
DECLARE_LAYOUT(csr16);
DECLARE_LAYOUT(runimg16);
#define OP_UNION 0
#define OP_DIFF 2
#else
#include "../realrun/csrc/rr_layouts.c"
#endif

#define H 128
#define W 256

static void release_store(lstore_t *a)
{
	/* Each non-NULL member is a distinct xmalloc allocation in the public layout form.
	 * public layout の非 NULL メンバーはそれぞれ別個の xmalloc 確保である。 */
	lab_free(a->ptr);
	lab_free(a->cnt);
	lab_free(a->s);
	lab_free(a->e);
	lab_free(a->key);
	memset(a, 0, sizeof(*a));
}

static int check_mask(const uint8_t *actual, const uint8_t *left, const uint8_t *right, int op)
{
	for (int i = 0; i < H * W; i++)
	{
		uint8_t want = op == OP_UNION ? (uint8_t)(left[i] || right[i])
			: (uint8_t)(left[i] && !right[i]);
		if (!!actual[i] != !!want)
		{
			fprintf(stderr, "mask mismatch at %d: got=%u want=%u\\n", i,
				(unsigned)actual[i], (unsigned)want);
			return 0;
		}
	}
	return 1;
}

static int check_keys(const lstore_t *a)
{
	const i64 *key = (const i64 *)a->key;
	if (!key)
	{
		return 1;
	}
	for (i64 i = 0; i < a->n; i++)
	{
		if (key[i] < 0 || key[i] >= H || (i && key[i - 1] > key[i]))
		{
			fprintf(stderr, "invalid key at %lld: %lld\\n", (long long)i,
				(long long)key[i]);
			return 0;
		}
	}
	return 1;
}

#define CHECK_LAYOUT(SUF, UPP) do { \
	lstore_t a = {0}, b = {0}, out = {0}; \
	if (lab_from_dense_ ## SUF(left, H, W, UPP, &a) || \
		lab_from_dense_ ## SUF(right, H, W, UPP, &b)) return 10; \
	if (!check_keys(&a) || !check_keys(&b)) return 17; \
	if (lab_setop_ ## SUF(&a, &b, H, OP_UNION, &out)) return 11; \
	if (lab_to_dense_ ## SUF(&out, H, W, UPP, dense)) return 12; \
	if (!check_mask(dense, left, right, OP_UNION)) return 13; \
	release_store(&out); \
	if (lab_setop_ ## SUF(&a, &b, H, OP_DIFF, &out)) return 14; \
	if (lab_to_dense_ ## SUF(&out, H, W, UPP, dense)) return 15; \
	if (!check_mask(dense, left, right, OP_DIFF)) return 16; \
	release_store(&out); \
	release_store(&a); \
	release_store(&b); \
} while (0)

int main(void)
{
	uint8_t left[H * W] = {0};
	uint8_t right[H * W] = {0};
	uint8_t dense[H * W];
	for (int y = 5; y < 100; y++)
	{
		for (int x = 7; x < 150; x++)
		{
			left[y * W + x] = 1;
		}
	}
	for (int y = 8; y < 120; y++)
	{
		for (int x = 13; x < 190; x++)
		{
			right[y * W + x] = 1;
		}
	}
	CHECK_LAYOUT(keys64, 256);
	CHECK_LAYOUT(csr64, 256);
	CHECK_LAYOUT(csr32, 256);
	CHECK_LAYOUT(csr16, 1);
	CHECK_LAYOUT(runimg16, 1);
	return 0;
}
