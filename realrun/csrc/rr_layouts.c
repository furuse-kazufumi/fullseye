/* Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
 *
 * rr_layouts -- layout comparison of the run kernels (experimental, measurement only).
 *
 * One algorithm (the row-parallel run engine: x widening, segment doubling, row-set
 * unions, final crop; row merges for the set operations; byte scan / memset for the dense
 * conversions), instantiated for several storage layouts of a run set, so that the
 * layouts can be timed against each other on identical work.  The allocator, thread
 * settings and chunking come from realrun_fast.c (included below), so the costs match
 * the production library.  Pixel-aligned or lattice-unit integer endpoints.
 */
#include "realrun_fast.c"

#define LAB_MAXL 4

/* A run set in any of the layouts; unused fields are NULL / 0. */
typedef struct
{
	i64 nrows;     /* rows of the grid */
	i64 n;         /* runs */
	i64 *ptr;      /* CSR row index (nrows + 1) */
	int32_t *cnt;  /* run image: runs per row */
	i64 cap;       /* run image: capacity per row */
	void *s;       /* starts, or the packed records */
	void *e;       /* ends (separate arrays only) */
	void *key;     /* COO layouts: key / row per run */
} lstore_t;

/* a row grid in common coordinates: row coords c with org <= c < org + shape */
typedef struct
{
	int nl;
	i64 shape[LAB_MAXL];
	i64 org[LAB_MAXL];
	i64 stride[LAB_MAXL];
	i64 nrows;
} geom_t;

static void geom_init(geom_t *g, int nl, const i64 *shape, const i64 *org)
{
	i64 st = 1;
	g->nl = nl;
	for (int a = nl - 1; a >= 0; a--)
	{
		g->shape[a] = shape[a];
		g->org[a] = org[a];
		g->stride[a] = st;
		st *= shape[a];
	}
	g->nrows = st;
}

static inline void geom_coords(const geom_t *g, i64 r, i64 *c)
{
	for (int a = 0; a < g->nl; a++)
	{
		c[a] = (r / g->stride[a]) % g->shape[a] + g->org[a];
	}
}

static inline void geom_next(const geom_t *g, i64 *c)
{
	for (int a = g->nl - 1; a >= 0; a--)
	{
		c[a]++;
		if (c[a] < g->org[a] + g->shape[a])
		{
			return;
		}
		c[a] = g->org[a];
	}
}

/* row index of c + d in g, or -1 */
static inline i64 geom_row(const geom_t *g, const i64 *c, const i64 *d)
{
	i64 r = 0;
	for (int a = 0; a < g->nl; a++)
	{
		i64 v = c[a] + d[a] - g->org[a];
		if (v < 0 || v >= g->shape[a])
		{
			return -1;
		}
		r += v * g->stride[a];
	}
	return r;
}

/* element program (realrun._native.program format), one term */
typedef struct
{
	int type;            /* 0 x, 1 line, 2 rows */
	i64 lo, hi;          /* x */
	i64 vl[LAB_MAXL];    /* line */
	i64 dx, nlo, nhi;
	i64 m;               /* rows */
	const i64 *rows;
} lab_fac_t;

static int lab_parse(const i64 *a, i64 na, int nl, lab_fac_t *f, int maxf)
{
	i64 p = 0, nf;
	if (na < 2 || a[0] != 1)
	{
		return -1;
	}
	nf = a[1];
	p = 2;
	if (nf > maxf)
	{
		return -1;
	}
	for (i64 k = 0; k < nf; k++)
	{
		lab_fac_t *x = &f[k];
		memset(x, 0, sizeof(*x));
		x->type = (int)a[p++];
		if (x->type == 0)
		{
			x->lo = a[p++];
			x->hi = a[p++];
		}
		else if (x->type == 1)
		{
			for (int d = 0; d < nl; d++)
			{
				x->vl[d] = a[p++];
			}
			x->dx = a[p++];
			x->nlo = a[p++];
			x->nhi = a[p++];
		}
		else if (x->type == 2)
		{
			x->m = a[p++];
			x->rows = a + p;
			p += x->m * (nl + 2);
		}
		else
		{
			return -1;
		}
		if (p > na)
		{
			return -1;
		}
	}
	return (int)nf;
}

RR_API int lab_version(void)
{
	return 1;
}

RR_API void lab_free(void *p)
{
	xfree(p);
}

/* -------------------------------------------------------------- instances --- */
/* keys64: the current public layout -- int64 key per run, int64 lattice-unit endpoints */
#define LT i64
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 0
#define LKEY 1
#define SUF keys64
#include "rr_layout_kern.h"

/* csr64: row index + int64 endpoints (separate arrays) */
#define LT i64
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 0
#define LKEY 0
#define SUF csr64
#include "rr_layout_kern.h"

/* csr32: row index + int32 endpoints (separate arrays) */
#define LT int32_t
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 0
#define LKEY 0
#define SUF csr32
#include "rr_layout_kern.h"

/* csr16: row index + int16 endpoints (pixel units) */
#define LT int16_t
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 0
#define LKEY 0
#define SUF csr16
#include "rr_layout_kern.h"

/* aos32: row index + packed {int32 start, int32 end} */
#define LT int32_t
#define LSOA 0
#define LREC 2
#define LSO 0
#define LEO 1
#define LROWO -1
#define LRUNIMG 0
#define LKEY 0
#define SUF aos32
#include "rr_layout_kern.h"

/* aos64: row index + packed {int64 start, int64 end} */
#define LT i64
#define LSOA 0
#define LREC 2
#define LSO 0
#define LEO 1
#define LROWO -1
#define LRUNIMG 0
#define LKEY 0
#define SUF aos64
#include "rr_layout_kern.h"

/* aosrow32: packed {int32 row, int32 start, int32 end}, no row index */
#define LT int32_t
#define LSOA 0
#define LREC 3
#define LSO 1
#define LEO 2
#define LROWO 0
#define LRUNIMG 0
#define LKEY 3
#define SUF aosrow32
#include "rr_layout_kern.h"

/* coo32: int32 row per run + int32 endpoints (flat, separate arrays) */
#define LT int32_t
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 0
#define LKEY 2
#define SUF coo32
#include "rr_layout_kern.h"

/* runimg32: run image -- count per row, int32 start / end planes of a fixed capacity */
#define LT int32_t
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 1
#define LKEY 0
#define SUF runimg32
#include "rr_layout_kern.h"

/* runimg16: run image with int16 planes (pixel units) */
#define LT int16_t
#define LSOA 1
#define LREC 1
#define LSO 0
#define LEO 0
#define LROWO -1
#define LRUNIMG 1
#define LKEY 0
#define SUF runimg16
#include "rr_layout_kern.h"
