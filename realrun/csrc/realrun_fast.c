/* Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
 *
 * realrun_fast -- native engines for real-endpoint run sets (the realrun package).
 *
 * Plain C99 + OpenMP (optional), no other dependency; loaded with ctypes.  The numpy code
 * in the package stays the reference; this library is used only after it has matched the
 * reference on a self-check.
 *
 * Data model shared with Python
 * -----------------------------
 * A run set is a CSR row index and two int64 arrays: ptr (rows + 1), starts, ends; the
 * runs of row r are [ptr[r], ptr[r + 1]), sorted by start, half-open [start, end),
 * non-overlapping and non-touching.  Endpoints are exact lattice units (start / quantum).
 * Rows are the row-major flattening of the leading-axis coordinates over a grid of shape
 * ishape[nlead].
 *
 * Engines for binary morphology (all give the same result):
 *  - runs : gapped CSR over a work grid (the key space grown by the element's reach),
 *           row-parallel; shifts are row-index arithmetic; unions/intersections are
 *           linear merges; a row-set factor is a tree of pairwise unions per row;
 *  - bits : the same decomposition on a padded bitset (one bit per pixel), for sets whose
 *           endpoints and element are on pixel boundaries;
 *  - dist : exact digital disc/ball (|d|^2 <= r^2) through a capped, separable squared
 *           distance (16-bit lanes) -- cost independent of the number of element rows.
 *
 * Every function that returns runs allocates them and hands them over in an rr_out_t
 * (row index over the output grid + starts + ends); the caller releases each array with
 * rr_free.
 */
#if !defined(_WIN32)
#define _DEFAULT_SOURCE
#endif
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <setjmp.h>
#if defined(_MSC_VER)
#include <intrin.h>
#endif
#ifdef _OPENMP
#include <omp.h>
#endif

/* ------------------------------------------------------------- portability --- */
/* Targets: gcc / clang on Linux and macOS, MinGW-w64 gcc and MSVC on Windows.
 *
 * Allocation: the POSIX build takes large blocks from posix_memalign and asks for
 * transparent huge pages.  Windows (and any build with RR_FORCE_PORTABLE_ALLOC, which lets
 * that path be tested on Linux) uses plain malloc / free with the alignment done here:
 * no posix_memalign, no madvise, no <sys/mman.h>.  Build with
 * -DRR_FORCE_PORTABLE_ALLOC -DRR_NO_BUILTINS to run the Windows code paths on Linux. */
#if defined(_WIN32) || defined(RR_FORCE_PORTABLE_ALLOC)
#define RR_PORTABLE_ALLOC 1
#else
#define RR_PORTABLE_ALLOC 0
#include <sys/mman.h>
#endif

/* exported entry points (a DLL exports only what is marked once anything is marked) */
#if defined(_WIN32)
#define RR_API __declspec(dllexport)
#else
#define RR_API
#endif

/* MSVC before C11 mode spells restrict as __restrict */
#if defined(_MSC_VER) && !defined(__clang__) \
	&& (!defined(__STDC_VERSION__) || __STDC_VERSION__ < 199901L)
#define restrict __restrict
#endif

/* force inlining where a constant argument should specialise a kernel */
#if defined(__GNUC__) || defined(__clang__)
#define RR_INLINE static inline __attribute__((always_inline))
#elif defined(_MSC_VER)
#define RR_INLINE static __forceinline
#else
#define RR_INLINE static inline
#endif

/* bit counts (u64); RR_NO_BUILTINS selects the compiler-independent code (tests) */
#if (defined(__GNUC__) || defined(__clang__)) && !defined(RR_NO_BUILTINS)
#define rr_popcount64(x) __builtin_popcountll(x)
#define rr_ctz64(x) __builtin_ctzll(x)
#else
static __inline int rr_popcount64(uint64_t x)
{
	/* SWAR: the popcnt instruction is not part of baseline x86-64 */
	x = x - ((x >> 1) & 0x5555555555555555ULL);
	x = (x & 0x3333333333333333ULL) + ((x >> 2) & 0x3333333333333333ULL);
	x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0FULL;
	return (int)((x * 0x0101010101010101ULL) >> 56);
}

static __inline int rr_ctz64(uint64_t x)    /* x != 0 */
{
#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_ARM64))
	unsigned long i;
	_BitScanForward64(&i, x);
	return (int)i;
#else
	int n = 0;
	while (!(x & 1))
	{
		x >>= 1;
		n++;
	}
	return n;
#endif
}
#endif

/* atomics: a spin lock and a counter */
#if defined(_MSC_VER) && !defined(__clang__)
typedef volatile long rr_atomic_t;
#define rr_atomic_xchg1(p) _InterlockedExchange((p), 1)
#define rr_atomic_load(p) (*(p))
#define rr_atomic_release(p) _InterlockedExchange((p), 0)
#define rr_atomic_inc(p) ((unsigned)_InterlockedExchangeAdd((p), 1))
#if defined(_M_X64) || defined(_M_IX86)
#define rr_cpu_relax() _mm_pause()
#else
#define rr_cpu_relax() ((void)0)
#endif
#else
typedef int rr_atomic_t;
#define rr_atomic_xchg1(p) __sync_lock_test_and_set((p), 1)
#define rr_atomic_load(p) __atomic_load_n((p), __ATOMIC_RELAXED)
#define rr_atomic_release(p) __sync_lock_release(p)
#define rr_atomic_inc(p) ((unsigned)__sync_fetch_and_add((p), 1))
#if defined(__x86_64__) || defined(__i386__)
#define rr_cpu_relax() __builtin_ia32_pause()
#else
#define rr_cpu_relax() ((void)0)
#endif
#endif

/* Runtime ISA dispatch.  Portable x86 builds (no -mavx2) made with gcc or clang compile the
 * hot row kernels twice -- a baseline copy and an AVX2 + popcnt copy -- and pick one from
 * the CPU at the first call (rr_set_simd overrides).  Baseline x86-64 has no unsigned 16-bit
 * min and no popcnt, so the baseline copies of the distance passes and of the dense
 * conversions are several times slower.  Builds with -march=... use their own instruction
 * set everywhere (no dispatch); MSVC builds and other architectures use the baseline copy.
 * -DRR_NO_DISPATCH turns the dispatch off.  The target attribute (not target_clones) works
 * on MinGW too: it needs no ifunc. */
#if (defined(__GNUC__) || defined(__clang__)) && (defined(__x86_64__) || defined(__i386__)) \
	&& !defined(__AVX2__) && !defined(RR_NO_DISPATCH)
#define RR_DISPATCH 1
#define RR_AVX2_FN static __attribute__((target("avx2,popcnt")))
#define RR_AVX2_INL static inline __attribute__((target("avx2,popcnt"), always_inline))
#else
#define RR_DISPATCH 0
#endif
#if defined(__AVX2__) || defined(__AVX512BW__) || RR_DISPATCH
#include <immintrin.h>
#endif

typedef int64_t i64;
typedef uint64_t u64;
typedef uint16_t u16;

#define RR_VERSION 10
#define MAXLEAD 8
#define OP_UNION 0
#define OP_INTER 1
#define OP_DIFF 2
#define OP_XOR 3

typedef struct
{
	i64 n;        /* runs */
	i64 *ptr;     /* row index, output rows + 1 */
	i64 *s;
	i64 *e;
} rr_out_t;

/* ------------------------------------------------------------------ threads --- */
static int g_threads = 0;

RR_API void rr_set_threads(int n)
{
	g_threads = n;
}

RR_API int rr_get_threads(void)
{
	if (g_threads > 0)
	{
		return g_threads;
	}
#ifdef _OPENMP
	return omp_get_max_threads();
#else
	return 1;
#endif
}

RR_API int rr_has_openmp(void)
{
#ifdef _OPENMP
	return 1;
#else
	return 0;
#endif
}

RR_API int rr_version(void)
{
	return RR_VERSION;
}

/* ------------------------------------------------------------ ISA dispatch --- */
#if RR_DISPATCH
static int g_simd = -1;        /* -1: not chosen yet, 0: baseline copies, 1: AVX2 copies */

static int cpu_avx2(void)
{
	__builtin_cpu_init();
	return __builtin_cpu_supports("avx2") && __builtin_cpu_supports("popcnt");
}

static inline int use_avx2(void)
{
	int v = __atomic_load_n(&g_simd, __ATOMIC_RELAXED);
	if (v < 0)
	{
		v = cpu_avx2();
		__atomic_store_n(&g_simd, v, __ATOMIC_RELAXED);
	}
	return v;
}

/* the copy of kernel f for this CPU */
#define RR_PICK(f) (use_avx2() ? f##_avx2 : f##_base)
#else
#define RR_PICK(f) f##_base
#endif

/* Instruction set of the row kernels: 0 baseline copies, 1 AVX2 copies picked at run
 * time, 2 the build's own instruction set includes AVX2 (-march / -mavx2), 3 with
 * AVX-512BW. */
RR_API int rr_simd_level(void)
{
#if defined(__AVX512BW__)
	return 3;
#elif defined(__AVX2__)
	return 2;
#elif RR_DISPATCH
	return use_avx2();
#else
	return 0;
#endif
}

/* Choose the copies of a dispatching build: -1 by the CPU, 0 baseline, 1 AVX2 (only if
 * the CPU has it).  No effect on other builds.  Returns rr_simd_level(). */
RR_API int rr_set_simd(int level)
{
#if RR_DISPATCH
	int v = level < 0 ? cpu_avx2() : (level > 0 && cpu_avx2());
	__atomic_store_n(&g_simd, v, __ATOMIC_RELAXED);
#else
	(void)level;
#endif
	return rr_simd_level();
}


/* Threads for a job of about `work` elementary steps: one thread below ~64k steps. */
/* The run passes (x and rows factors) are short and many per call; waking the team for
 * each costs more than it saves below ~256k steps (measured: 3D 256^3 box r=7 dilation
 * 4.1 ms on 1 thread, 6.5 ms on 4 with the plain grain, 4.1 ms with this one). */
#define RUNS_GRAIN 4
static int nthreads_for(i64 work)
{
	int nt = rr_get_threads();
	i64 lim = work / 65536 + 1;
	if (lim < nt)
	{
		nt = (int)lim;
	}
	if (nt < 1)
	{
		nt = 1;
	}
	return nt;
}

/* ------------------------------------------------------------ block cache --- */
/* Every allocation carries a 64-byte header.  Freed blocks of 256 KiB or more are kept
 * (up to a byte limit) and handed out again: on a virtual machine the first touch of a
 * fresh page costs about a microsecond, which is more than the work on it for most of the
 * passes here.  Large fresh blocks ask for transparent huge pages. */
#define HDR 64
#define BIG ((size_t)256 << 10)
#define MAGIC 0x52524D454D424C4BULL
#define NCACHE 48

typedef struct
{
	size_t cap;
	u64 magic;
	void *base;
} hdr_t;

static rr_atomic_t g_colour = 0;

static void *g_cache[NCACHE];
static size_t g_cache_bytes = 0;
static size_t g_cache_limit = (size_t)512 << 20;
static rr_atomic_t g_cache_lock = 0;

static void cache_lock(void)
{
	while (rr_atomic_xchg1(&g_cache_lock))
	{
		/* atomic load: a plain read may be hoisted out of the loop and spin forever */
		while (rr_atomic_load(&g_cache_lock))
		{
			rr_cpu_relax();
		}
	}
}

static void cache_unlock(void)
{
	rr_atomic_release(&g_cache_lock);
}

/* Large blocks from the system, aligned to `align` (a power of two, at least 64).
 * POSIX: posix_memalign (+ transparent huge pages for 2 MiB alignment).
 * Portable (Windows, RR_FORCE_PORTABLE_ALLOC): malloc of the size + alignment, the block
 * pointer stored just below the aligned address; huge pages are not asked for (large
 * pages on Windows need a privilege), so the alignment is capped at one page. */
#define RR_PAGE ((size_t)4096)
static void *sys_alloc_big(size_t total, size_t align)
{
#if RR_PORTABLE_ALLOC
	char *raw, *p;
	if (align > RR_PAGE)
	{
		align = RR_PAGE;
	}
	if (total > (size_t)-1 - align - sizeof(void *))
	{
		return NULL;
	}
	raw = (char *)malloc(total + align + sizeof(void *));
	if (!raw)
	{
		return NULL;
	}
	p = (char *)(((uintptr_t)(raw + sizeof(void *)) + (align - 1)) & ~(uintptr_t)(align - 1));
	memcpy(p - sizeof(void *), &raw, sizeof(void *));
	return p;
#else
	void *b = NULL;
	if (posix_memalign(&b, align, total))
	{
		return NULL;
	}
#if defined(MADV_HUGEPAGE)
	if (align > 64)
	{
		madvise(b, total & ~(align - 1), MADV_HUGEPAGE);
	}
#endif
	return b;
#endif
}

static void sys_free_big(void *b)
{
#if RR_PORTABLE_ALLOC
	void *raw;
	if (!b)
	{
		return;
	}
	memcpy(&raw, (char *)b - sizeof(void *), sizeof(void *));
	free(raw);
#else
	free(b);
#endif
}

/* Out of memory.  An exported entry point that allocates runs its body under a guard
 * (RR_GUARDED below): a failed or overflowing allocation on the calling thread, outside
 * any parallel region, jumps back to the guard, which returns RR_ENOMEM (the Python layer
 * raises MemoryError).  Blocks taken before the failure in that call are not returned to
 * the system.  A failure inside a parallel region, or outside a guard, cannot be
 * unwound and still aborts. */
#define RR_ENOMEM (-12)
#if defined(_MSC_VER) && !defined(__clang__)
#define RR_TLS __declspec(thread)
#else
#define RR_TLS __thread
#endif
static RR_TLS jmp_buf *g_oom_jmp = NULL;

static void rr_oom(void)
{
	int par = 0;
#ifdef _OPENMP
	par = omp_in_parallel();
#endif
	if (g_oom_jmp && !par)
	{
		longjmp(*g_oom_jmp, 1);
	}
	abort();
}

/* size arithmetic that cannot wrap */
static size_t sz_mul(size_t a, size_t b)
{
	if (b && a > SIZE_MAX / b)
	{
		rr_oom();
	}
	return a * b;
}

/* a count from the callers (i64) as a size; negative or huge counts are out of memory */
static size_t sz_of(i64 n)
{
	if (n < 0 || (uint64_t)n > (uint64_t)(SIZE_MAX / 4))
	{
		rr_oom();
	}
	return (size_t)n;
}

/* a product of counts that must not wrap (a caller may pass a huge count) */
static i64 i64_mul(i64 a, i64 b)
{
	if (a < 0 || b < 0 || (b && a > (INT64_MAX - 1) / b))
	{
		rr_oom();
	}
	return a * b;
}

/* bytes for n items of k bytes */
static size_t sz_arr(size_t k, i64 n)
{
	return sz_mul(k, sz_of(n));
}

/* A fresh large block starts at a varying offset ("colour") inside its first page:
 * arrays that are walked together (keys, starts, ends) would otherwise share their low
 * 12 address bits and stall on 4K aliasing. */
static hdr_t *raw_big(size_t n)
{
	void *b;
	size_t align = 64, total = n + HDR + 4096;
	size_t colour = (size_t)((rr_atomic_inc(&g_colour) * 7u) & 15u) * 256;
	hdr_t *h;
	if (total >= ((size_t)4 << 20))
	{
		align = (size_t)2 << 20;
	}
	b = sys_alloc_big(total, align);
	if (!b)
	{
		return NULL;
	}
	h = (hdr_t *)((char *)b + colour);
	h->base = b;
	return h;
}

static void *xmalloc(size_t n)
{
	hdr_t *h = NULL;
	size_t total;
	if (n == 0)
	{
		n = 1;
	}
	if (n > SIZE_MAX / 4)
	{
		rr_oom();
	}
	total = n + HDR;
	if (n >= BIG)
	{
		int best = -1;
		size_t bcap = 0;
		cache_lock();
		for (int i = 0; i < NCACHE; i++)
		{
			hdr_t *c = (hdr_t *)g_cache[i];
			if (c && c->cap >= n && c->cap <= 2 * n + BIG && (best < 0 || c->cap < bcap))
			{
				best = i;
				bcap = c->cap;
			}
		}
		if (best >= 0)
		{
			h = (hdr_t *)g_cache[best];
			g_cache[best] = NULL;
			g_cache_bytes -= h->cap + HDR;
		}
		cache_unlock();
		if (!h)
		{
			h = raw_big(n);
			if (h)
			{
				h->cap = n;
			}
		}
	}
	else
	{
		h = (hdr_t *)malloc(total);
		if (h)
		{
			h->cap = n;
			h->base = h;
		}
	}
	if (!h)
	{
		rr_oom();
	}
	h->magic = MAGIC;
	return (char *)h + HDR;
}

static void xfree(void *p)
{
	hdr_t *h;
	if (!p)
	{
		return;
	}
	h = (hdr_t *)((char *)p - HDR);
	if (h->magic != MAGIC)
	{
		abort();
	}
	h->magic = 0;
	if (h->cap >= BIG)
	{
		int put = 0;
		cache_lock();
		if (g_cache_bytes + h->cap + HDR <= g_cache_limit)
		{
			for (int i = 0; i < NCACHE; i++)
			{
				if (!g_cache[i])
				{
					g_cache[i] = h;
					g_cache_bytes += h->cap + HDR;
					put = 1;
					break;
				}
			}
		}
		cache_unlock();
		if (!put)
		{
			sys_free_big(h->base);
		}
		return;
	}
	free(h->base);
}

static void *xcalloc(size_t n, size_t k)
{
	size_t b = sz_mul(n, k);
	void *p = xmalloc(b);
	memset(p, 0, b);
	return p;
}

static void *xrealloc(void *p, size_t n)
{
	void *q;
	size_t cap;
	if (!p)
	{
		return xmalloc(n);
	}
	cap = ((hdr_t *)((char *)p - HDR))->cap;
	if (cap >= n)
	{
		return p;
	}
	q = xmalloc(n);
	memcpy(q, p, cap);
	xfree(p);
	return q;
}

/* free an array handed out by this library */
RR_API void rr_free(void *p)
{
	xfree(p);
}

/* drop every cached block */
RR_API void rr_release_workspace(void)
{
	cache_lock();
	for (int i = 0; i < NCACHE; i++)
	{
		if (g_cache[i])
		{
			sys_free_big(((hdr_t *)g_cache[i])->base);
			g_cache[i] = NULL;
		}
	}
	g_cache_bytes = 0;
	cache_unlock();
}

/* bytes kept for reuse at most (0 keeps nothing) */
RR_API void rr_set_cache_limit(i64 bytes)
{
	if (bytes < 0)
	{
		bytes = 0;
	}
	g_cache_limit = (size_t)bytes;
	if (bytes == 0)
	{
		rr_release_workspace();
	}
}

/* all frees below go through the cache */
#define free(p) xfree(p)

static inline i64 imin(i64 a, i64 b)
{
	if (a < b)
	{
		return a;
	}
	return b;
}

static inline i64 imax(i64 a, i64 b)
{
	if (a > b)
	{
		return a;
	}
	return b;
}

static inline i64 iabs(i64 a)
{
	if (a < 0)
	{
		return -a;
	}
	return a;
}

/* floor division for a possibly negative numerator and positive divisor */
static inline i64 fdiv(i64 a, i64 b)
{
	i64 q = a / b;
	if ((a % b) != 0 && a < 0)
	{
		q--;
	}
	return q;
}

/* ---------------------------------------------------------- growable run list --- */
typedef struct
{
	i64 n, cap;
	i64 *s, *e;
} vec2_t;

static void v2_init(vec2_t *v, i64 cap)
{
	if (cap < 16)
	{
		cap = 16;
	}
	v->n = 0;
	v->cap = cap;
	v->s = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
	v->e = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
}

static void v2_reserve(vec2_t *v, i64 need)
{
	if (v->n + need > v->cap)
	{
		i64 c = v->cap * 2;
		if (c < v->n + need)
		{
			c = v->n + need;
		}
		v->s = (i64 *)xrealloc(v->s, sz_arr(sizeof(i64), c));
		v->e = (i64 *)xrealloc(v->e, sz_arr(sizeof(i64), c));
		v->cap = c;
	}
}

static inline void v2_push(vec2_t *v, i64 a, i64 b)
{
	if (v->n == v->cap)
	{
		v2_reserve(v, 1);
	}
	v->s[v->n] = a;
	v->e[v->n] = b;
	v->n++;
}

static void v2_free(vec2_t *v)
{
	free(v->s);
	free(v->e);
	v->s = NULL;
	v->e = NULL;
	v->n = 0;
	v->cap = 0;
}

/* --------------------------------------------------------------------- grid --- */
typedef struct
{
	int nlead;
	i64 shape[MAXLEAD];
	i64 stride[MAXLEAD];
	i64 nrows;
} grid_t;

static void grid_init(grid_t *g, int nlead, const i64 *shape)
{
	i64 acc = 1;
	g->nlead = nlead;
	for (int i = nlead - 1; i >= 0; i--)
	{
		g->shape[i] = shape[i];
		g->stride[i] = acc;
		acc *= shape[i];
	}
	g->nrows = acc;
}

static inline void grid_coords(const grid_t *g, i64 r, i64 *c)
{
	for (int i = g->nlead - 1; i >= 0; i--)
	{
		c[i] = r % g->shape[i];
		r /= g->shape[i];
	}
}

static inline void grid_next(const grid_t *g, i64 *c)
{
	for (int i = g->nlead - 1; i >= 0; i--)
	{
		if (++c[i] < g->shape[i])
		{
			return;
		}
		c[i] = 0;
	}
}

static inline i64 grid_delta(const grid_t *g, const i64 *off)
{
	i64 k = 0;
	for (int i = 0; i < g->nlead; i++)
	{
		k += off[i] * g->stride[i];
	}
	return k;
}

/* Row index r + sign * delta when coords c + sign * off stay inside the grid, else -1. */
static inline i64 grid_move(const grid_t *g, const i64 *c, i64 r, const i64 *off, i64 delta,
	i64 sign)
{
	for (int i = 0; i < g->nlead; i++)
	{
		i64 v = c[i] + sign * off[i];
		if (v < 0 || v >= g->shape[i])
		{
			return -1;
		}
	}
	return r + sign * delta;
}

/* Row index of coords c + sign * off, or -1 when outside the grid. */
static inline i64 grid_shift(const grid_t *g, const i64 *c, const i64 *off, i64 sign)
{
	i64 k = 0;
	for (int i = 0; i < g->nlead; i++)
	{
		i64 v = c[i] + sign * off[i];
		if (v < 0 || v >= g->shape[i])
		{
			return -1;
		}
		k += v * g->stride[i];
	}
	return k;
}

/* ------------------------------------------------------------ gapped CSR store --- */
typedef struct
{
	i64 nrows;
	i64 *off;     /* nrows; meaningful where cnt > 0 */
	i64 *cnt;     /* nrows */
	i64 *s, *e;   /* run storage */
	i64 nocc;     /* rows with runs, ascending: every pass visits only these and the */
	i64 *occ;     /* rows they reach, not the whole (mostly empty) work grid */
	int own;      /* s/e owned (freed with the store) */
	i64 *xs, *xe; /* owned side storage of rows whose off is negative (~off indexes it): */
	              /* the rows that the border rule "ignore" adds or changes */
	int virt;     /* read a start <= vx0 as start - vpad and an end >= vx1 as end + vpad */
	i64 vx0, vx1, vpad;   /* (edge runs of the border rule "ignore", not materialised) */
} rs_t;

/* first start and last end of a row (n > 0 runs as, ae) as the kernels read them: only
 * these can touch the extent's x edges, so only these move under virt (the loops read
 * them from locals and every other run as stored) */
static inline void rs_ends(const rs_t *A, const i64 *as, const i64 *ae, i64 n, i64 *fs,
	i64 *le)
{
	*fs = as[0];
	*le = ae[n - 1];
	if (A->virt)
	{
		if (*fs <= A->vx0)
		{
			*fs -= A->vpad;
		}
		if (*le >= A->vx1)
		{
			*le += A->vpad;
		}
	}
}

static inline const i64 *rs_sp(const rs_t *A, i64 r)
{
	i64 o = A->off[r];
	if (o >= 0)
	{
		return A->s + o;
	}
	return A->xs + ~o;
}

static inline const i64 *rs_ep(const rs_t *A, i64 r)
{
	i64 o = A->off[r];
	if (o >= 0)
	{
		return A->e + o;
	}
	return A->xe + ~o;
}

static void rs_free(rs_t *a)
{
	free(a->off);
	free(a->cnt);
	free(a->occ);
	if (a->own)
	{
		free(a->s);
		free(a->e);
	}
	free(a->xs);
	free(a->xe);
	memset(a, 0, sizeof(*a));
}

static i64 rs_total(const rs_t *a)
{
	i64 t = 0;
	for (i64 i = 0; i < a->nocc; i++)
	{
		t += a->cnt[a->occ[i]];
	}
	return t;
}

/* rows marked in a byte mask (nrows) -> ascending list; frees the mask */
static i64 *mask_rows(uint8_t *mask, i64 nrows, i64 *n_out)
{
	i64 n = 0, k = 0, w;
	i64 *list;
	for (w = 0; w + 8 <= nrows; w += 8)
	{
		u64 x;
		memcpy(&x, mask + w, 8);
		n += rr_popcount64(x);
	}
	for (; w < nrows; w++)
	{
		n += mask[w];
	}
	list = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	for (w = 0; w + 8 <= nrows; w += 8)
	{
		u64 x;
		memcpy(&x, mask + w, 8);
		while (x)
		{
			list[k++] = w + (rr_ctz64(x) >> 3);
			x &= x - 1;      /* mask bytes are 0 or 1: one bit per marked row */
		}
	}
	for (; w < nrows; w++)
	{
		if (mask[w])
		{
			list[k++] = w;
		}
	}
	free(mask);
	*n_out = k;
	return list;
}

/* mark the rows that occupied rows of A reach under coords + sign * off */
static void mark_shifted(uint8_t *mask, const grid_t *g, const rs_t *A, const i64 *off,
	i64 sign)
{
	i64 delta = grid_delta(g, off);
	for (i64 i = 0; i < A->nocc; i++)
	{
		i64 r = A->occ[i], c[MAXLEAD], t;
		grid_coords(g, r, c);
		t = grid_move(g, c, r, off, delta, sign);
		if (t >= 0)
		{
			mask[t] = 1;
		}
	}
}

/* Build a store over grid g from runs indexed by rows of the grid `ishape` (same nlead);
 * input row c lands on work row c + pad.  Run storage is borrowed (not copied). */
static void rs_from_input(rs_t *a, const grid_t *g, const i64 *ptr, const i64 *s,
	const i64 *e, const i64 *ishape, const i64 *pad)
{
	grid_t ig;
	i64 c[MAXLEAD];
	i64 base = 0;
	grid_init(&ig, g->nlead, ishape);
	a->nrows = g->nrows;
	a->off = (i64 *)xmalloc(sz_arr(sizeof(i64), g->nrows + 1));
	a->cnt = (i64 *)xcalloc((size_t)g->nrows, sizeof(i64));
	a->occ = (i64 *)xmalloc(sz_arr(sizeof(i64), ptr[ig.nrows] - ptr[0] + 1));
	a->nocc = 0;
	a->s = (i64 *)s;
	a->e = (i64 *)e;
	a->own = 0;
	a->xs = a->xe = NULL;
	a->virt = 0;
	for (int d = 0; d < g->nlead; d++)
	{
		c[d] = 0;
		base += pad[d] * g->stride[d];
	}
	for (i64 r = 0; r < ig.nrows; r++)
	{
		i64 k = ptr[r + 1] - ptr[r];
		if (k)
		{
			i64 w = base;
			for (int d = 0; d < g->nlead; d++)
			{
				w += c[d] * g->stride[d];
			}
			a->off[w] = ptr[r];
			a->cnt[w] = k;
			a->occ[a->nocc++] = w;   /* input rows ascend, and so do their work rows */
		}
		grid_next(&ig, c);
	}
}

/* Box dilation of a byte mask (0/1) over grid g along axis d (radius p), in place. */
static void mask_dilate_axis(uint8_t *m, const grid_t *g, int d, i64 p)
{
	i64 n = g->shape[d], st = g->stride[d], outer;
	uint8_t *tmp;
	if (p <= 0 || n <= 1)
	{
		return;
	}
	outer = g->nrows / (n * st);
	if (st >= 16)
	{
		/* lanes contiguous in k: a sliding count of the window [i - p, i + p] per lane */
		uint8_t *src = (uint8_t *)xmalloc(sz_arr((size_t)st, n));
		uint16_t *cnt = (uint16_t *)xmalloc(sz_arr(sizeof(uint16_t), st));
		for (i64 o = 0; o < outer; o++)
		{
			uint8_t *b = m + o * n * st;
			memcpy(src, b, (size_t)(n * st));
			memset(cnt, 0, sizeof(uint16_t) * (size_t)st);
			for (i64 i = 0; i < imin(p, n); i++)
			{
				const uint8_t *r = src + i * st;
				for (i64 k = 0; k < st; k++)
				{
					cnt[k] += r[k];
				}
			}
			for (i64 i = 0; i < n; i++)
			{
				uint8_t *dst = b + i * st;
				if (i + p < n)
				{
					const uint8_t *r = src + (i + p) * st;
					for (i64 k = 0; k < st; k++)
					{
						cnt[k] += r[k];
					}
				}
				if (i - p - 1 >= 0)
				{
					const uint8_t *r = src + (i - p - 1) * st;
					for (i64 k = 0; k < st; k++)
					{
						cnt[k] -= r[k];
					}
				}
				for (i64 k = 0; k < st; k++)
				{
					dst[k] = (uint8_t)(cnt[k] != 0);
				}
			}
		}
		free(src);
		free(cnt);
		return;
	}
	tmp = (uint8_t *)xmalloc(sz_arr(1, n));
	for (i64 o = 0; o < outer; o++)
	{
		for (i64 k = 0; k < st; k++)
		{
			uint8_t *b = m + o * n * st + k;
			i64 last = -(p + 1), next = n + p + 1;
			for (i64 i = 0; i < n; i++)
			{
				if (b[i * st])
				{
					last = i;
				}
				tmp[i] = (uint8_t)(i - last <= p);
			}
			for (i64 i = n - 1; i >= 0; i--)
			{
				if (b[i * st])
				{
					next = i;
				}
				b[i * st] = (uint8_t)(tmp[i] | (next - i <= p));
			}
		}
	}
	free(tmp);
}

/* Border rule "ignore" of erosion with an extent: the outside of the extent within the
 * element's reach (rows of the work grid outside the extent, and the bands [x0 - padu, x0)
 * and [x1, x1 + padu)) counts as foreground.  The rows that change are written to the
 * store's side storage (the input runs stay borrowed); every whole outside row shares one
 * stored run.  With origin (the element contains the origin) the erosion stays inside the
 * input, so only outside rows within the lead reach of an occupied row get a run, and the
 * bands only rows within that reach of a row whose first (last) run starts (ends) within
 * the x reach xr of the edge; with centred (every element row spans x = 0) no band run is
 * added at all: a window that leaves the extent in some row also covers the extent's edge
 * cell of that row, so only a run touching the edge is extended.  Without the origin every
 * outside row and band is added.  Returns 1 when the store changed. */
static int rs_pad_ignore(rs_t *a, const grid_t *g, const i64 *ishape, const i64 *off,
	const i64 *pad, i64 x0, i64 x1, i64 padu, i64 xr, int origin, int centred, int virt,
	const i64 *own)
{
	i64 nrows = g->nrows, nchg = 0, side = 0, nfull = 0, nnear = 0;
	int nl = g->nlead, anylead = 0, bands;
	uint8_t *in, *full, *bl = NULL, *br = NULL, *fl;
	i64 *chg, *soff, *near, *fullr;
	if (x1 <= x0)
	{
		return 0;
	}
	for (int d = 0; d < nl; d++)
	{
		if (ishape[d] <= 0)
		{
			return 0;
		}
		if (pad[d] > 0)
		{
			anylead = 1;
		}
	}
	if (padu <= 0 && !anylead)
	{
		return 0;
	}
	/* in: 0 outside the extent; inside 2 within the lead reach of its edge (the only rows
	 * that reach an outside row), 3 within twice that, 1 deeper */
	in = (uint8_t *)xcalloc((size_t)nrows + 1, 1);
	near = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	{
		int L = nl - 1;
		i64 n = ishape[L], st = g->stride[L], nout = 1, c[MAXLEAD];
		uint8_t *lane = (uint8_t *)xmalloc(sz_arr(1, n + 1));
		for (int d = 0; d < L; d++)
		{
			nout *= ishape[d];
			c[d] = 0;
		}
		for (i64 i = 0; i < n; i++)
		{
			i64 dist = imin(i, n - 1 - i);
			lane[i] = (uint8_t)(dist < pad[L] ? 2 : dist < 2 * pad[L] ? 3 : 1);
		}
		for (i64 o = 0; o < nout; o++)
		{
			i64 w = off[L] * st;
			int lv = 1;
			uint8_t *dst;
			for (int d = 0; d < L; d++)
			{
				i64 dist = imin(c[d], ishape[d] - 1 - c[d]);
				w += (c[d] + off[d]) * g->stride[d];
				if (dist < pad[d])
				{
					lv = 2;
				}
				else if (dist < 2 * pad[d] && lv == 1)
				{
					lv = 3;
				}
			}
			dst = in + w;
			if (lv == 2)
			{
				for (i64 i = 0; i < n; i++)
				{
					dst[i * st] = 2;
					near[nnear++] = w + i * st;
				}
			}
			else if (lv == 3)
			{
				for (i64 i = 0; i < n; i++)
				{
					dst[i * st] = (uint8_t)(lane[i] == 2 ? 2 : 3);
				}
			}
			else
			{
				for (i64 i = 0; i < n; i++)
				{
					dst[i * st] = lane[i];
				}
			}
			if (lv != 2)
			{
				for (i64 i = 0; i < n; i++)
				{
					if (lane[i] == 2)
					{
						near[nnear++] = w + i * st;
					}
				}
			}
			for (int d = L - 1; d >= 0; d--)
			{
				if (++c[d] < ishape[d])
				{
					break;
				}
				c[d] = 0;
			}
		}
		free(lane);
	}
	full = (uint8_t *)xcalloc((size_t)nrows + 1, 1);
	if (!origin)
	{
		/* every outside row within the lead reach of the extent */
		i64 c[MAXLEAD];
		grid_coords(g, 0, c);
		for (i64 r = 0; r < nrows; r++)
		{
			int ok = !in[r];
			for (int d = 0; d < nl && ok; d++)
			{
				ok = c[d] >= off[d] - pad[d] && c[d] < off[d] + ishape[d] + pad[d];
			}
			full[r] = (uint8_t)ok;
			grid_next(g, c);
		}
	}
	else if (anylead)
	{
		/* seeds: the rows (near the edge) where a point of the extent can survive at all.
		 * own[0], own[1] = lower bounds (units) of how far the element's own row (lead
		 * offset 0) reaches to the left and to the right: a point p survives only inside a
		 * run [s, e) (the edge runs unbounded on the edge's side) with s + own[0] <= p and
		 * p + own[1] < e.  own[2 + 2d], own[3 + 2d] = (a, t): the element has rows holding
		 * x = 0 at every lead offset k e_d, |k| <= a, each needing a run longer than t; so
		 * a seed also needs every row r + k e_d inside the extent to hold such a run (or a
		 * run touching an x edge).  Lower bounds all: fewer seeds would be wrong, more only
		 * slower. */
		int nt = nthreads_for(nnear / 64);
		i64 sl = imax(own[0], 0), sr = imax(own[1], 0);
		i64 i;
#pragma omp parallel for schedule(static) num_threads(nt)
		for (i = 0; i < nnear; i++)
		{
			i64 r = near[i], n = a->cnt[r];
			const i64 *ss, *ee;
			int ok = 0;
			if (!n)
			{
				continue;
			}
			ss = rs_sp(a, r);
			ee = rs_ep(a, r);
			for (i64 k = 0; k < n && !ok; k++)
			{
				i64 lo = ss[k] <= x0 ? x0 : ss[k] + sl;
				i64 hi = ee[k] >= x1 ? x1 : ee[k] - sr;
				ok = hi > lo;
			}
			full[r] = (uint8_t)ok;
		}
		{
			/* the lines: checked per seed, with a memo per bound t (1 ok, 2 not) */
			uint8_t *memo[MAXLEAD] = {NULL};
			for (int d = 0; d < nl; d++)
			{
				if (own[2 + 2 * d] <= 0)
				{
					continue;
				}
				for (int d2 = 0; d2 < d && !memo[d]; d2++)
				{
					if (memo[d2] && own[3 + 2 * d2] == own[3 + 2 * d])
					{
						memo[d] = memo[d2];
					}
				}
				if (!memo[d])
				{
					memo[d] = (uint8_t *)xcalloc((size_t)nrows + 1, 1);
				}
			}
			for (i64 i = 0; i < nnear; i++)
			{
				i64 r = near[i];
				if (!full[r])
				{
					continue;
				}
				for (int d = 0; d < nl && full[r]; d++)
				{
					i64 ad = imin(own[2 + 2 * d], pad[d]), td = own[3 + 2 * d], st = g->stride[d];
					uint8_t *mm = memo[d];
					for (i64 k = 1; k <= ad && full[r]; k++)
					{
						for (int sg = -1; sg <= 1; sg += 2)
						{
							i64 q = r + sg * k * st, n;
							if (!in[q])
							{
								continue;   /* outside: foreground */
							}
							if (!mm[q])
							{
								const i64 *ss = rs_sp(a, q), *ee = rs_ep(a, q);
								int ok = 0;
								n = a->cnt[q];
								for (i64 k2 = 0; k2 < n && !ok; k2++)
								{
									ok = ss[k2] <= x0 || ee[k2] >= x1 || ee[k2] - ss[k2] > td;
								}
								mm[q] = (uint8_t)(ok ? 1 : 2);
							}
							if (mm[q] == 2)
							{
								full[r] = 0;
								break;
							}
						}
					}
				}
			}
			for (int d = 0; d < nl; d++)
			{
				int shared = 0;
				for (int d2 = d + 1; d2 < nl; d2++)
				{
					shared |= memo[d2] == memo[d];
				}
				if (!shared)
				{
					free(memo[d]);
				}
			}
		}
		for (int d = 0; d < nl; d++)
		{
			mask_dilate_axis(full, g, d, pad[d]);
		}
		for (i64 r = 0; r < nrows; r++)
		{
			full[r] &= (uint8_t)(in[r] == 0);
		}
	}
	free(near);
	fullr = mask_rows(full, nrows, &nfull);   /* frees the mask */
	bands = padu > 0 && (!origin || !centred);
	virt = virt && !bands && padu > 0;
	if (virt && !nfull)
	{
		/* the virtual edge mapping moves only runs touching an x edge: without one (and
		 * without outside rows) the store reads the same without it, and the kernels keep
		 * their plain loops */
		int touch = 0;
		for (i64 i = 0; i < a->nocc && !touch; i++)
		{
			i64 r = a->occ[i], n = a->cnt[r];
			if (n)
			{
				touch = rs_sp(a, r)[0] <= x0 || rs_ep(a, r)[n - 1] >= x1;
			}
		}
		virt = touch;
	}
	if (virt)
	{
		/* the kernels that read this store extend the edge runs as they read them */
		a->virt = 1;
		a->vx0 = x0;
		a->vx1 = x1;
		a->vpad = padu;
	}
	if (bands)
	{
		bl = (uint8_t *)xcalloc((size_t)nrows + 1, 1);
		br = (uint8_t *)xcalloc((size_t)nrows + 1, 1);
		if (!origin)
		{
			memcpy(bl, in, (size_t)nrows);
			memcpy(br, in, (size_t)nrows);
		}
		else
		{
			for (i64 i = 0; i < a->nocc; i++)
			{
				i64 r = a->occ[i], n = a->cnt[r];
				bl[r] = (uint8_t)(rs_sp(a, r)[0] < x0 + xr);
				br[r] = (uint8_t)(rs_ep(a, r)[n - 1] > x1 - xr);
			}
			if (anylead)
			{
				for (int d = 0; d < nl; d++)
				{
					mask_dilate_axis(bl, g, d, pad[d]);
					mask_dilate_axis(br, g, d, pad[d]);
				}
				for (i64 r = 0; r < nrows; r++)
				{
					bl[r] &= (uint8_t)(in[r] != 0);
					br[r] &= (uint8_t)(in[r] != 0);
				}
			}
		}
	}
	/* changed rows of the extent: side storage after the shared whole-row run (slot 0);
	 * fl: 1 add a left band run, 2 add a right one, 4 extend the first run, 8 the last */
	chg = (i64 *)xmalloc(sz_arr(sizeof(i64), padu > 0 && !virt ? nrows + 1 : 1));
	soff = NULL;
	fl = NULL;
	side = 1;
	if (padu > 0 && !virt)
	{
		soff = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
		fl = (uint8_t *)xmalloc(sz_arr(1, nrows + 1));
	}
	for (i64 r = 0; r < nrows && fl; r++)
	{
		if (in[r])
		{
			i64 n = a->cnt[r];
			int tl = 0, tr = 0, f = 0;
			if (n)
			{
				tl = rs_sp(a, r)[0] <= x0;
				tr = rs_ep(a, r)[n - 1] >= x1;
			}
			if (bl && bl[r] && !tl)
			{
				f |= 1;
			}
			if (br && br[r] && !tr)
			{
				f |= 2;
			}
			if (tl && (!bl || bl[r]))
			{
				f |= 4;
			}
			if (tr && (!br || br[r]))
			{
				f |= 8;
			}
			if (f)
			{
				chg[nchg++] = r;
				fl[r] = (uint8_t)f;
				soff[r] = side;
				side += n + (f & 1) + ((f >> 1) & 1);
			}
		}
	}
	free(bl);
	free(br);
	free(in);
	if (!nchg && !nfull)
	{
		free(fullr);
		free(chg);
		free(soff);
		free(fl);
		return 0;
	}
	a->xs = (i64 *)xmalloc(sz_arr(sizeof(i64), side));
	a->xe = (i64 *)xmalloc(sz_arr(sizeof(i64), side));
	a->xs[0] = x0 - padu;
	a->xe[0] = x1 + padu;
	{
		int nt = nthreads_for(side);
		i64 i;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt)
		for (i = 0; i < nchg; i++)
		{
			i64 r = chg[i], n = a->cnt[r], q = soff[r], k = 0;
			int f = fl[r];
			const i64 *ss = NULL, *ee = NULL;
			i64 *ds = a->xs + q, *de = a->xe + q;
			if (n)
			{
				ss = rs_sp(a, r);
				ee = rs_ep(a, r);
			}
			if (f & 1)
			{
				ds[k] = x0 - padu;
				de[k] = x0;
				k++;
			}
			if (n)
			{
				memcpy(ds + k, ss, sizeof(i64) * (size_t)n);
				memcpy(de + k, ee, sizeof(i64) * (size_t)n);
				if (f & 4)
				{
					ds[k] = x0 - padu;
				}
				if (f & 8)
				{
					de[k + n - 1] = x1 + padu;
				}
				k += n;
			}
			if (f & 2)
			{
				ds[k] = x1;
				de[k] = x1 + padu;
				k++;
			}
		}
	}
	{
		/* occupied rows: merge of the old list, the changed rows and the whole rows (all
		 * ascending; a changed row may be new, a whole row always is) */
		i64 *occ = (i64 *)xmalloc(sz_arr(sizeof(i64), a->nocc + nchg + nfull + 1));
		i64 i = 0, j = 0, k = 0, n = 0;
		for (i64 q = 0; q < nchg; q++)
		{
			i64 r = chg[q];
			a->cnt[r] += (fl[r] & 1) + ((fl[r] >> 1) & 1);
			a->off[r] = ~soff[r];
		}
		for (i64 q = 0; q < nfull; q++)
		{
			a->cnt[fullr[q]] = 1;
			a->off[fullr[q]] = ~(i64)0;
		}
		while (i < a->nocc || j < nchg || k < nfull)
		{
			i64 r = INT64_MAX;
			if (i < a->nocc)
			{
				r = a->occ[i];
			}
			if (j < nchg && chg[j] < r)
			{
				r = chg[j];
			}
			if (k < nfull && fullr[k] < r)
			{
				r = fullr[k];
			}
			i += i < a->nocc && a->occ[i] == r;
			j += j < nchg && chg[j] == r;
			k += k < nfull && fullr[k] == r;
			occ[n++] = r;
		}
		free(a->occ);
		a->occ = occ;
		a->nocc = n;
	}
	free(chg);
	free(soff);
	free(fl);
	free(fullr);
	return 1;
}

/* Chunked row output: rows [b[c], b[c+1]) of chunk c write into v[c]; cnt[r] per row. */
typedef struct
{
	i64 nch;
	i64 *b;
	vec2_t *v;
} chunks_t;

static void chunks_init(chunks_t *ch, i64 nrows, i64 nch)
{
	if (nch < 1)
	{
		nch = 1;
	}
	if (nch > nrows && nrows > 0)
	{
		nch = nrows;
	}
	ch->nch = nch;
	ch->b = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	for (i64 c = 0; c <= nch; c++)
	{
		ch->b[c] = (nrows * c) / nch;
	}
	ch->v = (vec2_t *)xcalloc((size_t)nch, sizeof(vec2_t));
}

/* Turn chunk outputs into an owned store (copies into one contiguous array).  Chunk c
 * covers the candidate rows cand[b[c] .. b[c+1]); cand is taken over (freed or kept as
 * the occupied-row list). */
static void rs_from_chunks(rs_t *o, i64 nrows, chunks_t *ch, i64 *cnt, i64 *cand,
	i64 ncand, int nt)
{
	i64 *base = (i64 *)xmalloc(sz_arr(sizeof(i64), ch->nch + 1));
	i64 tot = 0, k = 0;
	for (i64 c = 0; c < ch->nch; c++)
	{
		base[c] = tot;
		tot += ch->v[c].n;
	}
	base[ch->nch] = tot;
	o->nrows = nrows;
	o->cnt = cnt;
	o->off = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	o->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	o->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	o->own = 1;
	o->xs = o->xe = NULL;
	o->virt = 0;
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < ch->nch; c++)
	{
		i64 p = base[c];
		if (ch->v[c].n)
		{
			memcpy(o->s + p, ch->v[c].s, sizeof(i64) * (size_t)ch->v[c].n);
			memcpy(o->e + p, ch->v[c].e, sizeof(i64) * (size_t)ch->v[c].n);
		}
		for (i64 i = ch->b[c]; i < ch->b[c + 1]; i++)
		{
			o->off[cand[i]] = p;
			p += cnt[cand[i]];
		}
		v2_free(&ch->v[c]);
	}
	for (i64 i = 0; i < ncand; i++)
	{
		if (cnt[cand[i]])
		{
			cand[k++] = cand[i];
		}
	}
	o->occ = cand;
	o->nocc = k;
	free(base);
	free(ch->b);
	free(ch->v);
}

static i64 chunk_count(i64 nrows, int nt)
{
	i64 c = (i64)nt * 16;
	if (nt <= 1)
	{
		c = 1;
	}
	if (c > nrows)
	{
		c = nrows;
	}
	if (c < 1)
	{
		c = 1;
	}
	return c;
}

/* ------------------------------------------------------------ list kernels --- */
/* union of two sorted, internally disjoint lists shifted by da / db */
static void merge_union(const i64 *as, const i64 *ae, i64 na, i64 da, const i64 *bs,
	const i64 *be, i64 nb, i64 db, vec2_t *o)
{
	i64 i = 0, j = 0, cs = 0, ce = 0;
	int have = 0;
	v2_reserve(o, na + nb);
	while (i < na || j < nb)
	{
		i64 s, e;
		if (j >= nb || (i < na && as[i] + da <= bs[j] + db))
		{
			s = as[i] + da;
			e = ae[i] + da;
			i++;
		}
		else
		{
			s = bs[j] + db;
			e = be[j] + db;
			j++;
		}
		if (!have)
		{
			cs = s;
			ce = e;
			have = 1;
		}
		else if (s <= ce)
		{
			if (e > ce)
			{
				ce = e;
			}
		}
		else
		{
			o->s[o->n] = cs;
			o->e[o->n] = ce;
			o->n++;
			cs = s;
			ce = e;
		}
	}
	if (have)
	{
		o->s[o->n] = cs;
		o->e[o->n] = ce;
		o->n++;
	}
}

static void merge_inter(const i64 *as, const i64 *ae, i64 na, i64 da, const i64 *bs,
	const i64 *be, i64 nb, i64 db, vec2_t *o)
{
	i64 i = 0, j = 0;
	v2_reserve(o, na + nb);
	while (i < na && j < nb)
	{
		i64 a0 = as[i] + da, a1 = ae[i] + da, b0 = bs[j] + db, b1 = be[j] + db;
		i64 lo = imax(a0, b0), hi = imin(a1, b1);
		if (hi > lo)
		{
			o->s[o->n] = lo;
			o->e[o->n] = hi;
			o->n++;
		}
		if (a1 < b1)
		{
			i++;
		}
		else
		{
			j++;
		}
	}
}

/* a minus b */
static void merge_diff(const i64 *as, const i64 *ae, i64 na, const i64 *bs, const i64 *be,
	i64 nb, vec2_t *o)
{
	i64 j = 0;
	v2_reserve(o, na + nb);
	for (i64 i = 0; i < na; i++)
	{
		i64 s = as[i], e = ae[i];
		while (j < nb && be[j] <= s)
		{
			j++;
		}
		i64 k = j;
		while (k < nb && bs[k] < e)
		{
			if (bs[k] > s)
			{
				o->s[o->n] = s;
				o->e[o->n] = bs[k];
				o->n++;
			}
			if (be[k] > s)
			{
				s = be[k];
			}
			if (s >= e)
			{
				break;
			}
			k++;
		}
		if (e > s)
		{
			o->s[o->n] = s;
			o->e[o->n] = e;
			o->n++;
		}
	}
}

/* symmetric difference of two sorted, internally disjoint lists shifted by da / db;
 * pieces that touch are joined (normal form) */
static void merge_xor(const i64 *as, const i64 *ae, i64 na, i64 da, const i64 *bs,
	const i64 *be, i64 nb, i64 db, vec2_t *o)
{
	i64 i = 0, j = 0, cs = 0, n0;
	int ina = 0, inb = 0;
	v2_reserve(o, na + nb + 1);
	n0 = o->n;
	while (i < na || j < nb)
	{
		i64 xa = INT64_MAX, xb = INT64_MAX, x;
		int before, after;
		if (i < na)
		{
			xa = (ina ? ae[i] : as[i]) + da;
		}
		if (j < nb)
		{
			xb = (inb ? be[j] : bs[j]) + db;
		}
		x = imin(xa, xb);
		before = ina ^ inb;
		if (xa == x)
		{
			if (ina)
			{
				ina = 0;
				i++;
			}
			else
			{
				ina = 1;
			}
		}
		if (xb == x)
		{
			if (inb)
			{
				inb = 0;
				j++;
			}
			else
			{
				inb = 1;
			}
		}
		after = ina ^ inb;
		if (!before && after)
		{
			if (o->n > n0 && o->e[o->n - 1] == x)
			{
				o->n--;
				cs = o->s[o->n];
			}
			else
			{
				cs = x;
			}
		}
		else if (before && !after)
		{
			o->s[o->n] = cs;
			o->e[o->n] = x;
			o->n++;
		}
	}
}

static void merge_op(int op, const i64 *as, const i64 *ae, i64 na, i64 da, const i64 *bs,
	const i64 *be, i64 nb, i64 db, vec2_t *o)
{
	if (op == OP_UNION)
	{
		merge_union(as, ae, na, da, bs, be, nb, db, o);
	}
	else if (op == OP_INTER)
	{
		merge_inter(as, ae, na, da, bs, be, nb, db, o);
	}
	else if (op == OP_XOR)
	{
		merge_xor(as, ae, na, da, bs, be, nb, db, o);
	}
	else
	{
		merge_diff(as, ae, na, bs, be, nb, o);
	}
}

/* ----------------------------------------------------------- store operations --- */
/* out row r = op(A row r - oA shifted by dxA, B row r - oB shifted by dxB) */
static void rs_pair(rs_t *o, const grid_t *g, const rs_t *A, const i64 *oA, i64 dxA,
	const rs_t *B, const i64 *oB, i64 dxB, int op)
{
	i64 nrows = g->nrows;
	i64 *cnt = (i64 *)xcalloc((size_t)nrows, sizeof(i64));
	i64 dA = grid_delta(g, oA), dB = grid_delta(g, oB);
	uint8_t *mask = (uint8_t *)xcalloc((size_t)nrows + 8, 1);
	i64 ncand, *cand;
	int nt;
	chunks_t ch;
	/* candidate rows: where a shifted occupied row of A (and of B for union / difference)
	 * lands; intersection needs both, so A's suffice */
	mark_shifted(mask, g, A, oA, 1);
	if (op != OP_INTER)
	{
		mark_shifted(mask, g, B, oB, 1);
	}
	cand = mask_rows(mask, nrows, &ncand);
	nt = nthreads_for((ncand * 4 + rs_total(A) + rs_total(B)) / RUNS_GRAIN);
	chunks_init(&ch, ncand, chunk_count(ncand, nt));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < ch.nch; c++)
	{
		vec2_t *v = &ch.v[c];
		i64 cc[MAXLEAD];
		i64 prev = -2;
		v2_init(v, 64);
		for (i64 ci = ch.b[c]; ci < ch.b[c + 1]; ci++)
		{
			i64 r = cand[ci];
			i64 ra, rb, na = 0, nb = 0, before = v->n;
			if (r == prev + 1)
			{
				grid_next(g, cc);
			}
			else
			{
				grid_coords(g, r, cc);
			}
			prev = r;
			ra = grid_move(g, cc, r, oA, dA, -1);
			rb = grid_move(g, cc, r, oB, dB, -1);
			if (ra >= 0)
			{
				na = A->cnt[ra];
			}
			if (rb >= 0)
			{
				nb = B->cnt[rb];
			}
			if (op == OP_INTER && (na == 0 || nb == 0))
			{
				continue;
			}
			if (op != OP_INTER && na == 0 && nb == 0)
			{
				continue;
			}
			{
				const i64 *as = NULL, *ae = NULL, *bs = NULL, *be = NULL;
				if (na)
				{
					as = rs_sp(A, ra);
					ae = rs_ep(A, ra);
				}
				if (nb)
				{
					bs = rs_sp(B, rb);
					be = rs_ep(B, rb);
				}
				merge_op(op, as, ae, na, dxA, bs, be, nb, dxB, v);
			}
			cnt[r] = v->n - before;
		}
	}
	rs_from_chunks(o, nrows, &ch, cnt, cand, ncand, nt);
}

/* widen (dilate) or shrink (erode) every run along x by [lo, hi] */
static void rs_x(rs_t *o, const grid_t *g, const rs_t *A, i64 lo, i64 hi, int erode)
{
	i64 nrows = g->nrows;
	i64 *cnt = (i64 *)xcalloc((size_t)nrows, sizeof(i64));
	i64 ncand = A->nocc;
	i64 *cand = (i64 *)xmalloc(sz_arr(sizeof(i64), ncand + 1));
	int nt = nthreads_for((ncand * 4 + rs_total(A)) / RUNS_GRAIN);
	chunks_t ch;
	memcpy(cand, A->occ, sizeof(i64) * (size_t)ncand);
	chunks_init(&ch, ncand, chunk_count(ncand, nt));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < ch.nch; c++)
	{
		vec2_t *v = &ch.v[c];
		v2_init(v, 64);
		for (i64 ci = ch.b[c]; ci < ch.b[c + 1]; ci++)
		{
			i64 r = cand[ci];
			i64 n = A->cnt[r], before = v->n;
			const i64 *as = rs_sp(A, r), *ae = rs_ep(A, r);
			i64 fs, le;
			rs_ends(A, as, ae, n, &fs, &le);
			v2_reserve(v, n);
			if (erode)
			{
				for (i64 i = 0; i < n; i++)
				{
					i64 s = (i ? as[i] : fs) - lo, e = (i + 1 < n ? ae[i] : le) - hi;
					if (e > s)
					{
						v->s[v->n] = s;
						v->e[v->n] = e;
						v->n++;
					}
				}
			}
			else
			{
				i64 cs = fs + lo, ce = (n > 1 ? ae[0] : le) + hi;
				for (i64 i = 1; i < n; i++)
				{
					i64 s = as[i] + lo, e = (i + 1 < n ? ae[i] : le) + hi;
					if (s <= ce)
					{
						if (e > ce)
						{
							ce = e;
						}
					}
					else
					{
						v->s[v->n] = cs;
						v->e[v->n] = ce;
						v->n++;
						cs = s;
						ce = e;
					}
				}
				v->s[v->n] = cs;
				v->e[v->n] = ce;
				v->n++;
			}
			cnt[r] = v->n - before;
		}
	}
	rs_from_chunks(o, nrows, &ch, cnt, cand, ncand, nt);
}

/* thread scratch for the row-set factor */
typedef struct
{
	vec2_t a, b;
	i64 *bnd, *bnd2;
	i64 nb_cap;
} scratch_t;

/* Union of all lists in sc->a (boundaries bnd[0..k]) by a tree of pairwise unions;
 * result appended to out. */
static void tree_union(scratch_t *sc, i64 k, vec2_t *out)
{
	vec2_t *src = &sc->a, *dst = &sc->b;
	i64 *bs = sc->bnd, *bd = sc->bnd2;
	while (k > 1)
	{
		i64 nk = 0;
		dst->n = 0;
		v2_reserve(dst, src->n);
		for (i64 i = 0; i < k; i += 2)
		{
			bd[nk] = dst->n;
			if (i + 1 < k)
			{
				merge_union(src->s + bs[i], src->e + bs[i], bs[i + 1] - bs[i], 0,
					src->s + bs[i + 1], src->e + bs[i + 1], bs[i + 2] - bs[i + 1], 0, dst);
			}
			else
			{
				i64 m = bs[i + 1] - bs[i];
				memcpy(dst->s + dst->n, src->s + bs[i], sizeof(i64) * (size_t)m);
				memcpy(dst->e + dst->n, src->e + bs[i], sizeof(i64) * (size_t)m);
				dst->n += m;
			}
			nk++;
		}
		bd[nk] = dst->n;
		{
			vec2_t *t = src;
			i64 *tb = bs;
			src = dst;
			dst = t;
			bs = bd;
			bd = tb;
		}
		k = nk;
	}
	v2_reserve(out, src->n);
	memcpy(out->s + out->n, src->s, sizeof(i64) * (size_t)src->n);
	memcpy(out->e + out->n, src->e, sizeof(i64) * (size_t)src->n);
	out->n += src->n;
}

/* one erosion row of rs_rows: the shrunk first row (srow[0]) intersected with the others;
 * returns sc->a or sc->b.  ign: the border rule "ignore" (whole outside rows, the x
 * window); virt: the store maps its edge runs (read through rs_ends; galloping over the
 * edge pieces).  Both are constants at each call, so that a store without edge runs keeps
 * the plain merge */
RR_INLINE vec2_t *rs_rows_erode(scratch_t *sc, const rs_t *A, const i64 *srow, i64 m,
	const i64 *lo, const i64 *hi, i64 wx0, i64 wx1, const int ign, const int virt)
{
	vec2_t *cur = &sc->a, *nxt = &sc->b;
	i64 rr = srow[0];
	const i64 *as = rs_sp(A, rr), *ae = rs_ep(A, rr);
	i64 na = A->cnt[rr], fs, le;
	if (virt)
	{
		rs_ends(A, as, ae, na, &fs, &le);
	}
	else
	{
		fs = as[0];
		le = ae[na - 1];
	}
	cur->n = 0;
	v2_reserve(cur, na);
	for (i64 i = 0; i < na; i++)
	{
		i64 s, e;
		if (virt)
		{
			s = imax((i ? as[i] : fs) - lo[0], wx0);
			e = imin((i + 1 < na ? ae[i] : le) - hi[0], wx1);
		}
		else if (ign)
		{
			s = imax(as[i] - lo[0], wx0);
			e = imin(ae[i] - hi[0], wx1);
		}
		else
		{
			s = as[i] - lo[0];
			e = ae[i] - hi[0];
		}
		if (e > s)
		{
			cur->s[cur->n] = s;
			cur->e[cur->n] = e;
			cur->n++;
		}
	}
	for (i64 j = 1; j < m && cur->n; j++)
	{
		i64 q = srow[j];
		const i64 *bs, *be;
		i64 nb, ii = 0, jj = 0, bfs, ble;
		if (ign && A->off[q] == ~(i64)0)
		{
			/* a whole outside row of the border rule "ignore": it
			 * covers the extent after any shift within the reach */
			continue;
		}
		bs = rs_sp(A, q);
		be = rs_ep(A, q);
		nb = A->cnt[q];
		if (virt)
		{
			rs_ends(A, bs, be, nb, &bfs, &ble);
		}
		else
		{
			bfs = bs[0];
			ble = be[nb - 1];
		}
		i64 dl = lo[j], dh = hi[j];
		nxt->n = 0;
		v2_reserve(nxt, cur->n + nb);
		while (ii < cur->n && jj < nb)
		{
			i64 b0 = bs[jj] - dl, b1 = be[jj] - dh;
			i64 a0, a1, l2, h2;
			if (virt)
			{
				b0 = (jj ? bs[jj] : bfs) - dl;
				b1 = (jj + 1 < nb ? be[jj] : ble) - dh;
			}
			if (b1 <= b0)
			{
				jj++;
				continue;
			}
			a0 = cur->s[ii];
			a1 = cur->e[ii];
			if (virt && b1 <= a0 && jj + 1 < nb)
			{
				/* gallop over the runs of this row before a0 (few runs left
				 * in cur, many in the row: the edge pieces of "ignore") */
				i64 lo2 = jj, st2 = 1, hi2;
				while (jj + st2 < nb && (jj + st2 + 1 < nb ? be[jj + st2] : ble) - dh <= a0)
				{
					lo2 = jj + st2;
					st2 *= 2;
				}
				hi2 = imin(jj + st2, nb);
				while (hi2 - lo2 > 1)
				{
					i64 mid = (lo2 + hi2) / 2;
					if ((mid + 1 < nb ? be[mid] : ble) - dh <= a0)
					{
						lo2 = mid;
					}
					else
					{
						hi2 = mid;
					}
				}
				jj = hi2;
				continue;
			}
			if (virt && a1 <= b0 && ii + 1 < cur->n)
			{
				/* the same over the runs of cur before b0 (the edge run of a row
				 * is often the only run that its shrink leaves) */
				i64 lo2 = ii, st2 = 1, hi2;
				while (ii + st2 < cur->n && cur->e[ii + st2] <= b0)
				{
					lo2 = ii + st2;
					st2 *= 2;
				}
				hi2 = imin(ii + st2, cur->n);
				while (hi2 - lo2 > 1)
				{
					i64 mid = (lo2 + hi2) / 2;
					if (cur->e[mid] <= b0)
					{
						lo2 = mid;
					}
					else
					{
						hi2 = mid;
					}
				}
				ii = hi2;
				continue;
			}
			l2 = imax(a0, b0);
			h2 = imin(a1, b1);
			if (h2 > l2)
			{
				nxt->s[nxt->n] = l2;
				nxt->e[nxt->n] = h2;
				nxt->n++;
			}
			if (a1 < b1)
			{
				ii++;
			}
			else
			{
				jj++;
			}
		}
		{
			vec2_t *t = cur;
			cur = nxt;
			nxt = t;
		}
	}
	return cur;
}

/* row-set factor: rows (off[m][nlead], lo[m], hi[m]).  Erosion keeps only x in [wx0, wx1)
 * (what the rest of the term and the extent read; the border rule "ignore" would otherwise
 * carry pieces of the outside bands through every element row) */
static void rs_rows(rs_t *o, const grid_t *g, const rs_t *A, i64 m, const i64 *off,
	const i64 *lo, const i64 *hi, int erode, i64 wx0, i64 wx1, int ign)
{
	i64 nrows = g->nrows;
	i64 *cnt = (i64 *)xcalloc((size_t)nrows, sizeof(i64));
	int nt;
	chunks_t ch;
	int nl = g->nlead;
	i64 *dl = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	uint8_t *mask = (uint8_t *)xcalloc((size_t)nrows + 8, 1);
	i64 ncand, *cand;
	for (i64 j = 0; j < m; j++)
	{
		dl[j] = grid_delta(g, off + j * nl);
	}
	/* candidates: dilation -- every row an occupied row reaches; erosion -- rows whose
	 * first element row is occupied (all rows must be) */
	if (erode)
	{
		if (m > 0)
		{
			mark_shifted(mask, g, A, off, -1);
		}
	}
	else
	{
		for (i64 j = 0; j < m; j++)
		{
			mark_shifted(mask, g, A, off + j * nl, 1);
		}
	}
	cand = mask_rows(mask, nrows, &ncand);
	nt = nthreads_for((ncand * 4 + rs_total(A)) * (m / 4 + 1) / RUNS_GRAIN);
	chunks_init(&ch, ncand, chunk_count(ncand, nt));
#pragma omp parallel num_threads(nt)
	{
		scratch_t sc;
		i64 *srow = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
		v2_init(&sc.a, 256);
		v2_init(&sc.b, 256);
		sc.bnd = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 2));
		sc.bnd2 = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 2));
		i64 c;
#pragma omp for schedule(dynamic, 1)
		for (c = 0; c < ch.nch; c++)
		{
			vec2_t *v = &ch.v[c];
			i64 cc[MAXLEAD];
			i64 prev = -2;
			v2_init(v, 64);
			for (i64 ci = ch.b[c]; ci < ch.b[c + 1]; ci++)
			{
				i64 r = cand[ci];
				i64 before = v->n;
				if (r == prev + 1)
				{
					grid_next(g, cc);
				}
				else
				{
					grid_coords(g, r, cc);
				}
				prev = r;
				if (erode)
				{
					int ok = 1;
					for (i64 j = 0; j < m; j++)
					{
						i64 rr = grid_move(g, cc, r, off + j * nl, dl[j], 1);
						if (rr < 0 || A->cnt[rr] == 0)
						{
							ok = 0;
							break;
						}
						srow[j] = rr;
					}
					if (!ok)
					{
						continue;
					}
					/* start with the shrunk first row, intersect the others */
					{
						vec2_t *cur;
						if (A->virt)
						{
							cur = rs_rows_erode(&sc, A, srow, m, lo, hi, wx0, wx1, 1, 1);
						}
						else if (ign)
						{
							cur = rs_rows_erode(&sc, A, srow, m, lo, hi, wx0, wx1, 1, 0);
						}
						else
						{
							cur = rs_rows_erode(&sc, A, srow, m, lo, hi, wx0, wx1, 0, 0);
						}
						if (cur->n)
						{
							v2_reserve(v, cur->n);
							memcpy(v->s + v->n, cur->s, sizeof(i64) * (size_t)cur->n);
							memcpy(v->e + v->n, cur->e, sizeof(i64) * (size_t)cur->n);
							v->n += cur->n;
						}
					}
				}
				else
				{
					i64 k = 0;
					sc.a.n = 0;
					for (i64 j = 0; j < m; j++)
					{
						i64 rr = grid_move(g, cc, r, off + j * nl, dl[j], -1);
						i64 n, a, b, cs, ce;
						const i64 *as, *ae;
						if (rr < 0 || A->cnt[rr] == 0)
						{
							continue;
						}
						n = A->cnt[rr];
						as = rs_sp(A, rr);
						ae = rs_ep(A, rr);
						a = lo[j];
						b = hi[j];
						sc.bnd[k] = sc.a.n;
						v2_reserve(&sc.a, n);
						cs = as[0] + a;
						ce = ae[0] + b;
						for (i64 i = 1; i < n; i++)
						{
							i64 s = as[i] + a, e = ae[i] + b;
							if (s <= ce)
							{
								if (e > ce)
								{
									ce = e;
								}
							}
							else
							{
								sc.a.s[sc.a.n] = cs;
								sc.a.e[sc.a.n] = ce;
								sc.a.n++;
								cs = s;
								ce = e;
							}
						}
						sc.a.s[sc.a.n] = cs;
						sc.a.e[sc.a.n] = ce;
						sc.a.n++;
						k++;
					}
					if (k == 0)
					{
						continue;
					}
					sc.bnd[k] = sc.a.n;
					tree_union(&sc, k, v);
				}
				cnt[r] = v->n - before;
			}
		}
		v2_free(&sc.a);
		v2_free(&sc.b);
		free(sc.bnd);
		free(sc.bnd2);
		free(srow);
	}
	free(dl);
	rs_from_chunks(o, nrows, &ch, cnt, cand, ncand, nt);
}

/* ------------------------------------------------------------- program parse --- */
typedef struct
{
	int type;            /* 0 x, 1 line, 2 rows */
	i64 lo, hi;          /* x */
	i64 v[MAXLEAD], vx, nlo, nhi;   /* line */
	i64 m;               /* rows */
	const i64 *rows;     /* m * (nlead + 2): off..., lo, hi */
} factor_t;

typedef struct
{
	int nf;
	factor_t *f;
} term_t;

typedef struct
{
	int nt;
	term_t *t;
} prog_t;

static int prog_parse(prog_t *p, const i64 *a, i64 na, int nlead)
{
	i64 k = 0;
	if (na < 1)
	{
		return -1;
	}
	p->nt = (int)a[k++];
	p->t = (term_t *)xcalloc((size_t)p->nt, sizeof(term_t));
	for (int t = 0; t < p->nt; t++)
	{
		term_t *tm = &p->t[t];
		if (k >= na)
		{
			return -1;
		}
		tm->nf = (int)a[k++];
		tm->f = (factor_t *)xcalloc((size_t)(tm->nf + 1), sizeof(factor_t));
		for (int f = 0; f < tm->nf; f++)
		{
			factor_t *fc = &tm->f[f];
			if (k >= na)
			{
				return -1;
			}
			fc->type = (int)a[k++];
			if (fc->type == 0)
			{
				fc->lo = a[k++];
				fc->hi = a[k++];
			}
			else if (fc->type == 1)
			{
				for (int d = 0; d < nlead; d++)
				{
					fc->v[d] = a[k++];
				}
				fc->vx = a[k++];
				fc->nlo = a[k++];
				fc->nhi = a[k++];
			}
			else if (fc->type == 2)
			{
				fc->m = a[k++];
				fc->rows = a + k;
				k += fc->m * (nlead + 2);
			}
			else
			{
				return -1;
			}
			if (k > na)
			{
				return -1;
			}
		}
	}
	return 0;
}

static void prog_free(prog_t *p)
{
	for (int t = 0; t < p->nt; t++)
	{
		free(p->t[t].f);
	}
	free(p->t);
}

/* x reach (units) of every factor of a term, and lead reach per axis */
static void term_reach(const term_t *tm, int nlead, i64 *lead, i64 *xr)
{
	*xr = 0;
	for (int d = 0; d < nlead; d++)
	{
		lead[d] = 0;
	}
	for (int f = 0; f < tm->nf; f++)
	{
		const factor_t *fc = &tm->f[f];
		if (fc->type == 0)
		{
			*xr += imax(iabs(fc->lo), iabs(fc->hi));
		}
		else if (fc->type == 1)
		{
			i64 mm = imax(iabs(fc->nlo), iabs(fc->nhi));
			for (int d = 0; d < nlead; d++)
			{
				lead[d] += iabs(fc->v[d]) * mm;
			}
			*xr += iabs(fc->vx) * mm;
		}
		else
		{
			i64 ml[MAXLEAD] = {0}, mx = 0;
			for (i64 j = 0; j < fc->m; j++)
			{
				const i64 *rw = fc->rows + j * (nlead + 2);
				for (int d = 0; d < nlead; d++)
				{
					ml[d] = imax(ml[d], iabs(rw[d]));
				}
				mx = imax(mx, imax(iabs(rw[nlead]), iabs(rw[nlead + 1])));
			}
			for (int d = 0; d < nlead; d++)
			{
				lead[d] += ml[d];
			}
			*xr += mx;
		}
	}
}

/* ------------------------------------------------------------------ runs engine --- */
/* Apply one term to store A (work grid g); result in *o (owned). */
static void run_term(rs_t *o, const grid_t *g, const rs_t *A, const term_t *tm, int erode,
	int last, i64 x0, i64 x1)
{
	rs_t cur, nxt;
	int have = 0;
	i64 xlo = 0, xhi = 0;
	int anyx = 0;
	/* cur is set before every read (tracked by have); cleared so that compilers that cannot
	 * follow `have` (clang -Wconditional-uninitialized) see no uninitialised use */
	memset(&cur, 0, sizeof(cur));
	int nl = g->nlead;
	i64 sg = 1;
	if (erode)
	{
		sg = -1;
	}
	for (int f = 0; f < tm->nf; f++)
	{
		if (tm->f[f].type == 0)
		{
			xlo += tm->f[f].lo;
			xhi += tm->f[f].hi;
			anyx = 1;
		}
	}
	if (anyx)
	{
		rs_x(&cur, g, A, xlo, xhi, erode);
		have = 1;
	}
	for (int f = 0; f < tm->nf; f++)
	{
		const factor_t *fc = &tm->f[f];
		const rs_t *src = A;
		if (fc->type == 0)
		{
			continue;
		}
		if (have)
		{
			src = &cur;
		}
		if (fc->type == 1)
		{
			/* op of src(r - sg k v), k in [nlo, nhi], by doubling.  The shift by the first
			 * multiple nlo comes in the first pass (every intermediate row then lies within
			 * the reach of the input's rows: nothing is lost at the edge of the work grid
			 * when the output is not clipped), or with `last` in the last pass (every
			 * intermediate row then lies within the reach of the rows it serves: the
			 * padding of the border rule "ignore" is all that they read) */
			i64 count = fc->nhi - fc->nlo + 1;
			i64 o1[MAXLEAD], o2[MAXLEAD];
			int op = OP_UNION;
			i64 L = 1, b = 0;
			if (erode)
			{
				op = OP_INTER;
			}
			if (count == 1)
			{
				for (int d = 0; d < nl; d++)
				{
					o1[d] = sg * fc->nlo * fc->v[d];
				}
				rs_pair(&nxt, g, src, o1, sg * fc->nlo * fc->vx, src, o1,
					sg * fc->nlo * fc->vx, OP_UNION);
				if (have)
				{
					rs_free(&cur);
				}
				cur = nxt;
				have = 1;
			}
			while (L < count)
			{
				i64 step = imin(L, count - L);
				const rs_t *in = (L == 1) ? src : &cur;
				b = (last ? L + step == count : L == 1) ? fc->nlo : 0;
				for (int d = 0; d < nl; d++)
				{
					o1[d] = sg * b * fc->v[d];
					o2[d] = sg * (b + step) * fc->v[d];
				}
				rs_pair(&nxt, g, in, o1, sg * b * fc->vx, in, o2, sg * (b + step) * fc->vx,
					op);
				if (L > 1 || have)
				{
					rs_free(&cur);
				}
				cur = nxt;
				have = 1;
				L += step;
			}
		}
		else
		{
			i64 m = fc->m;
			i64 *off = (i64 *)xmalloc(sz_arr(sizeof(i64), i64_mul(m, nl) + 1));
			i64 *lo = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
			i64 *hi = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
			for (i64 j = 0; j < m; j++)
			{
				const i64 *rw = fc->rows + j * (nl + 2);
				for (int d = 0; d < nl; d++)
				{
					off[j * nl + d] = rw[d];
				}
				lo[j] = rw[nl];
				hi[j] = rw[nl + 1];
			}
			{
				/* x window of an erosion under "ignore": the extent widened by the x reach of
				 * the factors still to come */
				i64 wx0 = INT64_MIN / 4, wx1 = INT64_MAX / 4;
				if (last)
				{
					term_t rest = *tm;
					i64 ld[MAXLEAD], xr;
					rest.f = tm->f + f + 1;
					rest.nf = tm->nf - f - 1;
					term_reach(&rest, nl, ld, &xr);
					wx0 = x0 - xr;
					wx1 = x1 + xr;
				}
				rs_rows(&nxt, g, src, m, off, lo, hi, erode, wx0, wx1, last);
			}
			free(off);
			free(lo);
			free(hi);
			if (have)
			{
				rs_free(&cur);
			}
			cur = nxt;
			have = 1;
		}
	}
	if (!have)
	{
		/* empty term: the identity -> copy A */
		i64 z[MAXLEAD] = {0};
		rs_pair(&cur, g, A, z, 0, A, z, 0, OP_UNION);
	}
	*o = cur;
}

/* --------------------------------------------------------------------- emit --- */
/* Write store rows into output arrays.  clip: output rows are the input space (rows of g
 * shifted by -pad) with x clipped to [x0, x1); otherwise every grid row, keys = grid rows. */
static void emit_rs(rr_out_t *out, const grid_t *g, const rs_t *A, int clip,
	const i64 *ishape, const i64 *pad, i64 x0, i64 x1)
{
	grid_t ig;
	i64 nocc = A->nocc;
	i64 *key = (i64 *)xmalloc(sz_arr(sizeof(i64), nocc + 1));
	i64 *cnt = (i64 *)xmalloc(sz_arr(sizeof(i64), nocc + 1));
	i64 nout = g->nrows;
	i64 tot = 0;
	int nt = nthreads_for((nocc * 4 + rs_total(A)) / RUNS_GRAIN);
	if (clip)
	{
		grid_init(&ig, g->nlead, ishape);
		nout = ig.nrows;
	}
	/* occupied work rows ascend, and so do their output keys */
	i64 i;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (i = 0; i < nocc; i++)
	{
		i64 w = A->occ[i], n = A->cnt[w], k = 0;
		const i64 *as = rs_sp(A, w), *ae = rs_ep(A, w);
		key[i] = w;
		if (!clip)
		{
			cnt[i] = n;
			continue;
		}
		{
			i64 c[MAXLEAD], r = 0;
			grid_coords(g, w, c);
			for (int d = 0; d < g->nlead; d++)
			{
				i64 v = c[d] - pad[d];
				if (v < 0 || v >= ishape[d])
				{
					r = -1;
					break;
				}
				r += v * ig.stride[d];
			}
			key[i] = r;
			if (r < 0)
			{
				cnt[i] = 0;
				continue;
			}
		}
		for (i64 j = 0; j < n; j++)
		{
			if (imin(ae[j], x1) > imax(as[j], x0))
			{
				k++;
			}
		}
		cnt[i] = k;
	}
	/* row index over the output grid (occupied rows ascend, and so do their keys) */
	out->ptr = (i64 *)xmalloc(sz_arr(sizeof(i64), nout + 1));
	{
		i64 r = 0;
		for (i64 i = 0; i < nocc; i++)
		{
			if (key[i] < 0)
			{
				continue;
			}
			while (r <= key[i])
			{
				out->ptr[r++] = tot;
			}
			tot += cnt[i];
		}
		while (r <= nout)
		{
			out->ptr[r++] = tot;
		}
	}
	out->n = tot;
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
#pragma omp parallel for schedule(static) num_threads(nt)
	for (i = 0; i < nocc; i++)
	{
		i64 w = A->occ[i], n, p;
		const i64 *as, *ae;
		if (!cnt[i])
		{
			continue;
		}
		p = out->ptr[key[i]];
		n = A->cnt[w];
		as = rs_sp(A, w);
		ae = rs_ep(A, w);
		for (i64 j = 0; j < n; j++)
		{
			i64 s = as[j], e = ae[j];
			if (clip)
			{
				s = imax(s, x0);
				e = imin(e, x1);
				if (e <= s)
				{
					continue;
				}
			}
			out->s[p] = s;
			out->e[p] = e;
			p++;
		}
	}
	free(key);
	free(cnt);
}

/* ---------------------------------------------------------------- bit engine --- */
typedef struct
{
	i64 nrows, nw;
	u64 *w;
} bits_t;

static void bits_alloc(bits_t *b, i64 nrows, i64 nw, int zero)
{
	b->nrows = nrows;
	b->nw = nw;
	if (zero)
	{
		b->w = (u64 *)xcalloc((size_t)(nrows * nw + 1), sizeof(u64));
	}
	else
	{
		b->w = (u64 *)xmalloc(sz_arr(sizeof(u64), nrows * nw + 1));
	}
}

static inline void bits_set_range(u64 *row, i64 a, i64 b)
{
	i64 wa, wb;
	if (b <= a)
	{
		return;
	}
	wa = a >> 6;
	wb = (b - 1) >> 6;
	if (wa == wb)
	{
		u64 m = (~(u64)0) << (a & 63);
		u64 m2 = (~(u64)0) >> (63 - ((b - 1) & 63));
		row[wa] |= m & m2;
		return;
	}
	row[wa] |= (~(u64)0) << (a & 63);
	for (i64 w = wa + 1; w < wb; w++)
	{
		row[w] = ~(u64)0;
	}
	row[wb] |= (~(u64)0) >> (63 - ((b - 1) & 63));
}

/* word w of (row shifted towards higher bit indices by `sh` bits); outside = 0 */
static inline u64 shifted_word(const u64 *row, i64 nw, i64 w, i64 sh)
{
	i64 q = fdiv(sh, 64);
	int b = (int)(sh - q * 64);
	i64 i = w - q;
	u64 lo = 0, hi = 0;
	if (i >= 0 && i < nw)
	{
		hi = row[i];
	}
	if (b == 0)
	{
		return hi;
	}
	if (i - 1 >= 0 && i - 1 < nw)
	{
		lo = row[i - 1];
	}
	return (hi << b) | (lo >> (64 - b));
}

/* t = row shifted by sh bits (outside = 0) */
RR_INLINE void row_shift_body(u64 *restrict t, const u64 *restrict s, i64 nw, i64 sh)
{
	i64 q = fdiv(sh, 64);
	int b = (int)(sh - q * 64);
	if (b == 0)
	{
		for (i64 w = 0; w < nw; w++)
		{
			i64 i = w - q;
			u64 x = 0;
			if (i >= 0 && i < nw)
			{
				x = s[i];
			}
			t[w] = x;
		}
		return;
	}
	for (i64 w = 0; w < nw; w++)
	{
		i64 i = w - q;
		u64 hi = 0, lo = 0;
		if (i >= 0 && i < nw)
		{
			hi = s[i];
		}
		if (i >= 1 && i - 1 < nw)
		{
			lo = s[i - 1];
		}
		t[w] = (hi << b) | (lo >> (64 - b));
	}
}

static void row_shift_base(u64 *restrict t, const u64 *restrict s, i64 nw, i64 sh)
{
	row_shift_body(t, s, nw, sh);
}

/* d = d | p (erode = 0) or d & p (erode = 1); returns the OR of the result words */
RR_INLINE u64 row_combine_body(u64 *restrict d, const u64 *restrict p, i64 nw, int erode)
{
	u64 any = 0;
	if (erode)
	{
		for (i64 w = 0; w < nw; w++)
		{
			d[w] &= p[w];
			any |= d[w];
		}
	}
	else
	{
		for (i64 w = 0; w < nw; w++)
		{
			d[w] |= p[w];
		}
	}
	return any;
}

static u64 row_combine_base(u64 *restrict d, const u64 *restrict p, i64 nw, int erode)
{
	return row_combine_body(d, p, nw, erode);
}

#if RR_DISPATCH
RR_AVX2_FN void row_shift_avx2(u64 *restrict t, const u64 *restrict s, i64 nw, i64 sh)
{
	row_shift_body(t, s, nw, sh);
}

RR_AVX2_FN u64 row_combine_avx2(u64 *restrict d, const u64 *restrict p, i64 nw, int erode)
{
	return row_combine_body(d, p, nw, erode);
}
#endif

static void row_shift(u64 *restrict t, const u64 *restrict s, i64 nw, i64 sh)
{
	RR_PICK(row_shift)(t, s, nw, sh);
}

/* Work estimates of the bitset passes for nthreads_for: a fixed cost per row (BITS_ROW:
 * the call, the empty-row test, the loop) plus two units per word each pass shifts or
 * combines.  Counting words alone made a 1024 x 1024 image (18 words a row) look too small
 * to share, and the 2-D bitset engine ran on one thread whatever the thread count.  The
 * weights were set on the calibration cases at 4 threads: the bitset engine 15 % faster
 * (geometric mean), up to 2.5 times on 2-D 1024 exact discs, no case slower beyond
 * timing noise; smaller weights left most of the gain, larger ones slowed small images. */
#define BITS_ROW 32

/* doubling steps of bits_x for a window of count shifts */
static i64 bits_doublings(i64 count)
{
	i64 s = 0;
	for (i64 L = 1; L < count; L *= 2)
	{
		s++;
	}
	return s;
}

/* dst row r = op(src row r - o1 shifted by s1, src row r - o2 shifted by s2) */
static void bits_pair(bits_t *dst, const grid_t *g, const bits_t *A, const i64 *o1, i64 s1,
	const bits_t *B, const i64 *o2, i64 s2, int op)
{
	i64 nw = A->nw;
	int nt = nthreads_for(g->nrows * (BITS_ROW + nw * 6));
	i64 d1 = grid_delta(g, o1), d2 = grid_delta(g, o2);
	i64 nch = chunk_count(g->nrows, nt);
#pragma omp parallel num_threads(nt)
	{
		u64 *ta = (u64 *)xmalloc(sz_arr(sizeof(u64), nw + 1));
		u64 *tb = (u64 *)xmalloc(sz_arr(sizeof(u64), nw + 1));
		i64 c;
#pragma omp for schedule(dynamic, 1)
		for (c = 0; c < nch; c++)
		{
			i64 r0 = (g->nrows * c) / nch, r1 = (g->nrows * (c + 1)) / nch;
			i64 cc[MAXLEAD];
			grid_coords(g, r0, cc);
			for (i64 r = r0; r < r1; r++, grid_next(g, cc))
			{
				i64 ra = grid_move(g, cc, r, o1, d1, -1);
				i64 rb = grid_move(g, cc, r, o2, d2, -1);
				u64 *d = dst->w + r * nw;
				if (op == OP_INTER)
				{
					if (ra < 0 || rb < 0)
					{
						memset(d, 0, sizeof(u64) * (size_t)nw);
						continue;
					}
					row_shift(ta, A->w + ra * nw, nw, s1);
					row_shift(tb, B->w + rb * nw, nw, s2);
					for (i64 w = 0; w < nw; w++)
					{
						d[w] = ta[w] & tb[w];
					}
				}
				else
				{
					if (ra < 0 && rb < 0)
					{
						memset(d, 0, sizeof(u64) * (size_t)nw);
						continue;
					}
					if (ra >= 0)
					{
						row_shift(ta, A->w + ra * nw, nw, s1);
					}
					else
					{
						memset(ta, 0, sizeof(u64) * (size_t)nw);
					}
					if (rb >= 0)
					{
						row_shift(tb, B->w + rb * nw, nw, s2);
					}
					else
					{
						memset(tb, 0, sizeof(u64) * (size_t)nw);
					}
					for (i64 w = 0; w < nw; w++)
					{
						d[w] = ta[w] | tb[w];
					}
				}
			}
		}
		free(ta);
		free(tb);
	}
}

/* x dilation by [lo, hi] bits (union of shifts lo..hi) or erosion (intersection of
 * shifts -hi..-lo), computed by doubling inside every row */
static void bits_x(bits_t *dst, const bits_t *A, i64 lo, i64 hi, int erode, int last)
{
	i64 nw = A->nw;
	i64 count = hi - lo + 1;
	int nt = nthreads_for(A->nrows * (BITS_ROW + nw * (4 * bits_doublings(count) + 4)));
#pragma omp parallel num_threads(nt)
	{
		u64 *t1buf = (u64 *)xmalloc(sz_arr(sizeof(u64), nw + 1)), *t1 = t1buf;
		u64 *t2 = (u64 *)xmalloc(sz_arr(sizeof(u64), nw + 1));
		i64 r;
#pragma omp for schedule(static)
		for (r = 0; r < A->nrows; r++)
		{
			const u64 *src = A->w + r * nw;
			u64 *d = dst->w + r * nw;
			i64 base = lo, L = 1;
			u64 any = 0;
			for (i64 w = 0; w < nw; w++)
			{
				any |= src[w];
			}
			if (!any)
			{
				memset(d, 0, sizeof(u64) * (size_t)nw);
				continue;
			}
			if (erode)
			{
				base = -hi;
			}
			if (count == 1 || !last)
			{
				/* shift first, then double in place */
				row_shift(d, src, nw, base);
				t1 = d;
			}
			else
			{
				/* t1[x] = op of src[x - k], k in [0, L), by doubling; the shift by base
				 * comes last, so that no intermediate bit lies outside the window it
				 * serves (border rule "ignore") */
				memcpy(t1, src, sizeof(u64) * (size_t)nw);
			}
			while (L < count)
			{
				i64 step = imin(L, count - L);
				row_shift(t2, t1, nw, step);
				if (erode)
				{
					for (i64 w = 0; w < nw; w++)
					{
						t1[w] &= t2[w];
					}
				}
				else
				{
					for (i64 w = 0; w < nw; w++)
					{
						t1[w] |= t2[w];
					}
				}
				L += step;
			}
			if (t1 != d)
			{
				row_shift(d, t1, nw, base);
			}
			t1 = t1buf;
		}
		free(t1buf);
		free(t2);
	}
}

/* row-set factor on bits: x versions per distinct (lo, hi), then OR / AND of rows */
static void bits_rows(bits_t *dst, const grid_t *g, const bits_t *A, i64 m, const i64 *rows,
	i64 upp, int erode, int last)
{
	int nl = g->nlead;
	i64 nw = A->nw;
	i64 *ulo = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	i64 *uhi = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	i64 *ver = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	i64 nv = 0;
	bits_t *vb;
	int nt;
	for (i64 j = 0; j < m; j++)
	{
		const i64 *rw = rows + j * (nl + 2);
		i64 lo = rw[nl] / upp, hi = rw[nl + 1] / upp;
		i64 k;
		for (k = 0; k < nv; k++)
		{
			if (ulo[k] == lo && uhi[k] == hi)
			{
				break;
			}
		}
		if (k == nv)
		{
			ulo[nv] = lo;
			uhi[nv] = hi;
			nv++;
		}
		ver[j] = k;
	}
	vb = (bits_t *)xcalloc((size_t)nv, sizeof(bits_t));
	for (i64 k = 0; k < nv; k++)
	{
		bits_alloc(&vb[k], A->nrows, nw, 0);
		bits_x(&vb[k], A, ulo[k], uhi[k], erode, last);
	}
	nt = nthreads_for(g->nrows * (BITS_ROW + nw * m * 2));
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < g->nrows; r++)
	{
		i64 cc[MAXLEAD];
		u64 *d = dst->w + r * nw;
		int first = 1;
		grid_coords(g, r, cc);
		if (erode)
		{
			for (i64 w = 0; w < nw; w++)
			{
				d[w] = ~(u64)0;
			}
		}
		else
		{
			memset(d, 0, sizeof(u64) * (size_t)nw);
		}
		for (i64 j = 0; j < m; j++)
		{
			const i64 *rw = rows + j * (nl + 2);
			i64 sgn = 1;
			i64 rr;
			const u64 *p;
			if (!erode)
			{
				sgn = -1;
			}
			rr = grid_shift(g, cc, rw, sgn);
			if (rr < 0)
			{
				if (erode)
				{
					memset(d, 0, sizeof(u64) * (size_t)nw);
					break;
				}
				continue;
			}
			p = vb[ver[j]].w + rr * nw;
			if (!RR_PICK(row_combine)(d, p, nw, erode) && erode)
			{
				break;
			}
			first = 0;
		}
		(void)first;
	}
	for (i64 k = 0; k < nv; k++)
	{
		free(vb[k].w);
	}
	free(vb);
	free(ulo);
	free(uhi);
	free(ver);
}

/* pack a store into bits: bit b <-> pixel (b + bx0); endpoints in units, upp per pixel */
static void bits_pack(bits_t *b, const rs_t *A, i64 nrows, i64 nw, i64 bx0, i64 upp)
{
	int nt = nthreads_for(nrows * (BITS_ROW + nw * 2) + rs_total(A) * 4);
	bits_alloc(b, nrows, nw, 0);
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < nrows; r++)
	{
		u64 *row = b->w + r * nw;
		int sh = rr_ctz64((u64)upp);
		i64 n = A->cnt[r], fs, le;
		const i64 *as, *ae;
		memset(row, 0, sizeof(u64) * (size_t)nw);
		if (!n)
		{
			continue;
		}
		as = rs_sp(A, r);
		ae = rs_ep(A, r);
		rs_ends(A, as, ae, n, &fs, &le);
		for (i64 i = 0; i < n; i++)
		{
			/* clipped to the row: runs of the border padding may reach past it */
			bits_set_range(row, imax(((i ? as[i] : fs) >> sh) - bx0, 0),
				imin(((i + 1 < n ? ae[i] : le) >> sh) - bx0, 64 * nw));
		}
	}
}

/* count / emit runs of bit rows; clip to bits [c0, c1) */
RR_INLINE i64 bits_row_runs_body(const u64 *row, i64 nw, i64 c0, i64 c1, i64 *os, i64 *oe)
{
	/* boundaries alternate start, end, start, ...: store the k-th one in (os, oe)[k & 1]
	 * at k >> 1 without a data-dependent branch */
	i64 k = 0;
	u64 carry = 0;
	i64 w0 = c0 >> 6, w1 = (c1 + 63) >> 6;
	i64 *dst[2];
	dst[0] = os;
	dst[1] = oe;
	if (w1 > nw)
	{
		w1 = nw;
	}
	for (i64 w = w0; w < w1; w++)
	{
		u64 x = row[w];
		u64 t;
		if (w == w0 && (c0 & 63))
		{
			x &= (~(u64)0) << (c0 & 63);
		}
		if (w == ((c1 - 1) >> 6) && (c1 & 63))
		{
			x &= (~(u64)0) >> (64 - (c1 & 63));
		}
		t = x ^ ((x << 1) | carry);
		carry = x >> 63;
		if (!os)
		{
			k += rr_popcount64(t);
			continue;
		}
		while (t)
		{
			dst[k & 1][k >> 1] = w * 64 + rr_ctz64(t);
			k++;
			t &= t - 1;
		}
	}
	if (carry)
	{
		if (os)
		{
			oe[k >> 1] = w1 * 64;
		}
		k++;
	}
	return k >> 1;
}

static i64 bits_row_runs_base(const u64 *row, i64 nw, i64 c0, i64 c1, i64 *os, i64 *oe)
{
	return bits_row_runs_body(row, nw, c0, c1, os, oe);
}

#if RR_DISPATCH
RR_AVX2_FN i64 bits_row_runs_avx2(const u64 *row, i64 nw, i64 c0, i64 c1, i64 *os, i64 *oe)
{
	return bits_row_runs_body(row, nw, c0, c1, os, oe);      /* popcnt instruction */
}
#endif

static i64 bits_row_runs(const u64 *row, i64 nw, i64 c0, i64 c1, i64 *os, i64 *oe)
{
	return RR_PICK(bits_row_runs)(row, nw, c0, c1, os, oe);
}

static void emit_bits(rr_out_t *out, const grid_t *g, const bits_t *B, const i64 *ishape,
	const i64 *pad, i64 bx0, i64 upp, i64 px0, i64 px1)
{
	grid_t ig;
	i64 *cnt, *offs, tot = 0;
	int nt;
	i64 c0 = px0 - bx0, c1 = px1 - bx0;
	grid_init(&ig, g->nlead, ishape);
	cnt = (i64 *)xcalloc((size_t)(ig.nrows + 1), sizeof(i64));
	offs = (i64 *)xmalloc(sz_arr(sizeof(i64), ig.nrows + 1));
	nt = nthreads_for(ig.nrows * (BITS_ROW + B->nw * 8));
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < ig.nrows; r++)
	{
		i64 c[MAXLEAD], w = 0;
		grid_coords(&ig, r, c);
		for (int d = 0; d < g->nlead; d++)
		{
			w += (c[d] + pad[d]) * g->stride[d];
		}
		cnt[r] = bits_row_runs(B->w + w * B->nw, B->nw, c0, c1, NULL, NULL);
	}
	for (i64 r = 0; r < ig.nrows; r++)
	{
		offs[r] = tot;
		tot += cnt[r];
	}
	offs[ig.nrows] = tot;
	out->n = tot;
	out->ptr = offs;
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < ig.nrows; r++)
	{
		i64 c[MAXLEAD], w = 0, p = offs[r], n;
		if (!cnt[r])
		{
			continue;
		}
		grid_coords(&ig, r, c);
		for (int d = 0; d < g->nlead; d++)
		{
			w += (c[d] + pad[d]) * g->stride[d];
		}
		n = bits_row_runs(B->w + w * B->nw, B->nw, c0, c1, out->s + p, out->e + p);
		for (i64 i = 0; i < n; i++)
		{
			out->s[p + i] = (out->s[p + i] + bx0) * upp;
			out->e[p + i] = (out->e[p + i] + bx0) * upp;
		}
	}
	free(cnt);
}

/* ------------------------------------------------------- bit-row helpers --- */
/* 64 bytes (any non-zero = set) -> 64-bit mask */
static inline u64 pack64(const uint8_t *p)
{
#if defined(__AVX512BW__)
	__m512i v = _mm512_loadu_si512((const void *)p);
	return (u64)_mm512_test_epi8_mask(v, v);
#elif defined(__AVX2__)
	__m256i z = _mm256_setzero_si256();
	__m256i a = _mm256_loadu_si256((const __m256i *)p);
	__m256i b = _mm256_loadu_si256((const __m256i *)(p + 32));
	u64 ma = (uint32_t)~_mm256_movemask_epi8(_mm256_cmpeq_epi8(a, z));
	u64 mb = (uint32_t)~_mm256_movemask_epi8(_mm256_cmpeq_epi8(b, z));
	return ma | (mb << 32);
#else
	u64 m = 0;
	for (int k = 0; k < 8; k++)
	{
		u64 x;
		memcpy(&x, p + 8 * k, 8);
		x = (x | (x >> 1) | (x >> 2) | (x >> 3) | (x >> 4) | (x >> 5) | (x >> 6) | (x >> 7))
			& 0x0101010101010101ULL;
		m |= ((x * 0x0102040810204080ULL) >> 56) << (8 * k);
	}
	return m;
#endif
}

/* 64-bit mask -> 64 bytes of 0/1 */
static inline void unpack64(uint8_t *p, u64 m)
{
#if defined(__AVX512BW__)
	_mm512_storeu_si512((void *)p, _mm512_maskz_set1_epi8((__mmask64)m, 1));
#else
	for (int k = 0; k < 8; k++)
	{
		u64 x = (m >> (8 * k)) & 0xFF;
		x = (x | (x << 28)) & 0x0000000F0000000FULL;
		x = (x | (x << 14)) & 0x0003000300030003ULL;
		x = (x | (x << 7)) & 0x0101010101010101ULL;
		memcpy(p + 8 * k, &x, 8);
	}
#endif
}

/* 64 u16 values -> mask of (v <= thr) (le=1) or (v > thr) (le=0) */
static inline u64 cmp64(const u16 *p, u16 thr, int le)
{
#if defined(__AVX512BW__)
	__m512i t = _mm512_set1_epi16((short)thr);
	__m512i a = _mm512_loadu_si512((const void *)p);
	__m512i b = _mm512_loadu_si512((const void *)(p + 32));
	u64 m = (u64)_mm512_cmple_epu16_mask(a, t) | ((u64)_mm512_cmple_epu16_mask(b, t) << 32);
	if (!le)
	{
		m = ~m;
	}
	return m;
#else
	u64 m = 0;
	for (int k = 0; k < 64; k++)
	{
		u64 v;
		if (le)
		{
			v = p[k] <= thr;
		}
		else
		{
			v = p[k] > thr;
		}
		m |= v << k;
	}
	return m;
#endif
}

RR_INLINE i64 row_count_runs_body(const u64 *b, i64 nw)
{
	u64 carry = 0;
	i64 k = 0;
	for (i64 w = 0; w < nw; w++)
	{
		u64 x = b[w];
		k += rr_popcount64(x & ~((x << 1) | carry));
		carry = x >> 63;
	}
	return k;
}

static i64 row_count_runs_base(const u64 *b, i64 nw)
{
	return row_count_runs_body(b, nw);
}

#if RR_DISPATCH
/* AVX2 forms of the helpers above, for the dispatched copies (same results) */
RR_AVX2_INL u64 pack64_avx2(const uint8_t *p)
{
	__m256i z = _mm256_setzero_si256();
	__m256i a = _mm256_loadu_si256((const __m256i *)p);
	__m256i b = _mm256_loadu_si256((const __m256i *)(p + 32));
	u64 ma = (uint32_t)~_mm256_movemask_epi8(_mm256_cmpeq_epi8(a, z));
	u64 mb = (uint32_t)~_mm256_movemask_epi8(_mm256_cmpeq_epi8(b, z));
	return ma | (mb << 32);
}

/* 32 mask bits -> 32 bytes of 0/1: byte i takes mask byte i / 8, then tests bit i % 8 */
RR_AVX2_INL void unpack32_avx2(uint8_t *p, uint32_t m)
{
	const __m256i sel = _mm256_setr_epi8(0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1,
		2, 2, 2, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3, 3);
	const __m256i bit = _mm256_set1_epi64x((long long)0x8040201008040201ULL);
	__m256i v = _mm256_shuffle_epi8(_mm256_set1_epi32((int)m), sel);
	v = _mm256_cmpeq_epi8(_mm256_and_si256(v, bit), bit);
	_mm256_storeu_si256((__m256i *)p, _mm256_and_si256(v, _mm256_set1_epi8(1)));
}

RR_AVX2_INL void unpack64_avx2(uint8_t *p, u64 m)
{
	unpack32_avx2(p, (uint32_t)m);
	unpack32_avx2(p + 32, (uint32_t)(m >> 32));
}

/* 64 u16 values -> mask of (v <= thr) */
RR_AVX2_INL u64 cmple64_avx2(const u16 *p, u16 thr)
{
	const __m256i t = _mm256_set1_epi16((short)thr);
	u64 m = 0;
	for (int h = 0; h < 2; h++)
	{
		__m256i a = _mm256_loadu_si256((const __m256i *)(p + 32 * h));
		__m256i b = _mm256_loadu_si256((const __m256i *)(p + 32 * h + 16));
		__m256i la = _mm256_cmpeq_epi16(_mm256_min_epu16(a, t), a);
		__m256i lb = _mm256_cmpeq_epi16(_mm256_min_epu16(b, t), b);
		/* packs interleaves the 128-bit halves: a0-7 b0-7 a8-15 b8-15 -> reorder */
		__m256i pk = _mm256_permute4x64_epi64(_mm256_packs_epi16(la, lb), 0xD8);
		m |= (u64)(uint32_t)_mm256_movemask_epi8(pk) << (32 * h);
	}
	return m;
}

RR_AVX2_FN i64 row_count_runs_avx2(const u64 *b, i64 nw)
{
	return row_count_runs_body(b, nw);                       /* popcnt instruction */
}
#endif

static i64 row_count_runs(const u64 *b, i64 nw)
{
	return RR_PICK(row_count_runs)(b, nw);
}

/* one dense row (W bytes, any non-zero = set) -> bits b[nw] (bits past W are 0); returns
 * the number of runs */
RR_INLINE void dense_row_tail(const uint8_t *row, u64 *b, i64 W)
{
	i64 full = W / 64;
	if (W % 64)
	{
		u64 x = 0;
		for (i64 i = full * 64; i < W; i++)
		{
			if (row[i])
			{
				x |= (u64)1 << (i - full * 64);
			}
		}
		b[full] = x;
	}
}

static i64 dense_row_bits_base(const uint8_t *row, u64 *b, i64 W, i64 nw)
{
	for (i64 w = 0; w < W / 64; w++)
	{
		b[w] = pack64(row + 64 * w);
	}
	dense_row_tail(row, b, W);
	return row_count_runs_body(b, nw);
}

#if RR_DISPATCH
RR_AVX2_FN i64 dense_row_bits_avx2(const uint8_t *row, u64 *b, i64 W, i64 nw)
{
	for (i64 w = 0; w < W / 64; w++)
	{
		b[w] = pack64_avx2(row + 64 * w);
	}
	dense_row_tail(row, b, W);
	return row_count_runs_body(b, nw);
}
#endif

/* one row of boundary bits (a bit toggled at every run start and end) -> W bytes of 0/1:
 * prefix-xor (b is overwritten), then unpack */
RR_INLINE void prefix_xor_row(u64 *b, i64 nw)
{
	u64 carry = 0;
	for (i64 w = 0; w < nw; w++)
	{
		u64 x = b[w];
		x ^= x << 1;
		x ^= x << 2;
		x ^= x << 4;
		x ^= x << 8;
		x ^= x << 16;
		x ^= x << 32;
		x ^= carry;
		carry = (u64)0 - (x >> 63);
		b[w] = x;
	}
}

RR_INLINE void bits_row_tail(uint8_t *row, const u64 *b, i64 W)
{
	i64 full = W / 64;
	for (i64 i = full * 64; i < W; i++)
	{
		row[i] = (uint8_t)((b[full] >> (i - full * 64)) & 1);
	}
}

static void edges_to_dense_row_base(uint8_t *row, u64 *b, i64 W, i64 nw)
{
	prefix_xor_row(b, nw);
	for (i64 w = 0; w < W / 64; w++)
	{
		unpack64(row + 64 * w, b[w]);
	}
	bits_row_tail(row, b, W);
}

#if RR_DISPATCH
RR_AVX2_FN void edges_to_dense_row_avx2(uint8_t *row, u64 *b, i64 W, i64 nw)
{
	prefix_xor_row(b, nw);
	for (i64 w = 0; w < W / 64; w++)
	{
		unpack64_avx2(row + 64 * w, b[w]);
	}
	bits_row_tail(row, b, W);
}
#endif

/* Runs of bit rows (bits beyond nbits must be 0).  Row r -> output row r; pixel p -> units
 * (p + xoff) * upp.  cnt[r] must hold the run count of every row (0 to skip). */
static void emit_bitrows(rr_out_t *out, const u64 *bits, i64 nrows, i64 nw, const i64 *cnt,
	i64 xoff, i64 upp, int nt)
{
	i64 *offs = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	i64 tot = 0;
	for (i64 r = 0; r < nrows; r++)
	{
		offs[r] = tot;
		tot += cnt[r];
	}
	offs[nrows] = tot;
	out->n = tot;
	out->ptr = offs;
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < nrows; r++)
	{
		i64 p = offs[r], k;
		if (!cnt[r])
		{
			continue;
		}
		k = bits_row_runs(bits + r * nw, nw, 0, nw * 64, out->s + p, out->e + p);
		for (i64 i = 0; i < k; i++)
		{
			out->s[p + i] = (out->s[p + i] + xoff) * upp;
			out->e[p + i] = (out->e[p + i] + xoff) * upp;
		}
	}
}

/* ---------------------------------------------------------- distance engine --- */
/* Exact digital disc/ball |d|^2 <= r2 by capped separable squared distances in 16-bit
 * lanes over the extent (no padding: outside the extent is background).
 * Dilation: D = squared distance to the set; keep D <= r2.
 * Erosion : D = squared distance to the complement; keep D > r2.  The outside of the
 *           extent counts as complement (border rule "background"), or not at all
 *           (border rule "ignore": no distance is measured across the extent's edge).
 * A row flag marks a row that is known to be all C (dilation) or all 0 (erosion); such
 * rows are never written nor read. */

/* f[x] = min((x - o)^2, C) for x in [a, b), x - o >= 0 */
static inline void sq_from(u16 *restrict f, i64 a, i64 b, i64 o, u16 C)
{
	for (i64 x = a; x < b; x++)
	{
		uint32_t d = (uint32_t)imin(x - o, 255);
		uint32_t dd = d * d;
		if (dd > C)
		{
			dd = C;
		}
		f[x] = (u16)dd;
	}
}

/* f[x] = min((o - x)^2, C) for x in [a, b), o - x >= 0 */
static inline void sq_to(u16 *restrict f, i64 a, i64 b, i64 o, u16 C)
{
	for (i64 x = a; x < b; x++)
	{
		uint32_t d = (uint32_t)imin(o - x, 255);
		uint32_t dd = d * d;
		if (dd > C)
		{
			dd = C;
		}
		f[x] = (u16)dd;
	}
}

static inline void fill16(u16 *restrict f, i64 a, i64 b, u16 v)
{
	for (i64 x = a; x < b; x++)
	{
		f[x] = v;
	}
}

static void dist_x_row(u16 *restrict f, i64 W, const i64 *ps, const i64 *pe, i64 n, u16 C,
	int erode, int ignore)
{
	if (!erode)
	{
		i64 x = 0, prev = -1;     /* prev: last foreground pixel */
		for (i64 i = 0; i <= n; i++)
		{
			i64 gs = W;
			if (i < n)
			{
				gs = ps[i];
			}
			if (prev < 0)
			{
				sq_to(f, x, gs, gs, C);
			}
			else if (i == n)
			{
				sq_from(f, x, gs, prev, C);
			}
			else
			{
				i64 mid = (prev + gs + 1) / 2;   /* x < mid: closer to prev (ties either) */
				sq_from(f, x, mid, prev, C);
				sq_to(f, mid, gs, gs, C);
			}
			if (i < n)
			{
				fill16(f, ps[i], pe[i], 0);
				x = pe[i];
				prev = pe[i] - 1;
			}
		}
	}
	else
	{
		i64 x = 0;
		for (i64 i = 0; i < n; i++)
		{
			i64 s = ps[i], e = pe[i], mid = (s - 1 + e + 1) / 2;
			fill16(f, x, s, 0);
			if (ignore && (s == 0 || e == W))
			{
				/* outside the extent is not complement: no distance across the edge */
				if (s == 0 && e == W)
				{
					fill16(f, s, e, C);
				}
				else if (s == 0)
				{
					sq_to(f, s, e, e, C);
				}
				else
				{
					sq_from(f, s, e, s - 1, C);
				}
				x = e;
				continue;
			}
			sq_from(f, s, mid, s - 1, C);
			sq_to(f, mid, e, e, C);
			x = e;
		}
		fill16(f, x, W, 0);
	}
}

/* out row (o, y) = min over |t| <= R of in row (o, y + t) + t^2, capped at C. */
/* Row kernels of the distance passes, kept out of the OpenMP bodies: each has a baseline
 * copy and, in dispatching builds, an AVX2 copy (the same loop, vectorised for AVX2; the
 * threshold uses explicit AVX2). */
RR_INLINE void row_add_body(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	for (i64 x = 0; x < W; x++)
	{
		d[x] = (u16)(s[x] + tt);
	}
}

RR_INLINE void row_min_add_body(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	for (i64 x = 0; x < W; x++)
	{
		u16 v = (u16)(s[x] + tt), m = d[x];
		if (v < m)
		{
			m = v;
		}
		d[x] = m;   /* unconditional store: vectorises without masked stores */
	}
}

RR_INLINE void row_min_const_body(u16 *restrict d, u16 tt, i64 W)
{
	for (i64 x = 0; x < W; x++)
	{
		u16 m = d[x];
		if (tt < m)
		{
			m = tt;
		}
		d[x] = m;
	}
}

RR_INLINE void row_cap_body(u16 *restrict d, u16 C, i64 W)
{
	for (i64 x = 0; x < W; x++)
	{
		u16 m = d[x];
		if (m > C)
		{
			m = C;
		}
		d[x] = m;
	}
}

/* bit w of b[k] = (row[64k + w] <= thr) (le=1) or (> thr) (le=0) */
static void row_thresh_base(u64 *restrict b, const u16 *restrict row, i64 nw, u16 thr, int le)
{
#if defined(__AVX512BW__)
	for (i64 w = 0; w < nw; w++)
	{
		b[w] = cmp64(row + 64 * w, thr, le);
	}
#else
	for (i64 w = 0; w < nw; w++)
	{
		uint8_t t[64];
		const u16 *p = row + 64 * w;
		u64 m = 0;
		for (int k = 0; k < 64; k++)
		{
			t[k] = (uint8_t)(p[k] <= thr);
		}
		for (int k = 0; k < 8; k++)
		{
			u64 x;
			memcpy(&x, t + 8 * k, 8);
			m |= ((x * 0x0102040810204080ULL) >> 56) << (8 * k);
		}
		if (!le)
		{
			m = ~m;
		}
		b[w] = m;
	}
#endif
}

static void row_add_base(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	row_add_body(d, s, tt, W);
}

static void row_min_add_base(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	row_min_add_body(d, s, tt, W);
}

static void row_min_const_base(u16 *restrict d, u16 tt, i64 W)
{
	row_min_const_body(d, tt, W);
}

static void row_cap_base(u16 *restrict d, u16 C, i64 W)
{
	row_cap_body(d, C, W);
}

#if RR_DISPATCH
RR_AVX2_FN void row_add_avx2(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	row_add_body(d, s, tt, W);
}

RR_AVX2_FN void row_min_add_avx2(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	row_min_add_body(d, s, tt, W);
}

RR_AVX2_FN void row_min_const_avx2(u16 *restrict d, u16 tt, i64 W)
{
	row_min_const_body(d, tt, W);
}

RR_AVX2_FN void row_cap_avx2(u16 *restrict d, u16 C, i64 W)
{
	row_cap_body(d, C, W);
}

RR_AVX2_FN void row_thresh_avx2(u64 *restrict b, const u16 *restrict row, i64 nw, u16 thr,
	int le)
{
	u64 flip = le ? 0 : ~(u64)0;
	for (i64 w = 0; w < nw; w++)
	{
		b[w] = cmple64_avx2(row + 64 * w, thr) ^ flip;
	}
}
#endif

static void row_add(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	RR_PICK(row_add)(d, s, tt, W);
}

static void row_min_add(u16 *restrict d, const u16 *restrict s, u16 tt, i64 W)
{
	RR_PICK(row_min_add)(d, s, tt, W);
}

static void row_min_const(u16 *restrict d, u16 tt, i64 W)
{
	RR_PICK(row_min_const)(d, tt, W);
}

static void row_cap(u16 *restrict d, u16 C, i64 W)
{
	RR_PICK(row_cap)(d, C, W);
}

static void row_thresh(u64 *restrict b, const u16 *restrict row, i64 nw, u16 thr, int le)
{
	RR_PICK(row_thresh)(b, row, nw, thr, le);
}

static void dist_lead(u16 *restrict out, const u16 *restrict in, const uint8_t *fin,
	uint8_t *fout, i64 ny, i64 rstride, i64 W, i64 R, u16 C, int erode, i64 nouter,
	i64 ostride, int ignore)
{
	i64 fy = rstride / W, fo = ostride / W;
	int nt = nthreads_for(nouter * ny * W * (2 * R + 1) / 16);
	/* one flat loop over (o, y): what collapse(2) did, also under OpenMP 2.0 (MSVC) */
	i64 k;
#pragma omp parallel for schedule(dynamic, 16) num_threads(nt)
	for (k = 0; k < nouter * ny; k++)
	{
		{
			i64 o = k / ny, y = k % ny;
			i64 fr = o * fo + y * fy;
			u16 *restrict d = out + o * ostride + y * rstride;
			int have = 0;
			if (erode)
			{
				if (fin[fr])
				{
					fout[fr] = 1;
					continue;
				}
				fout[fr] = 0;
				memcpy(d, in + o * ostride + y * rstride, sizeof(u16) * (size_t)W);
				for (i64 t = 1; t <= R; t++)
				{
					u16 tt = (u16)(t * t);
					if (tt >= C)
					{
						break;
					}
					for (int sg = -1; sg <= 1; sg += 2)
					{
						i64 yy = y + sg * t;
						if (yy < 0 || yy >= ny)
						{
							if (!ignore)
							{
								row_min_const(d, tt, W);    /* outside is complement */
							}
						}
						else if (fin[o * fo + yy * fy])
						{
							row_min_const(d, tt, W);
						}
						else
						{
							row_min_add(d, in + o * ostride + yy * rstride, tt, W);
						}
					}
				}
				row_cap(d, C, W);
				continue;
			}
			/* dilation: flagged rows (all C) contribute nothing */
			for (i64 t = -R; t <= R; t++)
			{
				i64 yy = y + t;
				u16 tt = (u16)(t * t);
				const u16 *restrict s;
				if (yy < 0 || yy >= ny || tt >= C || fin[o * fo + yy * fy])
				{
					continue;
				}
				s = in + o * ostride + yy * rstride;
				if (!have)
				{
					row_add(d, s, tt, W);
					have = 1;
				}
				else
				{
					row_min_add(d, s, tt, W);
				}
			}
			if (!have)
			{
				fout[fr] = 1;
				continue;
			}
			fout[fr] = 0;
			row_cap(d, C, W);
		}
	}
}

static int run_dist(rr_out_t *out, const i64 *ptr, const i64 *s, const i64 *e,
	int nlead, const i64 *shape, i64 x0u, i64 x1u, i64 upp, i64 r2, int erode, int ignore)
{
	grid_t g;
	i64 W = (x1u - x0u) / upp;
	i64 R = 0, Wp, nw;
	u16 C;
	u16 *f, *h;
	uint8_t *fa, *fb;
	int nt;
	char *ws;
	size_t need;
	if (r2 < 0 || r2 >= 16000 || nlead < 1 || nlead > 2 || W <= 0)
	{
		return -1;
	}
	while ((R + 1) * (R + 1) <= r2)
	{
		R++;
	}
	C = (u16)(r2 + 1);
	grid_init(&g, nlead, shape);
	Wp = ((W + 63) / 64) * 64;          /* rows padded to whole 64-lane blocks */
	nw = Wp / 64;
	need = sizeof(u16) * (size_t)(g.nrows * Wp) * 2 + (size_t)g.nrows * 2 + 64;
	ws = (char *)xmalloc(need);
	f = (u16 *)ws;
	h = f + g.nrows * Wp;
	fa = (uint8_t *)(h + g.nrows * Wp);
	fb = fa + g.nrows;
	nt = nthreads_for(g.nrows * W / 4 + (ptr[g.nrows] - ptr[0]));
	/* x pass from the runs */
	{
		const i64 *rp = ptr;
#pragma omp parallel num_threads(nt)
		{
			i64 cap = 64;
			i64 *ps = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
			i64 *pe = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
			int sh = rr_ctz64((u64)upp);
			i64 r;
#pragma omp for schedule(dynamic, 16)
			for (r = 0; r < g.nrows; r++)
			{
				i64 a = rp[r], b = rp[r + 1];
				u16 *row = f + r * Wp;
				if (a == b)
				{
					fa[r] = 1;
					continue;
				}
				fa[r] = 0;
				if (b - a > cap)
				{
					cap = (b - a) * 2;
					ps = (i64 *)xrealloc(ps, sz_arr(sizeof(i64), cap));
					pe = (i64 *)xrealloc(pe, sz_arr(sizeof(i64), cap));
				}
				for (i64 i = a; i < b; i++)
				{
					ps[i - a] = (s[i] - x0u) >> sh;
					pe[i - a] = (e[i] - x0u) >> sh;
				}
				dist_x_row(row, W, ps, pe, b - a, C, erode, ignore);
				/* padding lanes: never kept (C for dilation, 0 for erosion) */
				if (erode)
				{
					fill16(row, W, Wp, 0);
				}
				else
				{
					fill16(row, W, Wp, C);
				}
			}
			free(ps);
			free(pe);
		}
	}
	{
		u16 *res;
		uint8_t *fres;
		u64 *bits;
		i64 *cnt;
		if (nlead == 1)
		{
			dist_lead(h, f, fa, fb, g.shape[0], Wp, Wp, R, C, erode, 1, 0, ignore);
			res = h;
			fres = fb;
		}
		else
		{
			dist_lead(h, f, fa, fb, g.shape[1], Wp, Wp, R, C, erode, g.shape[0],
				g.shape[1] * Wp, ignore);
			dist_lead(f, h, fb, fa, g.shape[0], g.shape[1] * Wp, Wp, R, C, erode, g.shape[1],
				Wp, ignore);
			res = f;
			fres = fa;
		}
		bits = (u64 *)xmalloc(sz_arr(sizeof(u64), g.nrows * nw + 1));
		cnt = (i64 *)xcalloc((size_t)(g.nrows + 1), sizeof(i64));
		i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
		for (r = 0; r < g.nrows; r++)
		{
			u64 *b = bits + r * nw;
			const u16 *row = res + r * Wp;
			if (fres[r])
			{
				continue;
			}
			row_thresh(b, row, nw, (u16)r2, !erode);
			if (W % 64)
			{
				b[nw - 1] &= (~(u64)0) >> (64 - (W % 64));
			}
			cnt[r] = row_count_runs(b, nw);
		}
		emit_bitrows(out, bits, g.nrows, nw, cnt, x0u / upp, upp, nt);
		free(bits);
		free(cnt);
	}
	free(ws);
	return 0;
}

/* ---------------------------------------------------------------- morph entry --- */
/* flags of rr_morph: border rule "ignore" for erosion with an extent (outside the extent
 * counts as foreground), and what the element is (it contains the origin; every row spans
 * x = 0) for the padding of the run and bitset engines */
#define RR_BORDER_IGNORE 1
#define RR_SE_ORIGIN 2
#define RR_SE_CENTRED 4

/* engine: 0 runs, 1 bits, 2 dist (prog is ignored; r2 = floor(r^2) of the exact sphere).
 * The input is indexed by the rows of the grid ishape (ptr: rows + 1).
 * clip != 0: the input has an extent; ishape is its lead shape, x in [x0, x1) units; the
 * output is indexed by the same rows.  clip == 0: the output is indexed by the rows of the
 * work grid (ishape + 2 * pad). */
static int rr_morph_body(const i64 *ptr, const i64 *s, const i64 *e, int nlead,
	const i64 *ishape, const i64 *pad, int clip, i64 x0, i64 x1, const i64 *prog, i64 nprog,
	int erode, int engine, i64 upp, i64 r2, int flags, const i64 *own, rr_out_t *out)
{
	int ignore = erode && clip && (flags & RR_BORDER_IGNORE);
	grid_t g;
	i64 wshape[MAXLEAD], wpad[MAXLEAD], reach[MAXLEAD];
	prog_t p;
	rs_t A;
	memset(out, 0, sizeof(*out));
	if (nlead < 1 || nlead > MAXLEAD)
	{
		return -1;
	}
	if (engine == 2)
	{
		if (!clip)
		{
			return -1;
		}
		return run_dist(out, ptr, s, e, nlead, ishape, x0, x1, upp, r2, erode, ignore);
	}
	if (prog_parse(&p, prog, nprog, nlead) != 0)
	{
		return -2;
	}
	/* work margin: the lead reach (every intermediate row of a factor lies within the
	 * element's reach of the rows it serves, so with the border rule "ignore" the padding
	 * of the reach is all that the points of the extent read) */
	for (int d = 0; d < nlead; d++)
	{
		reach[d] = pad[d];
		wpad[d] = pad[d];
		wshape[d] = ishape[d] + 2 * wpad[d];
	}
	pad = wpad;
	grid_init(&g, nlead, wshape);
	rs_from_input(&A, &g, ptr, s, e, ishape, pad);
	if (ignore)
	{
		/* the outside within the reach as foreground (band width: the x reach in whole
		 * pixels, as the bitset engine's margin) */
		i64 xr_all = 0;
		int virt = p.nt > 0;
		for (int t = 0; t < p.nt; t++)
		{
			i64 ld[MAXLEAD], xr;
			int anyx = 0, first = -1;
			term_reach(&p.t[t], nlead, ld, &xr);
			xr_all = imax(xr_all, xr);
			/* the edge runs can stay virtual when every term reads the input first through
			 * the x factor or the bitset packing (bits) or a row-set factor (runs) */
			for (int f = 0; f < p.t[t].nf; f++)
			{
				if (p.t[t].f[f].type == 0)
				{
					anyx = 1;
				}
				else if (first < 0)
				{
					first = p.t[t].f[f].type;
				}
			}
			if (!anyx && engine == 0 && first != 2)
			{
				virt = 0;
			}
		}
		rs_pad_ignore(&A, &g, ishape, wpad, reach, x0, x1, ((xr_all + upp - 1) / upp) * upp,
			xr_all, (flags & RR_SE_ORIGIN) != 0, (flags & RR_SE_CENTRED) != 0, virt, own);
	}
	if (engine == 0)
	{
		rs_t acc;
		int have = 0;
		for (int t = 0; t < p.nt; t++)
		{
			rs_t cur;
			run_term(&cur, &g, &A, &p.t[t], erode, ignore, x0, x1);
			if (!have)
			{
				acc = cur;
				have = 1;
			}
			else
			{
				rs_t nx;
				i64 z[MAXLEAD] = {0};
				int op = OP_UNION;
				if (erode)
				{
					op = OP_INTER;
				}
				rs_pair(&nx, &g, &acc, z, 0, &cur, z, 0, op);
				rs_free(&acc);
				rs_free(&cur);
				acc = nx;
			}
		}
		if (!have)
		{
			i64 z[MAXLEAD] = {0};
			rs_pair(&acc, &g, &A, z, 0, &A, z, 0, OP_UNION);
		}
		emit_rs(out, &g, &acc, clip, ishape, pad, x0, x1);
		rs_free(&acc);
	}
	else
	{
		/* bits: needs clip (an extent) and pixel-aligned data / element */
		i64 xr_all = 0;
		i64 px0, px1, xpad, bx0, nw;
		bits_t acc;
		int have = 0;
		if (!clip)
		{
			rs_free(&A);
			prog_free(&p);
			return -1;
		}
		for (int t = 0; t < p.nt; t++)
		{
			i64 ld[MAXLEAD], xr;
			term_reach(&p.t[t], nlead, ld, &xr);
			xr_all = imax(xr_all, xr);
		}
		px0 = x0 / upp;
		px1 = x1 / upp;
		xpad = (xr_all + upp - 1) / upp;
		bx0 = px0 - xpad;
		nw = (px1 - px0 + 2 * xpad + 63) / 64 + 1;
		for (int t = 0; t < p.nt; t++)
		{
			const term_t *tm = &p.t[t];
			rs_t xr_rs;
			const rs_t *src = &A;
			bits_t cur, nxt;
			i64 xlo = 0, xhi = 0;
			int anyx = 0;
			i64 sg = 1;
			if (erode)
			{
				sg = -1;
			}
			for (int f = 0; f < tm->nf; f++)
			{
				if (tm->f[f].type == 0)
				{
					xlo += tm->f[f].lo;
					xhi += tm->f[f].hi;
					anyx = 1;
				}
			}
			if (anyx)
			{
				rs_x(&xr_rs, &g, &A, xlo, xhi, erode);
				src = &xr_rs;
			}
			bits_pack(&cur, src, g.nrows, nw, bx0, upp);
			if (anyx)
			{
				rs_free(&xr_rs);
			}
			bits_alloc(&nxt, g.nrows, nw, 0);
			for (int f = 0; f < tm->nf; f++)
			{
				const factor_t *fc = &tm->f[f];
				if (fc->type == 1)
				{
					/* doubling as in run_term (shift by the first multiple in the first
					 * pass, or in the last one under the border rule "ignore") */
					i64 count = fc->nhi - fc->nlo + 1;
					i64 o1[MAXLEAD], o2[MAXLEAD], L = 1, b = 0;
					i64 vx = fc->vx / upp;
					int op = OP_UNION;
					if (erode)
					{
						op = OP_INTER;
					}
					if (count == 1)
					{
						for (int d = 0; d < nlead; d++)
						{
							o1[d] = sg * fc->nlo * fc->v[d];
						}
						bits_pair(&nxt, &g, &cur, o1, sg * fc->nlo * vx, &cur, o1,
							sg * fc->nlo * vx, OP_UNION);
						{
							bits_t t2 = cur;
							cur = nxt;
							nxt = t2;
						}
					}
					while (L < count)
					{
						i64 step = imin(L, count - L);
						b = (ignore ? L + step == count : L == 1) ? fc->nlo : 0;
						for (int d = 0; d < nlead; d++)
						{
							o1[d] = sg * b * fc->v[d];
							o2[d] = sg * (b + step) * fc->v[d];
						}
						bits_pair(&nxt, &g, &cur, o1, sg * b * vx, &cur, o2,
							sg * (b + step) * vx, op);
						{
							bits_t t2 = cur;
							cur = nxt;
							nxt = t2;
						}
						L += step;
					}
				}
				else if (fc->type == 2)
				{
					bits_rows(&nxt, &g, &cur, fc->m, fc->rows, upp, erode, ignore);
					{
						bits_t t2 = cur;
						cur = nxt;
						nxt = t2;
					}
				}
			}
			free(nxt.w);
			if (!have)
			{
				acc = cur;
				have = 1;
			}
			else
			{
				i64 tot = acc.nrows * acc.nw;
				int nt = nthreads_for(tot);
				i64 i;
#pragma omp parallel for schedule(static) num_threads(nt)
				for (i = 0; i < tot; i++)
				{
					if (erode)
					{
						acc.w[i] &= cur.w[i];
					}
					else
					{
						acc.w[i] |= cur.w[i];
					}
				}
				free(cur.w);
			}
		}
		if (!have)
		{
			bits_pack(&acc, &A, g.nrows, nw, bx0, upp);
		}
		emit_bits(out, &g, &acc, ishape, pad, bx0, upp, px0, px1);
		free(acc.w);
	}
	rs_free(&A);
	prog_free(&p);
	return 0;
}

/* ------------------------------------------------------------ chains on bits --- */
/* One term of a program on a bitset (the line and row-set factors as in rr_morph_body's
 * bitset engine).  The input is the bitset in, or, when runs is given, those runs (the
 * term's x factor then runs on them before packing, as in rr_morph_body, which is cheaper
 * when it merges runs); on a bitset the x factor is a bit shift. */
static void bits_term(bits_t *res, const grid_t *g, const bits_t *in, const rs_t *runs,
	i64 nw, i64 bx0, const term_t *tm, int nlead, int erode, int ignore, i64 upp)
{
	bits_t cur, nxt;
	i64 xlo = 0, xhi = 0;
	int anyx = 0;
	i64 sg = 1;
	if (erode)
	{
		sg = -1;
	}
	for (int f = 0; f < tm->nf; f++)
	{
		if (tm->f[f].type == 0)
		{
			xlo += tm->f[f].lo;
			xhi += tm->f[f].hi;
			anyx = 1;
		}
	}
	if (runs)
	{
		rs_t xr_rs;
		const rs_t *src = runs;
		if (anyx)
		{
			rs_x(&xr_rs, g, runs, xlo, xhi, erode);
			src = &xr_rs;
		}
		bits_pack(&cur, src, g->nrows, nw, bx0, upp);
		if (anyx)
		{
			rs_free(&xr_rs);
		}
	}
	else
	{
		bits_alloc(&cur, in->nrows, nw, 0);
		if (anyx)
		{
			bits_x(&cur, in, xlo / upp, xhi / upp, erode, 1);
		}
		else
		{
			memcpy(cur.w, in->w, sizeof(u64) * (size_t)(in->nrows * nw));
		}
	}
	bits_alloc(&nxt, g->nrows, nw, 0);
	for (int f = 0; f < tm->nf; f++)
	{
		const factor_t *fc = &tm->f[f];
		if (fc->type == 1)
		{
			i64 count = fc->nhi - fc->nlo + 1;
			i64 o1[MAXLEAD], o2[MAXLEAD], L = 1, b = 0;
			i64 vx = fc->vx / upp;
			int op = erode ? OP_INTER : OP_UNION;
			if (count == 1)
			{
				for (int d = 0; d < nlead; d++)
				{
					o1[d] = sg * fc->nlo * fc->v[d];
				}
				bits_pair(&nxt, g, &cur, o1, sg * fc->nlo * vx, &cur, o1, sg * fc->nlo * vx,
					OP_UNION);
				{
					bits_t t2 = cur;
					cur = nxt;
					nxt = t2;
				}
			}
			while (L < count)
			{
				i64 step = imin(L, count - L);
				b = (ignore ? L + step == count : L == 1) ? fc->nlo : 0;
				for (int d = 0; d < nlead; d++)
				{
					o1[d] = sg * b * fc->v[d];
					o2[d] = sg * (b + step) * fc->v[d];
				}
				bits_pair(&nxt, g, &cur, o1, sg * b * vx, &cur, o2, sg * (b + step) * vx, op);
				{
					bits_t t2 = cur;
					cur = nxt;
					nxt = t2;
				}
				L += step;
			}
		}
		else if (fc->type == 2)
		{
			bits_rows(&nxt, g, &cur, fc->m, fc->rows, upp, erode, ignore);
			{
				bits_t t2 = cur;
				cur = nxt;
				nxt = t2;
			}
		}
	}
	free(nxt.w);
	*res = cur;
}

/* Bits of word k (columns 64k .. 64k + 63) inside [c0, c1). */
static inline u64 bits_word_mask(i64 k, i64 c0, i64 c1)
{
	i64 a = k * 64;
	i64 lo = c0 - a, hi = c1 - a;
	u64 m;
	if (lo <= 0 && hi >= 64)
	{
		return ~(u64)0;
	}
	if (hi <= 0 || lo >= 64 || hi <= lo)
	{
		return 0;
	}
	if (lo < 0)
	{
		lo = 0;
	}
	if (hi > 64)
	{
		hi = 64;
	}
	m = hi == 64 ? ~(u64)0 : (((u64)1 << hi) - 1);
	return m & ~(((u64)1 << lo) - 1);
}

/* Every bit outside the extent (rows outside ishape within the padding, columns outside
 * [c0, c1)) set to v. */
static void bits_outside(bits_t *B, const grid_t *g, const i64 *ishape, const i64 *pad, i64 c0,
	i64 c1, int v)
{
	i64 nw = B->nw;
	i64 k0 = c0 >> 6, k1 = (c1 - 1) >> 6;
	int nt = nthreads_for(B->nrows * (BITS_ROW + nw));
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < B->nrows; r++)
	{
		i64 cc[MAXLEAD];
		int in = 1;
		u64 *w = B->w + r * nw;
		grid_coords(g, r, cc);
		for (int d = 0; d < g->nlead; d++)
		{
			if (cc[d] < pad[d] || cc[d] >= pad[d] + ishape[d])
			{
				in = 0;
			}
		}
		if (!in)
		{
			memset(w, v ? 0xff : 0, sizeof(u64) * (size_t)nw);
			continue;
		}
		for (i64 k = 0; k < nw; k++)
		{
			u64 m;
			if (k > k0 && k < k1)
			{
				k = k1 - 1;
				continue;
			}
			m = bits_word_mask(k, c0, c1);
			if (v)
			{
				w[k] |= ~m;
			}
			else
			{
				w[k] &= m;
			}
		}
	}
}

/* Estimated number of runs (0 -> 1 transitions) in a bitset, from at most 256 rows spread
 * over it. */
static i64 bits_estimate_runs(const bits_t *B)
{
	i64 n = 0, nw = B->nw;
	i64 step = B->nrows > 256 ? B->nrows / 256 : 1;
	for (i64 r = 0; r < B->nrows; r += step)
	{
		const u64 *w = B->w + r * nw;
		u64 carry = 0;
		for (i64 k = 0; k < nw; k++)
		{
			n += rr_popcount64(w[k] & ~((w[k] << 1) | carry));
			carry = w[k] >> 63;
		}
	}
	return n * step;
}

/* A chain of dilations / erosions by one program on the bitset of an extent, without
 * runs in between: step i erodes when steps[i] != 0.  Every step's result is clipped to
 * the extent; with flags & RR_BORDER_IGNORE an erosion reads the outside of the extent as
 * foreground (the definition of the border rule "ignore"), else as background (flags and
 * own: as rr_morph for that rule's first erosion).  Needs
 * pixel-aligned data and element (as the bitset engine).  pad: the element's lead reach;
 * the result is that of the steps one by one.  Returns the number of steps done (the
 * chain stops early when a step leaves fewer runs than bitset words), < 0 on error. */
static int rr_morph_chain_body(const i64 *ptr, const i64 *s, const i64 *e, int nlead,
	const i64 *ishape, const i64 *pad, i64 x0, i64 x1, const i64 *prog, i64 nprog,
	i64 nsteps, const i64 *steps, i64 upp, int flags, const i64 *own, rr_out_t *out)
{
	int ign = (flags & RR_BORDER_IGNORE) != 0;
	grid_t g;
	i64 wshape[MAXLEAD];
	prog_t p;
	rs_t A;
	bits_t acc;
	i64 xr_all = 0, px0, px1, xpad, bx0, nw, done = 0;
	memset(out, 0, sizeof(*out));
	if (nlead < 1 || nlead > MAXLEAD || nsteps < 1)
	{
		return -1;
	}
	if (prog_parse(&p, prog, nprog, nlead) != 0)
	{
		return -2;
	}
	for (int d = 0; d < nlead; d++)
	{
		wshape[d] = ishape[d] + 2 * pad[d];
	}
	grid_init(&g, nlead, wshape);
	rs_from_input(&A, &g, ptr, s, e, ishape, pad);
	for (int t = 0; t < p.nt; t++)
	{
		i64 ld[MAXLEAD], xr;
		term_reach(&p.t[t], nlead, ld, &xr);
		xr_all = imax(xr_all, xr);
	}
	px0 = x0 / upp;
	px1 = x1 / upp;
	xpad = (xr_all + upp - 1) / upp;
	bx0 = px0 - xpad;
	nw = (px1 - px0 + 2 * xpad + 63) / 64 + 1;
	/* the first step starts from the runs, as rr_morph_body's bitset engine (its x
	 * factors on runs; an erosion under "ignore" with the outside within the reach added
	 * as foreground runs, as there) */
	if (steps[0] != 0 && ign)
	{
		rs_pad_ignore(&A, &g, ishape, pad, pad, x0, x1, ((xr_all + upp - 1) / upp) * upp,
			xr_all, (flags & RR_SE_ORIGIN) != 0, (flags & RR_SE_CENTRED) != 0, p.nt > 0, own);
	}
	acc.w = NULL;
	if (p.nt == 0)
	{
		bits_pack(&acc, &A, g.nrows, nw, bx0, upp);
	}
	for (i64 st = 0; st < nsteps; st++)
	{
		int erode = steps[st] != 0;
		int ignore = erode && ign;
		const rs_t *runs = st == 0 ? &A : NULL;
		bits_t res;
		int have = 0;
		/* the input of a later step lies in the extent; an erosion under "ignore" reads
		 * the outside as foreground */
		if (ignore && st > 0)
		{
			bits_outside(&acc, &g, ishape, pad, px0 - bx0, px1 - bx0, 1);
		}
		for (int t = 0; t < p.nt; t++)
		{
			bits_t cur;
			bits_term(&cur, &g, &acc, runs, nw, bx0, &p.t[t], nlead, erode, ignore, upp);
			if (!have)
			{
				res = cur;
				have = 1;
			}
			else
			{
				i64 tot = res.nrows * res.nw;
				int nt = nthreads_for(tot);
				i64 i;
#pragma omp parallel for schedule(static) num_threads(nt)
				for (i = 0; i < tot; i++)
				{
					if (erode)
					{
						res.w[i] &= cur.w[i];
					}
					else
					{
						res.w[i] |= cur.w[i];
					}
				}
				free(cur.w);
			}
		}
		if (have)
		{
			free(acc.w);
			acc = res;
		}
		if (runs)
		{
			rs_free(&A);
		}
		bits_outside(&acc, &g, ishape, pad, px0 - bx0, px1 - bx0, 0);
		done = st + 1;
		/* a result with fewer runs than bitset words (estimated from a sample of rows)
		 * goes on as runs: the run engine is then cheaper than the remaining passes over
		 * every word */
		if (done < nsteps && bits_estimate_runs(&acc) < g.nrows * nw)
		{
			break;
		}
	}
	emit_bits(out, &g, &acc, ishape, pad, bx0, upp, px0, px1);
	free(acc.w);
	prog_free(&p);
	return (int)done;
}

/* --------------------------------------------------------------- scan fill --- */
/* Polygon edges (ylo < yhi, dir +1 / -1) to runs at row centres y = k + 0.5: the same
 * crossings and rules as realrun/scanfill.py (rule 0 nonzero, 1 even-odd; rounding 0
 * nearest, 1 inner, 2 outer).  Output: out->ptr holds the row of every run (n entries,
 * rows ascending), out->s / out->e the endpoints in lattice units; *ncross the
 * crossings. */
typedef struct
{
	double x;
	i64 d;
} sf_cross_t;

static int sf_cmp(const void *a, const void *b)
{
	double u = ((const sf_cross_t *)a)->x, v = ((const sf_cross_t *)b)->x;
	return (u > v) - (u < v);
}

static double sf_round(double v, int how)
{
	if (how == 0)
	{
		return nearbyint(v);
	}
	return how > 0 ? ceil(v) : floor(v);
}

static int rr_scan_fill_body(i64 ne, const double *ylo, const double *xlo, const double *yhi,
	const double *xhi, const i64 *dir, double inv_q, int rule, int rounding, i64 *ncross,
	rr_out_t *out)
{
	i64 kmin = 0, kmax = 0, nrows, tot = 0, n = 0;
	i64 *k0, *k1, *rowoff, *fill, *nrun;
	sf_cross_t *cr;
	i64 *ok, *os, *oe;
	int lo_how = 0, hi_how = 0;
	memset(out, 0, sizeof(*out));
	*ncross = 0;
	if (ne <= 0)
	{
		return 0;
	}
	if (rounding == 1)
	{
		lo_how = 1;
		hi_how = -1;
	}
	else if (rounding == 2)
	{
		lo_how = -1;
		hi_how = 1;
	}
	k0 = (i64 *)xmalloc(sz_arr(sizeof(i64), ne));
	k1 = (i64 *)xmalloc(sz_arr(sizeof(i64), ne));
	for (i64 i = 0; i < ne; i++)
	{
		k0[i] = (i64)ceil(ylo[i] - 0.5);
		k1[i] = (i64)ceil(yhi[i] - 0.5);
		if (k1[i] > k0[i])
		{
			if (tot == 0)
			{
				kmin = k0[i];
				kmax = k1[i];
			}
			kmin = imin(kmin, k0[i]);
			kmax = imax(kmax, k1[i]);
			tot += k1[i] - k0[i];
		}
	}
	*ncross = tot;
	if (tot == 0)
	{
		free(k0);
		free(k1);
		return 0;
	}
	nrows = kmax - kmin;
	rowoff = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
	for (i64 i = 0; i < ne; i++)
	{
		for (i64 k = k0[i]; k < k1[i]; k++)
		{
			rowoff[k - kmin + 1]++;
		}
	}
	for (i64 r = 0; r < nrows; r++)
	{
		rowoff[r + 1] += rowoff[r];
	}
	fill = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	memcpy(fill, rowoff, sizeof(i64) * (size_t)nrows);
	cr = (sf_cross_t *)xmalloc(sz_arr(sizeof(sf_cross_t), tot));
	for (i64 i = 0; i < ne; i++)
	{
		double dx = xhi[i] - xlo[i], dy = yhi[i] - ylo[i];
		for (i64 k = k0[i]; k < k1[i]; k++)
		{
			double yc = (double)k + 0.5;
			sf_cross_t *c = &cr[fill[k - kmin]++];
			c->x = xlo[i] + ((yc - ylo[i]) * dx) / dy;
			c->d = dir[i];
		}
	}
	free(fill);
	free(k0);
	free(k1);
	nrun = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
	/* a row writes at most half its crossings, at its crossing offset */
	ok = (i64 *)xmalloc(sz_arr(sizeof(i64), tot));
	os = (i64 *)xmalloc(sz_arr(sizeof(i64), tot));
	oe = (i64 *)xmalloc(sz_arr(sizeof(i64), tot));
	{
		int nt = nthreads_for(tot * 8);
		i64 r;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt)
		for (r = 0; r < nrows; r++)
		{
			i64 a = rowoff[r], b = rowoff[r + 1], m = 0, w = 0;
			double cs = 0, ce = 0;
			int open = 0;
			if (b - a > 1)
			{
				qsort(cr + a, (size_t)(b - a), sizeof(sf_cross_t), sf_cmp);
			}
			for (i64 j = a; j < b; j++)
			{
				int inside;
				w += rule == 0 ? cr[j].d : 1;
				inside = rule == 0 ? w != 0 : (w & 1) != 0;
				if (!inside || j + 1 >= b || !(cr[j + 1].x > cr[j].x))
				{
					continue;
				}
				if (open && cr[j].x == ce)
				{
					ce = cr[j + 1].x;
					continue;
				}
				if (open)
				{
					os[a + m] = (i64)sf_round(cs * inv_q, lo_how);
					oe[a + m] = (i64)sf_round(ce * inv_q, hi_how);
					m += oe[a + m] > os[a + m];
				}
				cs = cr[j].x;
				ce = cr[j + 1].x;
				open = 1;
			}
			if (open)
			{
				os[a + m] = (i64)sf_round(cs * inv_q, lo_how);
				oe[a + m] = (i64)sf_round(ce * inv_q, hi_how);
				m += oe[a + m] > os[a + m];
			}
			for (i64 j = 0; j < m; j++)
			{
				ok[a + j] = kmin + r;
			}
			nrun[r] = m;
		}
	}
	for (i64 r = 0; r < nrows; r++)
	{
		i64 a = rowoff[r];
		if (n != a)
		{
			memmove(ok + n, ok + a, sizeof(i64) * (size_t)nrun[r]);
			memmove(os + n, os + a, sizeof(i64) * (size_t)nrun[r]);
			memmove(oe + n, oe + a, sizeof(i64) * (size_t)nrun[r]);
		}
		n += nrun[r];
	}
	free(nrun);
	free(rowoff);
	free(cr);
	out->n = n;
	out->ptr = ok;
	out->s = os;
	out->e = oe;
	return 0;
}

/* --------------------------------------------------------------- set operations --- */
/* a op b for two run sets indexed by the same rows (row-parallel merges). */
static int rr_setop_body(i64 nrows, const i64 *ap, const i64 *as, const i64 *ae, const i64 *bp,
	const i64 *bs, const i64 *be, int op, rr_out_t *out)
{
	i64 na = ap[nrows] - ap[0], nb = bp[nrows] - bp[0];
	int nt = nthreads_for(na + nb + nrows / 4);
	i64 nch = chunk_count(nrows, nt);
	i64 *bnd, *cnt, *base, tot = 0;
	vec2_t *v;
	memset(out, 0, sizeof(*out));
	/* chunk bounds balanced on the runs of a and b (rows are uneven in 3-D) */
	bnd = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	bnd[0] = 0;
	for (i64 c = 1; c < nch; c++)
	{
		i64 want = ((na + nb) * c) / nch, lo = bnd[c - 1], hi = nrows;
		while (lo < hi)
		{
			i64 mid = (lo + hi) / 2;
			if ((ap[mid] - ap[0]) + (bp[mid] - bp[0]) < want)
			{
				lo = mid + 1;
			}
			else
			{
				hi = mid;
			}
		}
		bnd[c] = lo;
	}
	bnd[nch] = nrows;
	cnt = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	v = (vec2_t *)xcalloc((size_t)nch, sizeof(vec2_t));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 r0 = bnd[c], r1 = bnd[c + 1];
		v2_init(&v[c], (ap[r1] - ap[r0]) + (bp[r1] - bp[r0]) + 16);
		for (i64 r = r0; r < r1; r++)
		{
			i64 before = v[c].n;
			i64 i = ap[r], j = bp[r];
			i64 la = ap[r + 1] - i, lb = bp[r + 1] - j;
			cnt[r] = 0;
			/* most rows of a sparse 3-D set are empty: skip them without a merge */
			if (la == 0 && lb == 0)
			{
				continue;
			}
			if (la == 0 || lb == 0)
			{
				if (op == OP_INTER || (la == 0 && op == OP_DIFF))
				{
					continue;
				}
			}
			merge_op(op, as + i, ae + i, la, 0, bs + j, be + j, lb, 0, &v[c]);
			cnt[r] = v[c].n - before;
		}
	}
	base = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	for (i64 c = 0; c < nch; c++)
	{
		base[c] = tot;
		tot += v[c].n;
	}
	out->n = tot;
	out->ptr = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 m = v[c].n, p = base[c];
		if (m)
		{
			memcpy(out->s + p, v[c].s, sizeof(i64) * (size_t)m);
			memcpy(out->e + p, v[c].e, sizeof(i64) * (size_t)m);
		}
		for (i64 r = bnd[c]; r < bnd[c + 1]; r++)
		{
			out->ptr[r] = p;
			p += cnt[r];
		}
		v2_free(&v[c]);
	}
	out->ptr[nrows] = tot;
	free(base);
	free(v);
	free(cnt);
	free(bnd);
	return 0;
}

/* ----------------------------------------------------------- dense conversion --- */
/* boolean mask (rows x W bytes, 0/1) -> runs in units (pixel * upp), indexed by row */
static int rr_from_dense_body(const uint8_t *m, i64 rows, i64 W, i64 upp, rr_out_t *out)
{
	i64 nw = (W + 63) / 64;
	u64 *bits = (u64 *)xmalloc(sz_arr(sizeof(u64), rows * nw + 1));
	i64 *cnt = (i64 *)xcalloc((size_t)(rows + 1), sizeof(i64));
	int nt = nthreads_for(rows * W / 8);
	memset(out, 0, sizeof(*out));
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < rows; r++)
	{
		cnt[r] = RR_PICK(dense_row_bits)(m + r * W, bits + r * nw, W, nw);
	}
	emit_bitrows(out, bits, rows, nw, cnt, 0, upp, nt);
	free(bits);
	free(cnt);
	return 0;
}

/* runs (indexed by the rows of the box) -> bytes (rows x W), x offset x0 px.  Returns 1
 * (nothing written) when an endpoint is not on a pixel boundary; checked = 1: the caller
 * knows they all are. */
/* rows with fewer than W / 3 runs are painted run by run (memset); denser rows (runs a
 * few pixels apart) go through boundary bits and a prefix-xor.  Measured on the bench
 * inputs: memset is as fast or faster down to speckle at 50 % fill, and 10 % faster on
 * 3-D porous volumes. */
#ifndef TD_RUNS_PER_BYTE
#define TD_RUNS_PER_BYTE 3
#endif

/* Paints one run of a row that was cleared first; the runs of a row are painted in their
 * order (sorted, disjoint).  A run of at most TD_SHORT_RUN bytes is painted with one
 * fixed-size store of ones that may reach past its end, then one store of zeros at its end
 * puts back the zeros there: the ones end before end + TD_SHORT_RUN, and a later run of the
 * row starts at or after the end, so it is painted after.  Two fixed stores and one
 * predictable branch per run, in place of a call to memset with a short, varying length
 * (about 4 ns a run with glibc and 8 ns with the Windows runtime).  Longer runs, and runs
 * that end within TD_SHORT_RUN bytes of the row's end, use memset.  -D RR_FILL_MEMSET keeps
 * memset for every run (to compare). */
#define TD_SHORT_RUN 32

RR_INLINE void fill_run(uint8_t *row, i64 a, i64 c, i64 W)
{
#ifndef RR_FILL_MEMSET
	static const uint8_t ones[TD_SHORT_RUN] = {
		1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
		1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1};
	static const uint8_t zeros[TD_SHORT_RUN] = {0};
	if (c - a <= TD_SHORT_RUN && c + TD_SHORT_RUN <= W)
	{
		memcpy(row + a, ones, TD_SHORT_RUN);
		memcpy(row + c, zeros, TD_SHORT_RUN);
		return;
	}
#else
	(void)W;
#endif
	memset(row + a, 1, (size_t)(c - a));
}

static int rr_to_dense_body(const i64 *rp, const i64 *s, const i64 *e, i64 rows, i64 W, i64 upp,
	i64 x0px, int checked, uint8_t *m)
{
	i64 n = rp[rows] - rp[0];
	i64 nw = (W + 63) / 64;
	int nt = nthreads_for(rows * W / 8 + n);
	int sh = rr_ctz64((u64)upp);
	if (!checked)
	{
		u64 bad = 0;
		for (i64 i = rp[0]; i < rp[rows]; i++)
		{
			bad |= (u64)(s[i] | e[i]);
		}
		if (bad & (u64)(upp - 1))
		{
			return 1;
		}
	}
#pragma omp parallel num_threads(nt)
	{
		u64 *b = (u64 *)xmalloc(sz_arr(sizeof(u64), nw + 1));
		i64 r;
#pragma omp for schedule(static)
		for (r = 0; r < rows; r++)
		{
			uint8_t *row = m + r * W;
			if (rp[r] == rp[r + 1])
			{
				memset(row, 0, (size_t)W);
				continue;
			}
			if ((rp[r + 1] - rp[r]) * TD_RUNS_PER_BYTE <= W)
			{
				/* few runs for the row's width: clear and fill each run (copies in locals,
				 * which the byte stores cannot alias) */
				const i64 *rs = s, *re = e;
				const i64 w = W, x0 = x0px, i1 = rp[r + 1];
				const int k = sh;
				memset(row, 0, (size_t)w);
				for (i64 i = rp[r]; i < i1; i++)
				{
					i64 a = (rs[i] >> k) - x0, c = (re[i] >> k) - x0;
					a = imax(imin(a, w), 0);
					c = imax(imin(c, w), a);
					fill_run(row, a, c, w);
				}
				continue;
			}
			/* toggle a bit at every run boundary, then prefix-xor: branch-free for the
			 * many short runs of speckle (runs of a row are disjoint) */
			memset(b, 0, sizeof(u64) * (size_t)(nw + 1));
			for (i64 i = rp[r]; i < rp[r + 1]; i++)
			{
				i64 a = (s[i] >> sh) - x0px, c = (e[i] >> sh) - x0px;
				a = imax(imin(a, W), 0);
				c = imax(imin(c, W), a);
				b[a >> 6] ^= (u64)1 << (a & 63);
				b[c >> 6] ^= (u64)1 << (c & 63);
			}
			RR_PICK(edges_to_dense_row)(row, b, W, nw);
		}
		free(b);
	}
	return 0;
}

/* ------------------------------------------------------- grey in a Domain --- */
/* Pixel runs with CSR over rows: off[rows + 1]. */
typedef struct
{
	i64 rows;
	i64 *off;
	i64 *s, *e;    /* pixels */
	i64 *pos;      /* packed position of the first pixel of each run (support stores) */
	i64 npix;
} prun_t;

static void prun_build(prun_t *p, i64 rows, const i64 *ptr, const i64 *s, const i64 *e,
	i64 upp)
{
	int sh = rr_ctz64((u64)upp);
	i64 n = ptr[rows] - ptr[0];
	s += ptr[0];
	e += ptr[0];
	p->rows = rows;
	p->off = (i64 *)xmalloc(sz_arr(sizeof(i64), rows + 1));
	p->s = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	p->e = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	p->pos = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	p->npix = 0;
	for (i64 r = 0; r <= rows; r++)
	{
		p->off[r] = ptr[r] - ptr[0];
	}
	for (i64 i = 0; i < n; i++)
	{
		p->s[i] = s[i] >> sh;
		p->e[i] = e[i] >> sh;
		p->pos[i] = p->npix;
		p->npix += p->e[i] - p->s[i];
	}
}

static void prun_free(prun_t *p)
{
	free(p->off);
	free(p->s);
	free(p->e);
	free(p->pos);
}

/* index of the run of row r containing pixel x (runs are sorted), or -1 */
static inline i64 prun_find(const prun_t *p, i64 r, i64 x)
{
	i64 lo = p->off[r], hi = p->off[r + 1];
	while (lo < hi)
	{
		i64 mid = (lo + hi) / 2;
		if (p->e[mid] <= x)
		{
			lo = mid + 1;
		}
		else
		{
			hi = mid;
		}
	}
	if (lo < p->off[r + 1] && p->s[lo] <= x)
	{
		return lo;
	}
	return -1;
}

/* window max (or min) of width 2R+1 by doubling with overlap:  out[x] = max buf[x..x+2R] */
static void window_ext(double *buf, i64 n, i64 R, int ismin, double *tmp)
{
	i64 k = 2 * R + 1, L = 1;
	if (R == 0)
	{
		return;
	}
	/* buf holds n + 2R values; after the loop buf[x] = ext(buf[x .. x + L - 1]) */
	memcpy(tmp, buf, sizeof(double) * (size_t)(n + 2 * R));
	while (2 * L <= k)
	{
		i64 m = n + 2 * R - L;
		for (i64 x = 0; x < m; x++)
		{
			double a = tmp[x], b = tmp[x + L];
			if (ismin)
			{
				if (b < a)
				{
					a = b;
				}
			}
			else
			{
				if (b > a)
				{
					a = b;
				}
			}
			tmp[x] = a;
		}
		L *= 2;
	}
	for (i64 x = 0; x < n; x++)
	{
		double a = tmp[x], b = tmp[x + k - L];
		if (ismin)
		{
			if (b < a)
			{
				a = b;
			}
		}
		else
		{
			if (b > a)
			{
				a = b;
			}
		}
		buf[x] = a;
	}
}

/* Grey dilation (erode=0) / erosion (erode=1) by a box inside a Domain.
 * vals may be out itself: every read of vals happens before the first write to out.
 * vals: the array (rows x W doubles, rows = prod(lead)); dom: Domain runs; sup[k]: support
 * run sets, sup[nlead] for the x pass and sup[a] for the pass of leading axis a (only the
 * passes with r > 0 are used); outd: the output Domain.  out: a full array that already
 * holds the input values; the result is written on the output Domain only. */
static int rr_grey_body(const double *vals, int nlead, const i64 *lead, i64 W, i64 upp,
	const i64 *dk, const i64 *ds, const i64 *de,
	const i64 *const *supk, const i64 *const *sups, const i64 *const *supe,
	const i64 *ok_, const i64 *os, const i64 *oe,
	const i64 *radii, int erode, double *out)
{
	grid_t g;
	prun_t D, S, O, P;
	double *cur, *nxt;
	double inf = INFINITY;
	int nt;
	i64 last = -1;   /* index into sup of the store that holds `cur` */
	grid_init(&g, nlead, lead);
	if (!erode)
	{
		inf = -inf;
	}
	prun_build(&D, g.nrows, dk, ds, de, upp);
	prun_build(&S, g.nrows, supk[nlead], sups[nlead], supe[nlead], upp);
	cur = (double *)xmalloc(sz_arr(sizeof(double), S.npix + 1));
	nt = nthreads_for(S.npix * 2 + g.nrows);
	/* x pass */
	{
		i64 R = radii[nlead];
#pragma omp parallel num_threads(nt)
		{
			i64 cap = 1024;
			double *buf = (double *)xmalloc(sz_arr(sizeof(double), cap));
			double *tmp = (double *)xmalloc(sz_arr(sizeof(double), cap));
			i64 r;
#pragma omp for schedule(dynamic, 64)
			for (r = 0; r < g.nrows; r++)
			{
				const double *vrow = vals + r * W;
				i64 d0 = D.off[r], d1 = D.off[r + 1];
				for (i64 i = S.off[r]; i < S.off[r + 1]; i++)
				{
					i64 a = S.s[i] - R, b = S.e[i] + R, len = S.e[i] - S.s[i];
					i64 di = d0;
					if (b - a + 8 > cap)
					{
						cap = (b - a + 8) * 2;
						buf = (double *)xrealloc(buf, sz_arr(sizeof(double), cap));
						tmp = (double *)xrealloc(tmp, sz_arr(sizeof(double), cap));
					}
					for (i64 x = a; x < b; x++)
					{
						buf[x - a] = inf;
					}
					/* domain pixels inside [a, b) */
					while (di < d1 && D.e[di] <= a)
					{
						di++;
					}
					for (; di < d1 && D.s[di] < b; di++)
					{
						i64 xa = imax(D.s[di], a), xb = imin(D.e[di], b);
						for (i64 x = xa; x < xb; x++)
						{
							buf[x - a] = vrow[x];
						}
					}
					window_ext(buf, len, R, erode, tmp);
					memcpy(cur + S.pos[i], buf, sizeof(double) * (size_t)len);
				}
			}
			free(buf);
			free(tmp);
		}
	}
	last = nlead;
	P = S;
	/* leading passes, last leading axis first */
	for (int a = nlead - 1; a >= 0; a--)
	{
		i64 R = radii[a];
		if (R == 0)
		{
			continue;
		}
		prun_build(&S, g.nrows, supk[a], sups[a], supe[a], upp);
		nxt = (double *)xmalloc(sz_arr(sizeof(double), S.npix + 1));
		nt = nthreads_for(S.npix * (2 * R + 1) + g.nrows);
		i64 r;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt)
		for (r = 0; r < g.nrows; r++)
		{
			i64 cc[MAXLEAD];
			int first = 1;
			if (S.off[r] == S.off[r + 1])
			{
				continue;
			}
			grid_coords(&g, r, cc);
			/* offsets outer, runs inner: every run of row r lies inside one run of each
			 * source row (supports nest), found by walking both sorted lists once */
			for (i64 t = -R; t <= R; t++)
			{
				i64 ca = cc[a] + t, rr, j, j1;
				if (ca < 0 || ca >= g.shape[a])
				{
					continue;
				}
				rr = r + t * g.stride[a];
				j = P.off[rr];
				j1 = P.off[rr + 1];
				for (i64 i = S.off[r]; i < S.off[r + 1]; i++)
				{
					i64 xs = S.s[i], len = S.e[i] - S.s[i];
					double *restrict d = nxt + S.pos[i];
					const double *restrict src;
					while (j < j1 && P.e[j] <= xs)
					{
						j++;
					}
					src = cur + P.pos[j] + (xs - P.s[j]);
					if (first)
					{
						memcpy(d, src, sizeof(double) * (size_t)len);
					}
					else if (erode)
					{
						for (i64 x = 0; x < len; x++)
						{
							double v = src[x];
							if (v < d[x])
							{
								d[x] = v;
							}
						}
					}
					else
					{
						for (i64 x = 0; x < len; x++)
						{
							double v = src[x];
							if (v > d[x])
							{
								d[x] = v;
							}
						}
					}
				}
				first = 0;
			}
		}
		free(cur);
		prun_free(&P);
		cur = nxt;
		P = S;
		last = a;
	}
	(void)last;
	/* write the output Domain */
	prun_build(&O, g.nrows, ok_, os, oe, upp);
	nt = nthreads_for(O.npix + g.nrows);
	i64 r;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt)
	for (r = 0; r < g.nrows; r++)
	{
		i64 j = P.off[r], j1 = P.off[r + 1];
		for (i64 i = O.off[r]; i < O.off[r + 1]; i++)
		{
			i64 x = O.s[i];
			while (x < O.e[i])
			{
				i64 m;
				while (j < j1 && P.e[j] <= x)
				{
					j++;
				}
				if (j >= j1)
				{
					break;
				}
				if (P.s[j] > x)
				{
					x = imin(P.s[j], O.e[i]);
					continue;
				}
				m = imin(O.e[i], P.e[j]) - x;
				memcpy(out + r * W + x, cur + P.pos[j] + (x - P.s[j]), sizeof(double) * (size_t)m);
				x += m;
			}
		}
	}
	free(cur);
	prun_free(&P);
	prun_free(&O);
	prun_free(&D);
	return 0;
}

/* an array of n doubles from the block cache (release with rr_free) */
static double *rr_alloc_f64_body(i64 n)
{
	return (double *)xmalloc(sz_arr(sizeof(double), n + 1));
}

/* parallel float32 -> float64 copy */
RR_API void rr_copy_f32(double *dst, const float *src, i64 n)
{
	int nt = nthreads_for(n / 4);
	i64 i;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (i = 0; i < n; i++)
	{
		dst[i] = (double)src[i];
	}
}

/* parallel copy (the output array of grey ops starts as a copy of the input) */
RR_API void rr_copy(double *dst, const double *src, i64 n)
{
	int nt = nthreads_for(n / 4);
	i64 nch = nt;
	if (nch < 1)
	{
		nch = 1;
	}
	i64 c;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 a = (n * c) / nch, b = (n * (c + 1)) / nch;
		memcpy(dst + a, src + a, sizeof(double) * (size_t)(b - a));
	}
}

/* =============================================================== region families === */
/* A family is several run sets in one store: eptr (m + 1) gives the runs of element i,
 * [eptr[i], eptr[i + 1]); each element has a leading-axis box blo / bsh (m x nlead; shape
 * 0 for an empty element) and a CSR row index over that box: the rows of element i are
 * rptr[roff[i] .. roff[i] + rows_i] (absolute run positions; rows_i = prod(bsh[i]), 0 for
 * an empty element).  Runs of an element are in (row, start) order, normalised. */
typedef struct
{
	i64 m;
	i64 nlead;
	const i64 *eptr, *s, *e, *blo, *bsh, *roff, *rptr;
} rr_fam_in_t;

typedef struct
{
	i64 m, n, nrp;
	i64 *eptr, *s, *e, *blo, *bsh, *roff, *rptr;
} rr_fam_t;

/* growable runs with one extra column (row index or label) */
typedef struct
{
	i64 n, cap;
	i64 *s, *e, *r;
} vec3_t;

static void v3_init(vec3_t *v, i64 cap)
{
	if (cap < 16)
	{
		cap = 16;
	}
	v->n = 0;
	v->cap = cap;
	v->s = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
	v->e = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
	v->r = (i64 *)xmalloc(sz_arr(sizeof(i64), cap));
}

static void v3_reserve(vec3_t *v, i64 need)
{
	if (v->n + need > v->cap)
	{
		i64 c = v->cap * 2;
		if (c < v->n + need)
		{
			c = v->n + need;
		}
		v->s = (i64 *)xrealloc(v->s, sz_arr(sizeof(i64), c));
		v->e = (i64 *)xrealloc(v->e, sz_arr(sizeof(i64), c));
		v->r = (i64 *)xrealloc(v->r, sz_arr(sizeof(i64), c));
		v->cap = c;
	}
}

static void v3_free(vec3_t *v)
{
	free(v->s);
	free(v->e);
	free(v->r);
	memset(v, 0, sizeof(*v));
}

static inline i64 fam_rows(const rr_fam_in_t *F, i64 i)
{
	return F->roff[i + 1] - F->roff[i] - 1;
}

/* row index (local to element i's box) of global coordinates c, or -1 outside the box */
static inline i64 fam_local(const rr_fam_in_t *F, i64 i, const i64 *c)
{
	i64 r = 0;
	for (int d = 0; d < F->nlead; d++)
	{
		i64 v = c[d] - F->blo[i * F->nlead + d], n = F->bsh[i * F->nlead + d];
		if (v < 0 || v >= n)
		{
			return -1;
		}
		r = r * n + v;
	}
	return r;
}

/* boxes and row index of a family whose eptr, n and m are set, from the global leading
 * coordinates of every run (n x nlead; runs grouped by element, in row order) */
static void fam_finish(rr_fam_t *o, int nlead, const i64 *coords)
{
	i64 m = o->m;
	i64 *nr = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	int nt = nthreads_for(o->n + m * 4);
	o->blo = (i64 *)xcalloc((size_t)(i64_mul(m, nlead) + 1), sizeof(i64));
	o->bsh = (i64 *)xcalloc((size_t)(i64_mul(m, nlead) + 1), sizeof(i64));
	o->roff = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	i64 i;
#pragma omp parallel for schedule(dynamic, 256) num_threads(nt)
	for (i = 0; i < m; i++)
	{
		i64 a = o->eptr[i], b = o->eptr[i + 1], rows = 1;
		if (a == b)
		{
			nr[i] = 0;
			continue;
		}
		for (int d = 0; d < nlead; d++)
		{
			i64 lo = coords[a * nlead + d], hi = lo;
			for (i64 p = a + 1; p < b; p++)
			{
				i64 v = coords[p * nlead + d];
				lo = imin(lo, v);
				hi = imax(hi, v);
			}
			o->blo[i * nlead + d] = lo;
			o->bsh[i * nlead + d] = hi - lo + 1;
			rows *= hi - lo + 1;
		}
		nr[i] = rows;
	}
	o->roff[0] = 0;
	for (i64 i = 0; i < m; i++)
	{
		o->roff[i + 1] = o->roff[i] + nr[i] + 1;
	}
	o->nrp = o->roff[m];
	o->rptr = (i64 *)xmalloc(sz_arr(sizeof(i64), o->nrp + 1));
#pragma omp parallel for schedule(dynamic, 256) num_threads(nt)
	for (i = 0; i < m; i++)
	{
		i64 a = o->eptr[i], b = o->eptr[i + 1], p = a, base = o->roff[i];
		i64 j = 0;
		for (; p < b; p++)
		{
			i64 loc = 0;
			for (int d = 0; d < nlead; d++)
			{
				loc = loc * o->bsh[i * nlead + d] + (coords[p * nlead + d]
					- o->blo[i * nlead + d]);
			}
			while (j <= loc)
			{
				o->rptr[base + j++] = p;
			}
		}
		while (j <= nr[i])
		{
			o->rptr[base + j++] = b;
		}
	}
	free(nr);
}

static void fam_out_zero(rr_fam_t *o)
{
	memset(o, 0, sizeof(*o));
}

/* Family arrays from runs grouped by element: elem (n, non-decreasing in [0, m)) and global
 * leading coordinates; the runs themselves stay with the caller (out->s / out->e NULL). */
static int rr_fam_build_body(i64 m, int nlead, i64 n, const i64 *elem, const i64 *coords, rr_fam_t *out)
{
	fam_out_zero(out);
	if (nlead < 1 || nlead > MAXLEAD)
	{
		return -1;
	}
	out->m = m;
	out->n = n;
	out->eptr = (i64 *)xcalloc((size_t)(m + 2), sizeof(i64));
	for (i64 p = 0; p < n; p++)
	{
		if (elem[p] < 0 || elem[p] >= m || (p && elem[p] < elem[p - 1]))
		{
			free(out->eptr);
			out->eptr = NULL;
			return -2;
		}
		out->eptr[elem[p] + 1]++;
	}
	for (i64 i = 0; i < m; i++)
	{
		out->eptr[i + 1] += out->eptr[i];
	}
	fam_finish(out, nlead, coords);
	return 0;
}

/* Per-element exact sums: area (units), sum of (s + e)(e - s), sum of row * length per
 * leading axis (sc: m x nlead).  The caller checks that int64 cannot overflow. */
static int rr_fam_moments_body(const rr_fam_in_t *F, i64 *area, i64 *sx, i64 *sc)
{
	int nl = (int)F->nlead;
	int nt = nthreads_for(F->eptr[F->m] - F->eptr[0] + F->m * 4);
	i64 i;
#pragma omp parallel for schedule(dynamic, 256) num_threads(nt)
	for (i = 0; i < F->m; i++)
	{
		i64 nr = fam_rows(F, i), base = F->roff[i];
		i64 c[MAXLEAD], ar = 0, mx = 0, mc[MAXLEAD];
		grid_t g;
		for (int d = 0; d < nl; d++)
		{
			c[d] = 0;
			mc[d] = 0;
		}
		if (nr > 0)
		{
			grid_init(&g, nl, F->bsh + i * nl);
		}
		for (i64 j = 0; j < nr; j++)
		{
			i64 a = F->rptr[base + j], b = F->rptr[base + j + 1];
			if (a < b)
			{
				i64 rl = 0;
				for (i64 p = a; p < b; p++)
				{
					i64 l = F->e[p] - F->s[p];
					rl += l;
					mx += (F->s[p] + F->e[p]) * l;
				}
				ar += rl;
				for (int d = 0; d < nl; d++)
				{
					mc[d] += (c[d] + F->blo[i * nl + d]) * rl;
				}
			}
			grid_next(&g, c);
		}
		area[i] = ar;
		sx[i] = mx;
		for (int d = 0; d < nl; d++)
		{
			sc[i * nl + d] = mc[d];
		}
	}
	return 0;
}

/* chunk bounds over m items balanced on the prefix sums `work` (m + 1 entries) */
static i64 *balanced_bounds(const i64 *work, i64 m, i64 nch)
{
	i64 *bnd = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	bnd[0] = 0;
	for (i64 c = 1; c < nch; c++)
	{
		i64 want = (work[m] * c) / nch, lo = bnd[c - 1], hi = m;
		while (lo < hi)
		{
			i64 mid = (lo + hi) / 2;
			if (work[mid] < want)
			{
				lo = mid + 1;
			}
			else
			{
				hi = mid;
			}
		}
		bnd[c] = lo;
	}
	bnd[nch] = m;
	return bnd;
}

/* Hand chunk outputs (runs + local row in the element's output box) over to a family:
 * cnt[i] runs per element, olo / osh the output boxes (m x nlead). */
static void fam_from_chunks(rr_fam_t *out, i64 m, int nlead, vec3_t *v, const i64 *bnd,
	i64 nch, const i64 *cnt, const i64 *olo, const i64 *osh, int nt)
{
	i64 *coords;
	i64 *cbase = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	out->m = m;
	out->eptr = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	out->eptr[0] = 0;
	for (i64 i = 0; i < m; i++)
	{
		out->eptr[i + 1] = out->eptr[i] + cnt[i];
	}
	out->n = out->eptr[m];
	for (i64 c = 0; c < nch; c++)
	{
		cbase[c] = out->eptr[bnd[c]];
	}
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
	coords = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n * nlead + 1));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 p = cbase[c], q = 0;
		if (v[c].n)
		{
			memcpy(out->s + p, v[c].s, sizeof(i64) * (size_t)v[c].n);
			memcpy(out->e + p, v[c].e, sizeof(i64) * (size_t)v[c].n);
		}
		for (i64 i = bnd[c]; i < bnd[c + 1]; i++)
		{
			for (i64 k = 0; k < cnt[i]; k++, q++)
			{
				i64 r = v[c].r[q];
				for (int d = nlead - 1; d >= 0; d--)
				{
					i64 n = osh[i * nlead + d];
					coords[(p + q) * nlead + d] = olo[i * nlead + d] + r % n;
					r /= n;
				}
			}
		}
		v3_free(&v[c]);
	}
	fam_finish(out, nlead, coords);
	free(coords);
	free(cbase);
}

/* Element-wise a op b.  a_single / b_single: that operand is one region (a family of one)
 * broadcast to every element; m is the result count. */
static int rr_fam_setop_body(const rr_fam_in_t *A, int a_single, const rr_fam_in_t *B, int b_single,
	i64 m, int op, rr_fam_t *out)
{
	int nl = (int)A->nlead;
	i64 *work, *bnd, *cnt, *olo, *osh, nch;
	vec3_t *v;
	int nt;
	fam_out_zero(out);
	if (nl < 1 || nl > MAXLEAD || B->nlead != nl)
	{
		return -1;
	}
	work = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	work[0] = 0;
	for (i64 i = 0; i < m; i++)
	{
		i64 ia = a_single ? 0 : i, ib = b_single ? 0 : i;
		work[i + 1] = work[i] + 4 + (A->eptr[ia + 1] - A->eptr[ia]) + (B->eptr[ib + 1]
			- B->eptr[ib]) + fam_rows(A, ia) / 4 + fam_rows(B, ib) / 4;
	}
	nt = nthreads_for(work[m]);
	nch = chunk_count(m, nt);
	bnd = balanced_bounds(work, m, nch);
	cnt = (i64 *)xcalloc((size_t)(m + 1), sizeof(i64));
	olo = (i64 *)xcalloc((size_t)(i64_mul(m, nl) + 1), sizeof(i64));
	osh = (i64 *)xcalloc((size_t)(i64_mul(m, nl) + 1), sizeof(i64));
	v = (vec3_t *)xcalloc((size_t)nch, sizeof(vec3_t));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		vec3_t *vc = &v[c];
		vec2_t tmp;
		v3_init(vc, 64);
		v2_init(&tmp, 64);
		for (i64 i = bnd[c]; i < bnd[c + 1]; i++)
		{
			i64 ia = a_single ? 0 : i, ib = b_single ? 0 : i;
			i64 na = A->eptr[ia + 1] - A->eptr[ia], nb = B->eptr[ib + 1] - B->eptr[ib];
			i64 *lo = olo + i * nl, *sh = osh + i * nl, rows = 1, cc[MAXLEAD], q[MAXLEAD];
			int empty = 0;
			if (op == OP_INTER && (na == 0 || nb == 0))
			{
				continue;
			}
			if (op == OP_DIFF && na == 0)
			{
				continue;
			}
			if (na == 0 && nb == 0)
			{
				continue;
			}
			for (int d = 0; d < nl; d++)
			{
				i64 a0 = A->blo[ia * nl + d], a1 = a0 + A->bsh[ia * nl + d];
				i64 b0 = B->blo[ib * nl + d], b1 = b0 + B->bsh[ib * nl + d];
				i64 l, h;
				if (op == OP_INTER)
				{
					l = imax(a0, b0);
					h = imin(a1, b1);
				}
				else if (op == OP_DIFF || nb == 0)
				{
					l = a0;
					h = a1;
				}
				else if (na == 0)
				{
					l = b0;
					h = b1;
				}
				else
				{
					l = imin(a0, b0);
					h = imax(a1, b1);
				}
				if (h <= l)
				{
					empty = 1;
					break;
				}
				lo[d] = l;
				sh[d] = h - l;
				rows *= h - l;
			}
			if (empty)
			{
				continue;
			}
			for (int d = 0; d < nl; d++)
			{
				q[d] = 0;
				cc[d] = lo[d];
			}
			for (i64 j = 0; j < rows; j++)
			{
				i64 ra = -1, rb = -1, la = 0, lb = 0, pa = 0, pb = 0;
				if (na)
				{
					ra = fam_local(A, ia, cc);
				}
				if (nb)
				{
					rb = fam_local(B, ib, cc);
				}
				if (ra >= 0)
				{
					pa = A->rptr[A->roff[ia] + ra];
					la = A->rptr[A->roff[ia] + ra + 1] - pa;
				}
				if (rb >= 0)
				{
					pb = B->rptr[B->roff[ib] + rb];
					lb = B->rptr[B->roff[ib] + rb + 1] - pb;
				}
				if (!((op == OP_INTER && (la == 0 || lb == 0)) || (op == OP_DIFF && la == 0)
					|| (la == 0 && lb == 0)))
				{
					tmp.n = 0;
					merge_op(op, A->s + pa, A->e + pa, la, 0, B->s + pb, B->e + pb, lb, 0,
						&tmp);
					v3_reserve(vc, tmp.n);
					for (i64 k = 0; k < tmp.n; k++)
					{
						vc->s[vc->n] = tmp.s[k];
						vc->e[vc->n] = tmp.e[k];
						vc->r[vc->n] = j;
						vc->n++;
					}
					cnt[i] += tmp.n;
				}
				for (int d = nl - 1; d >= 0; d--)
				{
					if (++q[d] < sh[d])
					{
						cc[d]++;
						break;
					}
					q[d] = 0;
					cc[d] = lo[d];
				}
			}
		}
		v2_free(&tmp);
	}
	fam_from_chunks(out, m, nl, v, bnd, nch, cnt, olo, osh, nt);
	free(v);
	free(work);
	free(bnd);
	free(cnt);
	free(olo);
	free(osh);
	return 0;
}

/* Runs of a family that lie in the box (lo, shape) grouped by box row, in element order
 * within a row: *rp (rows + 1) row index into *idx (run positions). */
static void fam_by_row(const rr_fam_in_t *F, const i64 *lo, const i64 *shape, i64 **rp,
	i64 **idx, i64 *nsel)
{
	int nl = (int)F->nlead;
	i64 n = F->eptr[F->m] - F->eptr[0];
	i64 *key = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	grid_t bx;
	i64 *cnt, *pos;
	int nt = nthreads_for(n + F->m * 4);
	grid_init(&bx, nl, shape);
	i64 i;
#pragma omp parallel for schedule(dynamic, 256) num_threads(nt)
	for (i = 0; i < F->m; i++)
	{
		i64 nr = fam_rows(F, i), base = F->roff[i];
		i64 c[MAXLEAD];
		grid_t g;
		if (nr <= 0)
		{
			continue;
		}
		grid_init(&g, nl, F->bsh + i * nl);
		for (int d = 0; d < nl; d++)
		{
			c[d] = 0;
		}
		for (i64 j = 0; j < nr; j++)
		{
			i64 a = F->rptr[base + j], b = F->rptr[base + j + 1];
			if (a < b)
			{
				i64 k = 0;
				for (int d = 0; d < nl; d++)
				{
					i64 v = c[d] + F->blo[i * nl + d] - lo[d];
					if (v < 0 || v >= shape[d])
					{
						k = -1;
						break;
					}
					k += v * bx.stride[d];
				}
				for (i64 p = a; p < b; p++)
				{
					key[p] = k;
				}
			}
			grid_next(&g, c);
		}
	}
	cnt = (i64 *)xcalloc((size_t)(bx.nrows + 2), sizeof(i64));
	for (i64 p = 0; p < n; p++)
	{
		if (key[p] >= 0)
		{
			cnt[key[p] + 1]++;
		}
	}
	for (i64 r = 0; r < bx.nrows; r++)
	{
		cnt[r + 1] += cnt[r];
	}
	*nsel = cnt[bx.nrows];
	*idx = (i64 *)xmalloc(sz_arr(sizeof(i64), cnt[bx.nrows] + 1));
	pos = (i64 *)xmalloc(sz_arr(sizeof(i64), bx.nrows + 1));
	memcpy(pos, cnt, sizeof(i64) * (size_t)(bx.nrows + 1));
	for (i64 p = 0; p < n; p++)
	{
		if (key[p] >= 0)
		{
			(*idx)[pos[key[p]]++] = p;
		}
	}
	free(pos);
	free(key);
	*rp = cnt;
}

static int cmp_run(const void *x, const void *y)
{
	const i64 *a = (const i64 *)x, *b = (const i64 *)y;
	return (a[0] > b[0]) - (a[0] < b[0]);
}

/* Union of every element, indexed by the rows of the box (lo, shape) (the caller's key
 * space: it holds every run). */
static int rr_fam_union_all_body(const rr_fam_in_t *F, const i64 *lo, const i64 *shape, rr_out_t *out)
{
	int nl = (int)F->nlead;
	i64 *rp, *idx, nsel, nrows = 1, nch, *bnd, *cnt, *base, tot = 0;
	vec2_t *v;
	int nt;
	memset(out, 0, sizeof(*out));
	for (int d = 0; d < nl; d++)
	{
		nrows *= shape[d];
	}
	fam_by_row(F, lo, shape, &rp, &idx, &nsel);
	nt = nthreads_for(nsel * 2 + nrows / 4);
	nch = chunk_count(nrows, nt);
	bnd = balanced_bounds(rp, nrows, nch);
	cnt = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
	v = (vec2_t *)xcalloc((size_t)nch, sizeof(vec2_t));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 cap = 64;
		i64 *buf = (i64 *)xmalloc(sz_arr(sizeof(i64), 2 * cap));
		v2_init(&v[c], rp[bnd[c + 1]] - rp[bnd[c]] + 16);
		for (i64 r = bnd[c]; r < bnd[c + 1]; r++)
		{
			i64 a = rp[r], b = rp[r + 1], k = b - a, before = v[c].n, sorted = 1;
			i64 cs, ce;
			if (!k)
			{
				continue;
			}
			if (k > cap)
			{
				cap = 2 * k;
				buf = (i64 *)xrealloc(buf, sz_arr(sizeof(i64), 2 * cap));
			}
			for (i64 t = 0; t < k; t++)
			{
				buf[2 * t] = F->s[idx[a + t]];
				buf[2 * t + 1] = F->e[idx[a + t]];
				if (t && buf[2 * t] < buf[2 * t - 2])
				{
					sorted = 0;
				}
			}
			if (!sorted)
			{
				if (k <= 16)
				{
					for (i64 t = 1; t < k; t++)
					{
						i64 s0 = buf[2 * t], e0 = buf[2 * t + 1], u = t - 1;
						while (u >= 0 && buf[2 * u] > s0)
						{
							buf[2 * u + 2] = buf[2 * u];
							buf[2 * u + 3] = buf[2 * u + 1];
							u--;
						}
						buf[2 * u + 2] = s0;
						buf[2 * u + 3] = e0;
					}
				}
				else
				{
					qsort(buf, (size_t)k, 2 * sizeof(i64), cmp_run);
				}
			}
			cs = buf[0];
			ce = buf[1];
			for (i64 t = 1; t < k; t++)
			{
				if (buf[2 * t] <= ce)
				{
					ce = imax(ce, buf[2 * t + 1]);
				}
				else
				{
					v2_push(&v[c], cs, ce);
					cs = buf[2 * t];
					ce = buf[2 * t + 1];
				}
			}
			v2_push(&v[c], cs, ce);
			cnt[r] = v[c].n - before;
		}
		free(buf);
	}
	base = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	for (i64 c = 0; c < nch; c++)
	{
		base[c] = tot;
		tot += v[c].n;
	}
	out->n = tot;
	out->ptr = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 p = base[c];
		if (v[c].n)
		{
			memcpy(out->s + p, v[c].s, sizeof(i64) * (size_t)v[c].n);
			memcpy(out->e + p, v[c].e, sizeof(i64) * (size_t)v[c].n);
		}
		for (i64 r = bnd[c]; r < bnd[c + 1]; r++)
		{
			out->ptr[r] = p;
			p += cnt[r];
		}
		v2_free(&v[c]);
	}
	out->ptr[nrows] = tot;
	free(base);
	free(v);
	free(cnt);
	free(bnd);
	free(rp);
	free(idx);
	return 0;
}

/* Paint a family into a label image (element i -> i + 1) over the box (lo, shape) x
 * [x0px, x0px + W).  mode 0: error on overlap (returns 1, image partly painted), 1: the
 * lowest element wins, 2: the highest wins.  is64: int64 labels, else int32.  The image
 * must be zero on entry; endpoints must be pixel aligned. */
static int rr_fam_to_labels_body(const rr_fam_in_t *F, const i64 *lo, const i64 *shape, i64 x0px,
	i64 W, i64 upp, int mode, int is64, void *img)
{
	i64 *rp, *idx, nsel, nrows = 1;
	int nl = (int)F->nlead, bad = 0, nt;
	i64 *elem;
	int sh = rr_ctz64((u64)upp);
	for (int d = 0; d < nl; d++)
	{
		nrows *= shape[d];
	}
	fam_by_row(F, lo, shape, &rp, &idx, &nsel);
	/* element of every selected run (runs of a row come in element order) */
	elem = (i64 *)xmalloc(sz_arr(sizeof(i64), nsel + 1));
	nt = nthreads_for(nsel * 4 + F->m);
	i64 t;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (t = 0; t < nsel; t++)
	{
		i64 p = idx[t], a = 0, b = F->m;
		while (b - a > 1)
		{
			i64 mid = (a + b) / 2;
			if (F->eptr[mid] <= p)
			{
				a = mid;
			}
			else
			{
				b = mid;
			}
		}
		elem[t] = a + 1;
	}
	nt = nthreads_for(nsel * 4 + nrows);
	i64 r;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt) reduction(|:bad)
	for (r = 0; r < nrows; r++)
	{
		for (i64 t = rp[r]; t < rp[r + 1]; t++)
		{
			i64 p = idx[t], lab = elem[t];
			i64 a = (F->s[p] >> sh) - x0px, b = (F->e[p] >> sh) - x0px;
			if (a < 0)
			{
				a = 0;
			}
			if (b > W)
			{
				b = W;
			}
			if (is64)
			{
				i64 *row = (i64 *)img + r * W;
				for (i64 x = a; x < b; x++)
				{
					if (row[x] && mode != 2)
					{
						if (mode == 0)
						{
							bad = 1;
						}
						continue;
					}
					row[x] = lab;
				}
			}
			else
			{
				int32_t *row = (int32_t *)img + r * W;
				int32_t l32 = (int32_t)lab;
				if (mode == 2)
				{
					for (i64 x = a; x < b; x++)
					{
						row[x] = l32;
					}
					continue;
				}
				for (i64 x = a; x < b; x++)
				{
					if (row[x])
					{
						bad |= (mode == 0);
						continue;
					}
					row[x] = l32;
				}
			}
		}
	}
	free(rp);
	free(idx);
	free(elem);
	return bad;
}

/* Label image (rows x W, int32 or int64, 0 = background, labels 1..m) -> family:
 * element i = label i + 1.  lead: shape of the leading axes (rows = prod(lead)). */
static int rr_fam_from_labels_body(const void *img, int is64, i64 rows, i64 W, int nlead,
	const i64 *lead, i64 upp, i64 m, rr_fam_t *out)
{
	i64 *rc = (i64 *)xcalloc((size_t)(rows + 1), sizeof(i64));
	i64 *rs, *re, *rl, *rr_, n, *pos, *coords;
	int nt = nthreads_for(rows * W / 8);
	int bad = 0;
	grid_t g;
	fam_out_zero(out);
	if (nlead < 1 || nlead > MAXLEAD)
	{
		free(rc);
		return -1;
	}
	grid_init(&g, nlead, lead);
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt) reduction(|:bad)
	for (r = 0; r < rows; r++)
	{
		i64 k = 0, prev = 0;
		for (i64 x = 0; x < W; x++)
		{
			i64 v = is64 ? ((const i64 *)img)[r * W + x] : ((const int32_t *)img)[r * W + x];
			if (v != prev)
			{
				if (v)
				{
					k++;
					if (v < 0 || v > m)
					{
						bad = 1;
					}
				}
				prev = v;
			}
		}
		rc[r + 1] = k;
	}
	if (bad)
	{
		free(rc);
		return -3;
	}
	for (i64 r = 0; r < rows; r++)
	{
		rc[r + 1] += rc[r];
	}
	n = rc[rows];
	rs = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	re = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	rl = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	rr_ = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < rows; r++)
	{
		i64 k = rc[r], prev = 0;
		for (i64 x = 0; x < W; x++)
		{
			i64 v = is64 ? ((const i64 *)img)[r * W + x] : ((const int32_t *)img)[r * W + x];
			if (v != prev)
			{
				if (prev)
				{
					re[k - 1] = x * upp;
				}
				if (v)
				{
					rs[k] = x * upp;
					rl[k] = v;
					rr_[k] = r;
					k++;
				}
				prev = v;
			}
		}
		if (prev)
		{
			re[k - 1] = W * upp;
		}
	}
	free(rc);
	/* stable counting sort by label */
	out->m = m;
	out->n = n;
	out->eptr = (i64 *)xcalloc((size_t)(m + 2), sizeof(i64));
	for (i64 p = 0; p < n; p++)
	{
		out->eptr[rl[p]]++;
	}
	for (i64 i = 0; i < m; i++)
	{
		out->eptr[i + 1] += out->eptr[i];
	}
	pos = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	memcpy(pos, out->eptr, sizeof(i64) * (size_t)(m + 1));
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	coords = (i64 *)xmalloc(sz_arr(sizeof(i64), n * nlead + 1));
	for (i64 p = 0; p < n; p++)
	{
		i64 q = pos[rl[p] - 1]++, r = rr_[p];
		out->s[q] = rs[p];
		out->e[q] = re[p];
		for (int d = nlead - 1; d >= 0; d--)
		{
			coords[q * nlead + d] = r % g.shape[d];
			r /= g.shape[d];
		}
	}
	free(pos);
	free(rs);
	free(re);
	free(rl);
	free(rr_);
	fam_finish(out, nlead, coords);
	free(coords);
	return 0;
}

/* ------------------------------------------------------------ connected components --- */
static inline i64 uf_find(i64 *par, i64 x)
{
	while (par[x] != x)
	{
		par[x] = par[par[x]];
		x = par[x];
	}
	return x;
}

static inline void uf_union(i64 *par, i64 a, i64 b)
{
	a = uf_find(par, a);
	b = uf_find(par, b);
	if (a == b)
	{
		return;
	}
	if (a < b)
	{
		par[b] = a;      /* the root is always the smallest run index of its component */
	}
	else
	{
		par[a] = b;
	}
}

/* adjacent runs of two rows: touch (closed intervals meet) or overlap (positive length) */
static void uf_scan(i64 *par, const i64 *s, const i64 *e, i64 a0, i64 a1, i64 b0, i64 b1,
	int touch)
{
	i64 i = a0, j = b0;
	while (i < a1 && j < b1)
	{
		i64 lo = imax(s[i], s[j]), hi = imin(e[i], e[j]);
		if (hi > lo || (touch && hi == lo))
		{
			uf_union(par, i, j);
		}
		if (e[i] < e[j])
		{
			i++;
		}
		else if (e[j] < e[i])
		{
			j++;
		}
		else
		{
			i++;
			j++;
		}
	}
}

/* Connected components of a run set (CSR over the grid `shape` at `origin`, ptr[0] == 0),
 * in the order of each component's first run.  k: the largest number of axes that may
 * differ between adjacent pixels (2-D 4 -> 1, 8 -> 2; 3-D 6 -> 1, 18 -> 2, 26 -> 3). */
static int rr_connection_body(const i64 *ptr, const i64 *s, const i64 *e, int nlead, const i64 *origin,
	const i64 *shape, int k, rr_fam_t *out)
{
	grid_t g;
	i64 n, nslab, slab, nch, *zb, *par, *cid, ncomp = 0, *pos, *coords, *rowof;
	i64 offs[81 * MAXLEAD];
	int touch[81], nofs = 0, nt;
	fam_out_zero(out);
	if (nlead < 1 || nlead > 4)
	{
		return -1;
	}
	grid_init(&g, nlead, shape);
	n = ptr[g.nrows] - ptr[0];
	if (ptr[0] != 0)
	{
		return -2;
	}
	/* lexicographically positive offsets in {-1, 0, 1}^nlead with at most k non-zero */
	{
		i64 tot = 1, d[MAXLEAD];
		for (int a = 0; a < nlead; a++)
		{
			tot *= 3;
		}
		for (i64 t = 0; t < tot && nofs < 81; t++)
		{
			i64 x = t;
			int nz = 0, first = 0;
			for (int a = nlead - 1; a >= 0; a--)
			{
				d[a] = x % 3 - 1;
				x /= 3;
			}
			for (int a = 0; a < nlead; a++)
			{
				if (d[a])
				{
					if (!nz)
					{
						first = (int)d[a];
					}
					nz++;
				}
			}
			if (!nz || first < 0 || nz > k)
			{
				continue;
			}
			for (int a = 0; a < nlead; a++)
			{
				offs[nofs * MAXLEAD + a] = d[a];
			}
			touch[nofs] = nz < k;
			nofs++;
		}
	}
	par = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	rowof = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	nslab = g.shape[0];
	slab = g.stride[0];
	nt = nthreads_for(n * 2 + g.nrows / 4);
	nch = chunk_count(nslab, nt);
	zb = (i64 *)xmalloc(sz_arr(sizeof(i64), nch + 1));
	{
		/* chunks of whole first-axis slabs, balanced on runs */
		i64 *wk = (i64 *)xmalloc(sz_arr(sizeof(i64), nslab + 1));
		i64 *b2;
		for (i64 z = 0; z <= nslab; z++)
		{
			wk[z] = ptr[z * slab] + z;
		}
		b2 = balanced_bounds(wk, nslab, nch);
		memcpy(zb, b2, sizeof(i64) * (size_t)(nch + 1));
		free(b2);
		free(wk);
	}
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 r0 = zb[c] * slab, r1 = zb[c + 1] * slab, cc[MAXLEAD], t[MAXLEAD];
		for (i64 p = ptr[r0]; p < ptr[r1]; p++)
		{
			par[p] = p;
		}
		if (r0 < r1)
		{
			grid_coords(&g, r0, cc);
		}
		for (i64 r = r0; r < r1; r++)
		{
			i64 a0 = ptr[r], a1 = ptr[r + 1];
			for (i64 p = a0; p < a1; p++)
			{
				rowof[p] = r;
			}
			if (a0 < a1)
			{
				for (int o = 0; o < nofs; o++)
				{
					const i64 *dd = offs + o * MAXLEAD;
					i64 tr = 0;
					int in = 1;
					for (int a = 0; a < nlead; a++)
					{
						t[a] = cc[a] - dd[a];
						if (t[a] < 0 || t[a] >= g.shape[a])
						{
							in = 0;
							break;
						}
						tr += t[a] * g.stride[a];
					}
					if (!in || tr < r0)
					{
						continue;        /* outside, or in an earlier chunk: second pass */
					}
					uf_scan(par, s, e, a0, a1, ptr[tr], ptr[tr + 1], touch[o]);
				}
			}
			grid_next(&g, cc);
		}
	}
	/* pairs across chunk borders: the first slab of a chunk against the slab before */
	for (i64 c = 1; c < nch; c++)
	{
		i64 r0 = zb[c] * slab, r1 = r0 + slab, cc[MAXLEAD], t[MAXLEAD];
		if (zb[c] >= zb[c + 1])
		{
			continue;
		}
		grid_coords(&g, r0, cc);
		for (i64 r = r0; r < r1; r++)
		{
			i64 a0 = ptr[r], a1 = ptr[r + 1];
			if (a0 < a1)
			{
				for (int o = 0; o < nofs; o++)
				{
					const i64 *dd = offs + o * MAXLEAD;
					i64 tr = 0;
					int in = 1;
					if (dd[0] != 1)
					{
						continue;
					}
					for (int a = 0; a < nlead; a++)
					{
						t[a] = cc[a] - dd[a];
						if (t[a] < 0 || t[a] >= g.shape[a])
						{
							in = 0;
							break;
						}
						tr += t[a] * g.stride[a];
					}
					if (in)
					{
						uf_scan(par, s, e, a0, a1, ptr[tr], ptr[tr + 1], touch[o]);
					}
				}
			}
			grid_next(&g, cc);
		}
	}
	/* roots are the smallest index of their component: number them in run order */
	cid = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	for (i64 p = 0; p < n; p++)
	{
		i64 q = par[p];
		if (q == p)
		{
			cid[p] = ncomp++;
		}
		else
		{
			while (par[q] != q)
			{
				q = par[q];
			}
			par[p] = q;
			cid[p] = cid[q];
		}
	}
	out->m = ncomp;
	out->n = n;
	out->eptr = (i64 *)xcalloc((size_t)(ncomp + 2), sizeof(i64));
	for (i64 p = 0; p < n; p++)
	{
		out->eptr[cid[p] + 1]++;
	}
	for (i64 i = 0; i < ncomp; i++)
	{
		out->eptr[i + 1] += out->eptr[i];
	}
	pos = (i64 *)xmalloc(sz_arr(sizeof(i64), ncomp + 1));
	memcpy(pos, out->eptr, sizeof(i64) * (size_t)(ncomp + 1));
	out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), n + 1));
	coords = (i64 *)xmalloc(sz_arr(sizeof(i64), n * nlead + 1));
	for (i64 p = 0; p < n; p++)
	{
		i64 q = pos[cid[p]]++, r = rowof[p];
		out->s[q] = s[p];
		out->e[q] = e[p];
		for (int d = nlead - 1; d >= 0; d--)
		{
			coords[q * nlead + d] = origin[d] + r % g.shape[d];
			r /= g.shape[d];
		}
	}
	free(pos);
	free(cid);
	free(par);
	free(rowof);
	free(zb);
	fam_finish(out, nlead, coords);
	free(coords);
	return 0;
}

/* ------------------------------------------------------------ per-element atlases --- */
/* An atlas holds several elements side by side for one single-region engine call: the
 * element at atlas position j occupies the band of first-axis rows [b0[j], b1[j]); its box
 * row c (local, per leading axis) sits at atlas row (b0[j] + ml[0] + c[0], ml[a] + c[a]),
 * and its last-axis values are shifted by -xs[j] (units). */

/* atlas grid row of a family box row (local coordinates c of element i at position j) */
static inline i64 atlas_row(const grid_t *ga, const i64 *ml, i64 b0, const i64 *c)
{
	i64 r = (b0 + ml[0] + c[0]) * ga->stride[0];
	for (int a = 1; a < ga->nlead; a++)
	{
		r += (ml[a] + c[a]) * ga->stride[a];
	}
	return r;
}

/* Border rule "ignore" in an atlas (erosion of every element in the family extent): the
 * part of every slot outside the family extent ([elo, ehi) per leading axis, [x0, x1) on
 * the last axis, global units) is foreground.  Position j: need[j] when its slot box
 * reaches outside the extent; slot x range [xa[j], xe[j]) in atlas units (without the gap
 * to the next slot); the slot box is the element's box (bsh, element-major) grown by ml. */
typedef struct
{
	const i64 *need, *xa, *xe, *bsh, *elo, *ehi;
	i64 x0, x1;
} rr_atlas_fill_t;

/* runs written (or only counted, s == NULL) with touching runs joined; pushes come in
 * increasing start order */
typedef struct
{
	i64 *s, *e;
	i64 k, le;
} emit_t;

static inline void em_push(emit_t *o, i64 a, i64 b)
{
	if (b <= a)
	{
		return;
	}
	if (o->k && o->le >= a)
	{
		if (b > o->le)
		{
			o->le = b;
			if (o->s)
			{
				o->e[o->k - 1] = b;
			}
		}
		return;
	}
	if (o->s)
	{
		o->s[o->k] = a;
		o->e[o->k] = b;
	}
	o->k++;
	o->le = b;
}

/* whether the slot box of position j (element i) covers atlas row coordinates c, and then
 * (*inside) whether that row's global leading coordinates lie in the extent */
static inline int slot_covers(const rr_atlas_fill_t *fl, int nl, i64 j, i64 i, const i64 *c,
	const i64 *ml, i64 b0, const i64 *blo, int *inside)
{
	const i64 *bs = fl->bsh + i * nl, *lo = blo + i * nl;
	*inside = 1;
	for (int a = 0; a < nl; a++)
	{
		i64 v = c[a] - (a ? 0 : b0), g;
		if (v < 0 || v >= bs[a] + 2 * ml[a])
		{
			return 0;
		}
		g = v - ml[a] + lo[a];
		if (g < fl->elo[a] || g >= fl->ehi[a])
		{
			*inside = 0;
		}
	}
	(void)j;
	return 1;
}

/* Runs of the elements ids (na of them) placed in one atlas of leading shape ashape.  The
 * elements come shelf by shelf (shelf s holds positions [sp[s], sp[s + 1])), in slot order
 * along the last axis, so the runs of one atlas row are already sorted.  With fill (not
 * NULL) the outside of the extent in the slots that reach it is added as foreground. */
static int rr_atlas_build_body(const rr_fam_in_t *F, i64 na, const i64 *ids, const i64 *b0,
	const i64 *xs, const i64 *ml, const i64 *ashape, i64 nsh, const i64 *sp,
	const rr_atlas_fill_t *fill, rr_out_t *out)
{
	int nl = (int)F->nlead;
	grid_t ga;
	i64 *cnt, *cur = NULL, tot = 0, nrows;
	int nt;
	memset(out, 0, sizeof(*out));
	grid_init(&ga, nl, ashape);
	nrows = ga.nrows;
	cnt = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
	for (i64 j = 0; j < na; j++)
	{
		tot += F->eptr[ids[j] + 1] - F->eptr[ids[j]];
	}
	nt = nthreads_for(tot + na * 4);
	/* rows belong to one shelf: count per shelf, then offsets, then copies */
	for (int pass = 0; pass < 2; pass++)
	{
		if (pass)
		{
			for (i64 r = 0; r < nrows; r++)
			{
				cnt[r + 1] += cnt[r];
			}
			out->n = cnt[nrows];
			out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
			out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
			cur = (i64 *)xmalloc(sz_arr(sizeof(i64), nrows + 1));
			memcpy(cur, cnt, sizeof(i64) * (size_t)(nrows + 1));
		}
		i64 sh;
#pragma omp parallel for schedule(dynamic, 4) num_threads(nt)
		for (sh = 0; sh < nsh; sh++)
		{
			for (i64 j = sp[sh]; j < sp[sh + 1]; j++)
			{
				i64 i = ids[j], nr = fam_rows(F, i), base = F->roff[i], c[MAXLEAD];
				i64 shx = xs[j];
				grid_t g;
				if (nr <= 0)
				{
					continue;
				}
				if (fill && fill->need[j])
				{
					/* every row of the slot box: bands / whole rows outside the extent */
					i64 cs[MAXLEAD], lc[MAXLEAD], X0 = fill->x0 - shx, X1 = fill->x1 - shx;
					const i64 *bs = F->bsh + i * nl;
					grid_t gs;
					for (int d = 0; d < nl; d++)
					{
						cs[d] = bs[d] + 2 * ml[d];
						lc[d] = 0;
					}
					grid_init(&gs, nl, cs);
					for (i64 r = 0; r < gs.nrows; r++)
					{
						i64 ar = (b0[j] + lc[0]) * ga.stride[0], er = 0;
						int inside = 1, inbox = 1;
						emit_t o;
						for (int d = 0; d < nl; d++)
						{
							i64 v = lc[d] - ml[d], gl = v + F->blo[i * nl + d];
							if (d)
							{
								ar += lc[d] * ga.stride[d];
							}
							if (gl < fill->elo[d] || gl >= fill->ehi[d])
							{
								inside = 0;
							}
							if (v < 0 || v >= bs[d])
							{
								inbox = 0;
							}
							er = er * bs[d] + v;
						}
						o.s = o.e = NULL;
						o.k = 0;
						o.le = 0;
						if (pass)
						{
							o.s = out->s + cur[ar];
							o.e = out->e + cur[ar];
						}
						if (!inside)
						{
							em_push(&o, fill->xa[j], fill->xe[j]);
						}
						else
						{
							if (fill->xa[j] < X0)
							{
								em_push(&o, fill->xa[j], imin(X0, fill->xe[j]));
							}
							if (inbox)
							{
								for (i64 q = F->rptr[base + er]; q < F->rptr[base + er + 1]; q++)
								{
									em_push(&o, F->s[q] - shx, F->e[q] - shx);
								}
							}
							if (fill->xe[j] > X1)
							{
								em_push(&o, imax(X1, fill->xa[j]), fill->xe[j]);
							}
						}
						if (pass)
						{
							cur[ar] += o.k;
						}
						else
						{
							cnt[ar + 1] += o.k;
						}
						grid_next(&gs, lc);
					}
					continue;
				}
				grid_init(&g, nl, F->bsh + i * nl);
				for (int d = 0; d < nl; d++)
				{
					c[d] = 0;
				}
				for (i64 r = 0; r < nr; r++)
				{
					i64 a = F->rptr[base + r], b = F->rptr[base + r + 1];
					if (a < b)
					{
						i64 ar = atlas_row(&ga, ml, b0[j], c);
						if (!pass)
						{
							cnt[ar + 1] += b - a;
						}
						else
						{
							i64 q = cur[ar];
							for (i64 p = a; p < b; p++, q++)
							{
								out->s[q] = F->s[p] - shx;
								out->e[q] = F->e[p] - shx;
							}
							cur[ar] = q;
						}
					}
					grid_next(&g, c);
				}
			}
		}
	}
	free(cur);
	out->ptr = cnt;
	return 0;
}

/* Global leading coordinates g of atlas row coordinates c for the element with box origin
 * lo at band start b0; returns 0 when g falls outside [elo, ehi) (when elo is given). */
static inline int atlas_global(int nl, const i64 *c, const i64 *ml, i64 b0, const i64 *lo,
	const i64 *elo, const i64 *ehi, i64 *g)
{
	for (int a = 0; a < nl; a++)
	{
		g[a] = c[a] - ml[a] + lo[a] - (a ? 0 : b0);
		if (elo && (g[a] < elo[a] || g[a] >= ehi[a]))
		{
			return 0;
		}
	}
	return 1;
}

/* position in [lo, hi) of the last slot whose start xa[] is <= x */
static inline i64 slot_of(const i64 *xa, i64 lo, i64 hi, i64 x)
{
	while (hi - lo > 1)
	{
		i64 mid = (lo + hi) / 2;
		if (xa[mid] <= x)
		{
			lo = mid;
		}
		else
		{
			hi = mid;
		}
	}
	return lo;
}

/* One atlas row of rr_atlas_clip with the outside of the extent added as foreground in the
 * slots that reach it (positions [j0, j1) of the row's shelf).  Writes to (os, oe), or
 * stores the count in *cntp. */
static void clip_fill_row(const grid_t *ga, i64 r, const i64 *c, const i64 *ptr,
	const i64 *s, const i64 *e, const i64 *ids, const i64 *b0, const i64 *xs, const i64 *ml,
	const i64 *blo, const i64 *elo, const i64 *ehi, i64 x0, i64 x1, i64 j0, i64 j1,
	const i64 *xa, const rr_atlas_fill_t *fill, i64 *os, i64 *oe, i64 *cntp)
{
	int nl = ga->nlead;
	i64 p = ptr[r], pe = ptr[r + 1], g[MAXLEAD];
	emit_t o;
	o.s = os;
	o.e = oe;
	o.k = 0;
	o.le = 0;
	for (i64 j = j0; j <= j1; j++)
	{
		i64 lim = (j < j1) ? xa[j] : INT64_MAX;
		int inside = 1;
		if (j < j1 && !fill->need[j])
		{
			continue;
		}
		/* clipped runs of the slots before */
		for (; p < pe && s[p] < lim; p++)
		{
			i64 jj = slot_of(xa, j0, j1, s[p]);
			if (atlas_global(nl, c, ml, b0[jj], blo + ids[jj] * nl, elo, ehi, g))
			{
				em_push(&o, imax(s[p], x0 - xs[jj]), imin(e[p], x1 - xs[jj]));
			}
		}
		if (j == j1 || !slot_covers(fill, nl, j, ids[j], c, ml, b0[j], blo, &inside))
		{
			continue;
		}
		if (!inside)
		{
			em_push(&o, fill->xa[j], fill->xe[j]);    /* its runs are all clipped away */
			continue;
		}
		{
			i64 X0 = x0 - xs[j], X1 = x1 - xs[j];
			i64 nxt = (j + 1 < j1) ? xa[j + 1] : INT64_MAX;
			if (fill->xa[j] < X0)
			{
				em_push(&o, fill->xa[j], imin(X0, fill->xe[j]));
			}
			for (; p < pe && s[p] < nxt; p++)
			{
				em_push(&o, imax(s[p], X0), imin(e[p], X1));
			}
			if (fill->xe[j] > X1)
			{
				em_push(&o, imax(X1, fill->xa[j]), fill->xe[j]);
			}
		}
	}
	(void)r;
	if (cntp)
	{
		*cntp = o.k;
	}
}

/* Clip an atlas (ptr over its rows) to the family extent ([elo, ehi) per leading axis,
 * [x0, x1) on the last axis), element by element (between the halves of an opening).
 * Shelf s covers first-axis rows [ss[s], ss[s + 1]) and positions [sp[s], sp[s + 1]),
 * whose slots start at xa[] (atlas units, increasing). */
static int rr_atlas_clip_body(const i64 *ptr, const i64 *s, const i64 *e, int nl, const i64 *ashape,
	const i64 *ids, const i64 *b0, const i64 *xs, const i64 *ml, const i64 *blo,
	const i64 *elo, const i64 *ehi, i64 x0, i64 x1, i64 nsh, const i64 *sp, const i64 *ss,
	const i64 *xa, const rr_atlas_fill_t *fill, rr_out_t *out)
{
	grid_t ga;
	i64 *cnt, nrows, tot = 0;
	int nt;
	memset(out, 0, sizeof(*out));
	grid_init(&ga, nl, ashape);
	nrows = ga.nrows;
	cnt = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
	nt = nthreads_for(ptr[nrows] - ptr[0] + nrows / 4);
	for (int pass = 0; pass < 2; pass++)
	{
		if (pass)
		{
			for (i64 r = 0; r < nrows; r++)
			{
				cnt[r + 1] += cnt[r];
			}
			tot = cnt[nrows];
			out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
			out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), tot + 1));
		}
		i64 sh;
#pragma omp parallel for schedule(dynamic, 4) num_threads(nt)
		for (sh = 0; sh < nsh; sh++)
		{
			i64 r0 = ss[sh] * ga.stride[0], r1 = ss[sh + 1] * ga.stride[0], c[MAXLEAD];
			i64 g[MAXLEAD];
			if (r0 >= r1 || sp[sh] >= sp[sh + 1])
			{
				continue;
			}
			grid_coords(&ga, r0, c);
			if (fill)
			{
				int any = 0;
				for (i64 j = sp[sh]; j < sp[sh + 1] && !any; j++)
				{
					any = fill->need[j] != 0;
				}
				if (any)
				{
					for (i64 r = r0; r < r1; r++)
					{
						clip_fill_row(&ga, r, c, ptr, s, e, ids, b0, xs, ml, blo, elo, ehi, x0,
							x1, sp[sh], sp[sh + 1], xa, fill, pass ? out->s + cnt[r] : NULL,
							pass ? out->e + cnt[r] : NULL, pass ? NULL : cnt + r + 1);
						grid_next(&ga, c);
					}
					continue;
				}
			}
			for (i64 r = r0; r < r1; r++)
			{
				i64 k = 0, q = pass ? cnt[r] : 0;
				for (i64 p = ptr[r]; p < ptr[r + 1]; p++)
				{
					i64 j = slot_of(xa, sp[sh], sp[sh + 1], s[p]);
					i64 ss_, ee;
					if (!atlas_global(nl, c, ml, b0[j], blo + ids[j] * nl, elo, ehi, g))
					{
						continue;
					}
					ss_ = imax(s[p], x0 - xs[j]);
					ee = imin(e[p], x1 - xs[j]);
					if (ee > ss_)
					{
						if (pass)
						{
							out->s[q] = ss_;
							out->e[q] = ee;
							q++;
						}
						k++;
					}
				}
				if (!pass)
				{
					cnt[r + 1] = k;
				}
				grid_next(&ga, c);
			}
		}
	}
	out->n = tot;
	out->ptr = cnt;
	return 0;
}

typedef struct
{
	const i64 *ptr, *s, *e;
	i64 shape[MAXLEAD];
} rr_atlas_t;

/* first run of [a, b) whose start is >= x */
static inline i64 lower_start(const i64 *s, i64 a, i64 b, i64 x)
{
	while (a < b)
	{
		i64 mid = (a + b) / 2;
		if (s[mid] < x)
		{
			a = mid + 1;
		}
		else
		{
			b = mid;
		}
	}
	return a;
}

/* Family of m elements from atlases: element i sits in atlas atl[i] (-1: empty) at band
 * [b0[i], b1[i]) and slot [xa[i], xb[i]) (atlas units) with last-axis shift xs[i]; blo
 * is the source family's box origin.  With has_ext the runs are clipped to
 * [elo, ehi) x [x0, x1). */
static int rr_atlas_extract_body(const rr_atlas_t *atl_list, int nl, i64 m, const i64 *atl,
	const i64 *b0, const i64 *b1, const i64 *xs, const i64 *xa, const i64 *xb, const i64 *ml,
	const i64 *blo, int has_ext, const i64 *elo, const i64 *ehi, i64 x0, i64 x1, rr_fam_t *out)
{
	i64 *cnt = (i64 *)xcalloc((size_t)(m + 1), sizeof(i64));
	i64 *coords = NULL, tot = 0;
	int nt;
	fam_out_zero(out);
	for (i64 i = 0; i < m; i++)
	{
		if (atl[i] >= 0)
		{
			tot += 8 * (b1[i] - b0[i]);
		}
	}
	nt = nthreads_for(tot + m * 4);
	out->m = m;
	out->eptr = (i64 *)xmalloc(sz_arr(sizeof(i64), m + 1));
	for (int pass = 0; pass < 2; pass++)
	{
		if (pass)
		{
			out->eptr[0] = 0;
			for (i64 i = 0; i < m; i++)
			{
				out->eptr[i + 1] = out->eptr[i] + cnt[i];
			}
			out->n = out->eptr[m];
			out->s = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
			out->e = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n + 1));
			coords = (i64 *)xmalloc(sz_arr(sizeof(i64), out->n * nl + 1));
		}
		i64 i;
#pragma omp parallel for schedule(dynamic, 64) num_threads(nt)
		for (i = 0; i < m; i++)
		{
			const rr_atlas_t *A;
			grid_t ga;
			i64 r0, r1, c[MAXLEAD], g[MAXLEAD], k = 0, q, sh = xs[i];
			if (atl[i] < 0)
			{
				continue;
			}
			A = atl_list + atl[i];
			grid_init(&ga, nl, A->shape);
			r0 = b0[i] * ga.stride[0];
			r1 = b1[i] * ga.stride[0];
			q = pass ? out->eptr[i] : 0;
			if (r0 >= r1)
			{
				continue;
			}
			grid_coords(&ga, r0, c);
			for (i64 r = r0; r < r1; r++)
			{
				i64 a = A->ptr[r], b = A->ptr[r + 1];
				if (a < b && atlas_global(nl, c, ml, b0[i], blo + i * nl,
					has_ext ? elo : NULL, ehi, g))
				{
					for (i64 p = lower_start(A->s, a, b, xa[i]); p < b && A->s[p] < xb[i]; p++)
					{
						i64 ss = A->s[p] + sh, ee = A->e[p] + sh;
						if (has_ext)
						{
							ss = imax(ss, x0);
							ee = imin(ee, x1);
						}
						if (ee > ss)
						{
							if (pass)
							{
								out->s[q] = ss;
								out->e[q] = ee;
								for (int d = 0; d < nl; d++)
								{
									coords[q * nl + d] = g[d];
								}
								q++;
							}
							k++;
						}
					}
				}
				grid_next(&ga, c);
			}
			if (!pass)
			{
				cnt[i] = k;
			}
		}
	}
	free(cnt);
	fam_finish(out, nl, coords);
	free(coords);
	return 0;
}

/* -------------------------------------------------- guarded entry points --- */
/* Each runs its body with the out-of-memory jump armed (see rr_oom). */

RR_API int rr_morph(const i64 *ptr, const i64 *s, const i64 *e, int nlead,
	const i64 *ishape, const i64 *pad, int clip, i64 x0, i64 x1, const i64 *prog, i64 nprog,
	int erode, int engine, i64 upp, i64 r2, int flags, const i64 *own, rr_out_t *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_morph_body(ptr, s, e, nlead, ishape, pad, clip, x0, x1, prog, nprog, erode, engine, upp, r2, flags, own, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_morph_chain(const i64 *ptr, const i64 *s, const i64 *e, int nlead,
	const i64 *ishape, const i64 *pad, i64 x0, i64 x1, const i64 *prog, i64 nprog,
	i64 nsteps, const i64 *steps, i64 upp, int flags, const i64 *own, rr_out_t *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_morph_chain_body(ptr, s, e, nlead, ishape, pad, x0, x1, prog, nprog, nsteps, steps,
		upp, flags, own, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_scan_fill(i64 ne, const double *ylo, const double *xlo, const double *yhi,
	const double *xhi, const i64 *dir, double inv_q, int rule, int rounding, i64 *ncross,
	rr_out_t *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_scan_fill_body(ne, ylo, xlo, yhi, xhi, dir, inv_q, rule, rounding, ncross, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_setop(i64 nrows, const i64 *ap, const i64 *as, const i64 *ae, const i64 *bp,
	const i64 *bs, const i64 *be, int op, rr_out_t *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_setop_body(nrows, ap, as, ae, bp, bs, be, op, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_from_dense(const uint8_t *m, i64 rows, i64 W, i64 upp, rr_out_t *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_from_dense_body(m, rows, W, upp, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_to_dense(const i64 *rp, const i64 *s, const i64 *e, i64 rows, i64 W, i64 upp,
	i64 x0px, int checked, uint8_t *m)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_to_dense_body(rp, s, e, rows, W, upp, x0px, checked, m);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_grey(const double *vals, int nlead, const i64 *lead, i64 W, i64 upp,
	const i64 *dk, const i64 *ds, const i64 *de,
	const i64 *const *supk, const i64 *const *sups, const i64 *const *supe,
	const i64 *ok_, const i64 *os, const i64 *oe,
	const i64 *radii, int erode, double *out)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_grey_body(vals, nlead, lead, W, upp, dk, ds, de, supk, sups, supe, ok_, os, oe, radii, erode, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_build(i64 m, int nlead, i64 n, const i64 *elem, const i64 *coords, rr_fam_t *out)
{
	if (nlead < 1 || nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_build_body(m, nlead, n, elem, coords, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_moments(const rr_fam_in_t *F, i64 *area, i64 *sx, i64 *sc)
{
	if (F->nlead < 1 || F->nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_moments_body(F, area, sx, sc);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_setop(const rr_fam_in_t *A, int a_single, const rr_fam_in_t *B, int b_single,
	i64 m, int op, rr_fam_t *out)
{
	if (A->nlead < 1 || A->nlead > MAXLEAD || B->nlead != A->nlead)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_setop_body(A, a_single, B, b_single, m, op, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_union_all(const rr_fam_in_t *F, const i64 *lo, const i64 *shape, rr_out_t *out)
{
	if (F->nlead < 1 || F->nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_union_all_body(F, lo, shape, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_to_labels(const rr_fam_in_t *F, const i64 *lo, const i64 *shape, i64 x0px,
	i64 W, i64 upp, int mode, int is64, void *img)
{
	if (F->nlead < 1 || F->nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_to_labels_body(F, lo, shape, x0px, W, upp, mode, is64, img);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_fam_from_labels(const void *img, int is64, i64 rows, i64 W, int nlead,
	const i64 *lead, i64 upp, i64 m, rr_fam_t *out)
{
	if (nlead < 1 || nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_fam_from_labels_body(img, is64, rows, W, nlead, lead, upp, m, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_connection(const i64 *ptr, const i64 *s, const i64 *e, int nlead, const i64 *origin,
	const i64 *shape, int k, rr_fam_t *out)
{
	if (nlead < 1 || nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_connection_body(ptr, s, e, nlead, origin, shape, k, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_atlas_build(const rr_fam_in_t *F, i64 na, const i64 *ids, const i64 *b0,
	const i64 *xs, const i64 *ml, const i64 *ashape, i64 nsh, const i64 *sp,
	const rr_atlas_fill_t *fill, rr_out_t *out)
{
	if (F->nlead < 1 || F->nlead > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_atlas_build_body(F, na, ids, b0, xs, ml, ashape, nsh, sp, fill, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_atlas_clip(const i64 *ptr, const i64 *s, const i64 *e, int nl, const i64 *ashape,
	const i64 *ids, const i64 *b0, const i64 *xs, const i64 *ml, const i64 *blo,
	const i64 *elo, const i64 *ehi, i64 x0, i64 x1, i64 nsh, const i64 *sp, const i64 *ss,
	const i64 *xa, const rr_atlas_fill_t *fill, rr_out_t *out)
{
	if (nl < 1 || nl > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_atlas_clip_body(ptr, s, e, nl, ashape, ids, b0, xs, ml, blo, elo, ehi, x0, x1, nsh, sp, ss, xa, fill, out);
	g_oom_jmp = prev;
	return rc;
}

RR_API int rr_atlas_extract(const rr_atlas_t *atl_list, int nl, i64 m, const i64 *atl,
	const i64 *b0, const i64 *b1, const i64 *xs, const i64 *xa, const i64 *xb, const i64 *ml,
	const i64 *blo, int has_ext, const i64 *elo, const i64 *ehi, i64 x0, i64 x1, rr_fam_t *out)
{
	if (nl < 1 || nl > MAXLEAD)
		return -1;   /* refused before any work: MAXLEAD leading axes at most */
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	int rc;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return RR_ENOMEM;
	}
	g_oom_jmp = &jb;
	rc = rr_atlas_extract_body(atl_list, nl, m, atl, b0, b1, xs, xa, xb, ml, blo, has_ext, elo, ehi, x0, x1, out);
	g_oom_jmp = prev;
	return rc;
}

/* NULL when out of memory */
RR_API double *rr_alloc_f64(i64 n)
{
	jmp_buf jb;
	jmp_buf *prev = g_oom_jmp;
	double *p;
	if (setjmp(jb))
	{
		g_oom_jmp = prev;
		return NULL;
	}
	g_oom_jmp = &jb;
	p = rr_alloc_f64_body(n);
	g_oom_jmp = prev;
	return p;
}
