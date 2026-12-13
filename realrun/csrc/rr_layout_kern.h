/* Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
 *
 * Layout template for rr_layouts.c: the same run kernels for one storage layout.
 * Parameters (macros, #undef'd at the end):
 *   LT       coordinate type of the run endpoints
 *   LSOA     1: separate start / end arrays; 0: packed records
 *   LREC     record length in LT units (packed records)
 *   LSO LEO  offsets of start / end inside a record
 *   LROWO    offset of the row inside a record, or -1 (packed records only)
 *   LRUNIMG  1: run image (fixed capacity per row, a count per row)
 *   LKEY     0: row index (CSR) is the public form; 1: int64 key per run; 2: int32 row per
 *            run; 3: row inside the record -- the index is rebuilt on entry, the key
 *            written on exit
 *   SUF      name suffix
 */
#define CAT2(a, b) a##_##b
#define CAT(a, b) CAT2(a, b)
#define F(x) CAT(x, SUF)

#if LSOA
#define RS 1
#else
#define RS LREC
#endif

typedef struct
{
	i64 n, cap;
	LT *s, *e;
} F(vec_t);

static void F(vgrow)(F(vec_t) *v)
{
	i64 nc = v->cap * 2 + 64;
	v->s = (LT *)xrealloc(v->s, sizeof(LT) * (size_t)nc);
	v->e = (LT *)xrealloc(v->e, sizeof(LT) * (size_t)nc);
	v->cap = nc;
}

static inline void F(vpush)(F(vec_t) *v, i64 a, i64 b)
{
	if (v->n == v->cap)
	{
		F(vgrow)(v);
	}
	v->s[v->n] = (LT)a;
	v->e[v->n] = (LT)b;
	v->n++;
}

/* a list view: element i is [s[i*st] + as, e[i*st] + ae) */
typedef struct
{
	const LT *s, *e;
	i64 st, n, as, ae;
} F(lst_t);

/* Fill a list view in caller-owned storage.  Do not pass this six-word structure by value:
 * MinGW's AVX code generator otherwise makes 32-byte-aligned temporaries on a Windows ABI
 * stack that promises only 16-byte alignment.
 * 呼び出し元が持つ領域へ list view を書く。六語の構造体を値渡ししてはならない。MinGW の AVX
 * コード生成器が 16-byte だけを保証する Windows ABI の stack 上に 32-byte 整列の一時領域を置くため。 */
static inline void F(row)(F(lst_t) *l, const lstore_t *a, i64 r, i64 as, i64 ae)
{
	i64 b;
	l->st = RS;
	l->as = as;
	l->ae = ae;
	if (r < 0)
	{
		l->n = 0;
		l->s = l->e = NULL;
		return;
	}
#if LRUNIMG
	b = r * a->cap;
	l->n = a->cnt[r];
#else
	b = a->ptr[r];
	l->n = a->ptr[r + 1] - b;
#endif
#if LSOA
	l->s = (const LT *)a->s + b;
	l->e = (const LT *)a->e + b;
#else
	l->s = (const LT *)a->s + b * LREC + LSO;
	l->e = (const LT *)a->s + b * LREC + LEO;
#endif
}

static inline void F(vlist)(F(lst_t) *l, const F(vec_t) *v, i64 as, i64 ae)
{
	l->s = v->s;
	l->e = v->e;
	l->st = 1;
	l->n = v->n;
	l->as = as;
	l->ae = ae;
}

/* union of two lists (each sorted by start; a list may overlap itself after widening) */
static void F(u2)(const F(lst_t) *A, const F(lst_t) *B, F(vec_t) *o)
{
	i64 i = 0, j = 0, cs = 0, ce = 0;
	int have = 0;
	while (i < A->n || j < B->n)
	{
		i64 s, e;
		if (j >= B->n || (i < A->n && (i64)A->s[i * A->st] + A->as <=
			(i64)B->s[j * B->st] + B->as))
		{
			s = (i64)A->s[i * A->st] + A->as;
			e = (i64)A->e[i * A->st] + A->ae;
			i++;
		}
		else
		{
			s = (i64)B->s[j * B->st] + B->as;
			e = (i64)B->e[j * B->st] + B->ae;
			j++;
		}
		if (e <= s)
		{
			continue;
		}
		if (have && s <= ce)
		{
			if (e > ce)
			{
				ce = e;
			}
		}
		else
		{
			if (have)
			{
				F(vpush)(o, cs, ce);
			}
			cs = s;
			ce = e;
			have = 1;
		}
	}
	if (have)
	{
		F(vpush)(o, cs, ce);
	}
}

/* intersection (lists sorted, disjoint; empty elements skipped) */
static void F(i2)(const F(lst_t) *A, const F(lst_t) *B, F(vec_t) *o)
{
	i64 i = 0, j = 0;
	while (i < A->n && j < B->n)
	{
		i64 s1 = (i64)A->s[i * A->st] + A->as, e1 = (i64)A->e[i * A->st] + A->ae;
		i64 s2 = (i64)B->s[j * B->st] + B->as, e2 = (i64)B->e[j * B->st] + B->ae;
		i64 s, e;
		if (e1 <= s1)
		{
			i++;
			continue;
		}
		if (e2 <= s2)
		{
			j++;
			continue;
		}
		s = s1;
		if (s2 > s)
		{
			s = s2;
		}
		e = e1;
		if (e2 < e)
		{
			e = e2;
		}
		if (s < e)
		{
			F(vpush)(o, s, e);
		}
		if (e1 < e2)
		{
			i++;
		}
		else
		{
			j++;
		}
	}
}

/* A minus B (both normalised, no offsets) */
static void F(d2)(const F(lst_t) *A, const F(lst_t) *B, F(vec_t) *o)
{
	i64 j = 0;
	for (i64 i = 0; i < A->n; i++)
	{
		i64 s = (i64)A->s[i * A->st] + A->as, e = (i64)A->e[i * A->st] + A->ae;
		while (j < B->n && (i64)B->e[j * B->st] + B->ae <= s)
		{
			j++;
		}
		{
			i64 k = j;
			while (k < B->n && (i64)B->s[k * B->st] + B->as < e)
			{
				i64 bs = (i64)B->s[k * B->st] + B->as, be = (i64)B->e[k * B->st] + B->ae;
				if (bs > s)
				{
					F(vpush)(o, s, bs);
				}
				if (be > s)
				{
					s = be;
				}
				if (s >= e)
				{
					break;
				}
				k++;
			}
		}
		if (s < e)
		{
			F(vpush)(o, s, e);
		}
	}
}

/* one list through a transform: dilation coalesces, erosion drops empties */
static void F(x1)(const F(lst_t) *A, int erode, F(vec_t) *o)
{
	if (!erode)
	{
		F(lst_t) z = *A;
		z.n = 0;
		F(u2)(A, &z, o);
		return;
	}
	for (i64 i = 0; i < A->n; i++)
	{
		i64 s = (i64)A->s[i * A->st] + A->as, e = (i64)A->e[i * A->st] + A->ae;
		if (s < e)
		{
			F(vpush)(o, s, e);
		}
	}
}

/* x clip to [x0, x1) */
static void F(clip1)(const F(lst_t) *A, i64 x0, i64 x1, F(vec_t) *o)
{
	for (i64 i = 0; i < A->n; i++)
	{
		i64 s = (i64)A->s[i * A->st] + A->as, e = (i64)A->e[i * A->st] + A->ae;
		if (s < x0)
		{
			s = x0;
		}
		if (e > x1)
		{
			e = x1;
		}
		if (s < e)
		{
			F(vpush)(o, s, e);
		}
	}
}

/* ----------------------------------------------------------- store assembly --- */
/* chunk c covered target rows [b[c], b[c+1]) and wrote its runs in v[c]; cnt[r] per row */
static void F(assemble)(lstore_t *o, i64 nrows, i64 nch, const i64 *b, F(vec_t) *v, i64 *cnt,
	int nt)
{
	i64 *base = (i64 *)xmalloc(sizeof(i64) * (size_t)(nch + 1));
	i64 tot = 0;
	memset(o, 0, sizeof(*o));
	for (i64 c = 0; c < nch; c++)
	{
		base[c] = tot;
		tot += v[c].n;
	}
	o->nrows = nrows;
	o->n = tot;
#if LRUNIMG
	{
		i64 cap = 0;
		for (i64 r = 0; r < nrows; r++)
		{
			if (cnt[r] > cap)
			{
				cap = cnt[r];
			}
		}
		o->cap = cap;
		o->cnt = (int32_t *)xmalloc(sizeof(int32_t) * (size_t)(nrows + 1));
		o->s = xmalloc(sizeof(LT) * (size_t)(nrows * cap + 1));
		o->e = xmalloc(sizeof(LT) * (size_t)(nrows * cap + 1));
		i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
		for (c = 0; c < nch; c++)
		{
			i64 p = 0;
			for (i64 r = b[c]; r < b[c + 1]; r++)
			{
				i64 k = cnt[r];
				o->cnt[r] = (int32_t)k;
				if (k)
				{
					memcpy((LT *)o->s + r * cap, v[c].s + p, sizeof(LT) * (size_t)k);
					memcpy((LT *)o->e + r * cap, v[c].e + p, sizeof(LT) * (size_t)k);
				}
				p += k;
			}
			xfree(v[c].s);
			xfree(v[c].e);
		}
	}
#else
	o->ptr = (i64 *)xmalloc(sizeof(i64) * (size_t)(nrows + 1));
#if LSOA
	o->s = xmalloc(sizeof(LT) * (size_t)(tot + 1));
	o->e = xmalloc(sizeof(LT) * (size_t)(tot + 1));
#else
	o->s = xmalloc(sizeof(LT) * (size_t)(tot * LREC + 1));
#endif
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 p = base[c];
#if LSOA
		i64 n = v[c].n;
		if (n)
		{
			memcpy((LT *)o->s + p, v[c].s, sizeof(LT) * (size_t)n);
			memcpy((LT *)o->e + p, v[c].e, sizeof(LT) * (size_t)n);
		}
		for (i64 r = b[c]; r < b[c + 1]; r++)
		{
			o->ptr[r] = p;
			p += cnt[r];
		}
#else
		{
			LT *rec = (LT *)o->s + p * LREC;
			i64 k = 0;
			for (i64 r = b[c]; r < b[c + 1]; r++)
			{
				o->ptr[r] = p;
				for (i64 t = 0; t < cnt[r]; t++, k++)
				{
#if LROWO >= 0
					rec[k * LREC + LROWO] = (LT)r;
#endif
					rec[k * LREC + LSO] = v[c].s[k];
					rec[k * LREC + LEO] = v[c].e[k];
				}
				p += cnt[r];
			}
		}
#endif
		xfree(v[c].s);
		xfree(v[c].e);
	}
	o->ptr[nrows] = tot;
#endif
	xfree(base);
	xfree(cnt);
	xfree(v);
}

/* ---------------------------------------------------------------- passes --- */
#define PK_X 0
#define PK_PAIR 1
#define PK_ROWS 2
#define PK_CLIP 3

typedef struct
{
	int kind;
	int erode;           /* intersection instead of union */
	i64 d1[LAB_MAXL];    /* source offsets (common coordinates) */
	i64 a1s, a1e;        /* x add to start / end of the first source */
	int two;             /* PAIR: second source present */
	i64 d2[LAB_MAXL];
	i64 a2s, a2e;
	i64 m;               /* ROWS: offsets */
	const i64 *rows;     /* ROWS: m * (nl + 2): offset, lo, hi */
	i64 x0, x1;          /* CLIP */
} F(pass_t);

static void F(pass)(lstore_t *o, const geom_t *T, const lstore_t *S, const geom_t *G,
	const F(pass_t) *p)
{
	int nl = T->nl;
	i64 work = S->n + T->nrows;
	int nt;
	i64 nch;
	i64 *b, *cnt;
	F(vec_t) *v;
	if (p->kind == PK_ROWS)
	{
		work += S->n * (p->m - 1);
	}
	nt = nthreads_for(work / RUNS_GRAIN);
	nch = chunk_count(T->nrows, nt);
	b = (i64 *)xmalloc(sizeof(i64) * (size_t)(nch + 1));
	for (i64 c = 0; c <= nch; c++)
	{
		b[c] = (T->nrows * c) / nch;
	}
	cnt = (i64 *)xmalloc(sizeof(i64) * (size_t)(T->nrows + 1));
	v = (F(vec_t) *)xcalloc((size_t)nch, sizeof(F(vec_t)));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		i64 cc[LAB_MAXL] = {0};
		F(vec_t) *out = &v[c];
		F(vec_t) acc[2];
		memset(acc, 0, sizeof(acc));
		geom_coords(T, b[c], cc);
		for (i64 r = b[c]; r < b[c + 1]; r++)
		{
			i64 before = out->n;
			if (p->kind == PK_X)
			{
				i64 sr = geom_row(G, cc, p->d1);
				if (sr >= 0)
				{
					F(lst_t) l;
					F(row)(&l, S, sr, p->a1s, p->a1e);
					F(x1)(&l, p->erode, out);
				}
			}
			else if (p->kind == PK_CLIP)
			{
				i64 sr = geom_row(G, cc, p->d1);
				if (sr >= 0)
				{
					F(lst_t) l;
					F(row)(&l, S, sr, 0, 0);
					F(clip1)(&l, p->x0, p->x1, out);
				}
			}
			else if (p->kind == PK_PAIR)
			{
				F(lst_t) l1;
				F(row)(&l1, S, geom_row(G, cc, p->d1), p->a1s, p->a1e);
				if (!p->two)
				{
					F(x1)(&l1, 0, out);
				}
				else
				{
					F(lst_t) l2;
					F(row)(&l2, S, geom_row(G, cc, p->d2), p->a2s, p->a2e);
					if (p->erode)
					{
						F(i2)(&l1, &l2, out);
					}
					else
					{
						F(u2)(&l1, &l2, out);
					}
				}
			}
			else
			{
				/* ROWS: accumulate over the element rows in two scratch lists */
				int cur = 0, started = 0, dead = 0;
				for (i64 j = 0; j < p->m && !dead; j++)
				{
					const i64 *rw = p->rows + j * (nl + 2);
					/* zero-filled past nl: gcc 16 cannot see that geom_row reads only nl entries */
					i64 d[LAB_MAXL] = {0};
					i64 sr;
					F(lst_t) l;
					for (int a = 0; a < nl; a++)
					{
						if (p->erode)
						{
							d[a] = rw[a];
						}
						else
						{
							d[a] = -rw[a];
						}
					}
					sr = geom_row(G, cc, d);
					if (p->erode)
					{
						F(row)(&l, S, sr, -rw[nl], -rw[nl + 1]);
						if (l.n == 0)
						{
							dead = 1;
							break;
						}
					}
					else
					{
						F(row)(&l, S, sr, rw[nl], rw[nl + 1]);
						if (l.n == 0)
						{
							continue;
						}
					}
					acc[1 - cur].n = 0;
					if (!started)
					{
						F(x1)(&l, p->erode, &acc[1 - cur]);
						started = 1;
					}
					else if (p->erode)
					{
						F(lst_t) prior;
						F(vlist)(&prior, &acc[cur], 0, 0);
						F(i2)(&prior, &l, &acc[1 - cur]);
					}
					else
					{
						F(lst_t) prior;
						F(vlist)(&prior, &acc[cur], 0, 0);
						F(u2)(&prior, &l, &acc[1 - cur]);
					}
					cur = 1 - cur;
					if (p->erode && acc[cur].n == 0)
					{
						dead = 1;
					}
				}
				if (started && !dead)
				{
					for (i64 k = 0; k < acc[cur].n; k++)
					{
						F(vpush)(out, acc[cur].s[k], acc[cur].e[k]);
					}
				}
			}
			cnt[r] = out->n - before;
			geom_next(T, cc);
		}
		xfree(acc[0].s);
		xfree(acc[0].e);
		xfree(acc[1].s);
		xfree(acc[1].e);
	}
	F(assemble)(o, T->nrows, nch, b, v, cnt, nt);
	xfree(b);
}

static void F(sfree)(lstore_t *a)
{
	xfree(a->ptr);
	xfree(a->cnt);
	xfree(a->s);
	xfree(a->e);
	xfree(a->key);
	memset(a, 0, sizeof(*a));
}

/* entry: a view with a row index over the input (COO layouts build it; borrowed arrays) */
static void F(view_in)(lstore_t *w, const lstore_t *in, i64 nrows)
{
	*w = *in;
	w->nrows = nrows;
#if LKEY
	{
		i64 *ptr = (i64 *)xcalloc((size_t)(nrows + 1), sizeof(i64));
		i64 n = in->n;
#if LKEY == 1
		const i64 *k = (const i64 *)in->key;
#define KEYAT(i) k[i]
#elif LKEY == 2
		const int32_t *k = (const int32_t *)in->key;
#define KEYAT(i) (i64)k[i]
#else
		const LT *k = (const LT *)in->s + LROWO;
#define KEYAT(i) (i64)k[(i) * LREC]
#endif
		/* keys ascend: one pass writes the first index of every row */
		i64 r = 0;
		for (i64 i = 0; i < n; i++)
		{
			i64 key = KEYAT(i);
			while (r <= key)
			{
				ptr[r++] = i;
			}
		}
		while (r <= nrows)
		{
			ptr[r++] = n;
		}
#undef KEYAT
		w->ptr = ptr;
		w->key = NULL;
	}
#endif
}

static void F(view_free)(lstore_t *w)
{
#if LKEY
	xfree(w->ptr);
#endif
	(void)w;
}

/* exit: the public form (COO layouts: key per run, no row index) */
static void F(publish)(lstore_t *o)
{
#if LKEY == 1 || LKEY == 2
	{
		i64 nrows = o->nrows;
		int nt = nthreads_for(o->n / RUNS_GRAIN);
#if LKEY == 1
		i64 *k = (i64 *)xmalloc(sizeof(i64) * (size_t)(o->n + 1));
#else
		int32_t *k = (int32_t *)xmalloc(sizeof(int32_t) * (size_t)(o->n + 1));
#endif
		i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
		for (r = 0; r < nrows; r++)
		{
			for (i64 i = o->ptr[r]; i < o->ptr[r + 1]; i++)
			{
				k[i] = r;
			}
		}
		o->key = k;
		xfree(o->ptr);
		o->ptr = NULL;
	}
#elif LKEY == 3
	xfree(o->ptr);
	o->ptr = NULL;
#endif
	(void)o;
}

/* ------------------------------------------------------------ public entries --- */
RR_API int F(lab_morph)(const lstore_t *in, int nl, const i64 *shape, const i64 *pad, const i64 *prog,
	i64 nprog, int erode, i64 x0, i64 x1, lstore_t *out)
{
	geom_t GI, GW;
	i64 zero[LAB_MAXL] = {0};
	i64 org[LAB_MAXL];
	lab_fac_t fac[64];
	int nf;
	lstore_t cur, nxt, view;
	const lstore_t *src;
	const geom_t *sg;
	int have = 0;
	if (nl < 1 || nl > LAB_MAXL)
	{
		return -1;
	}
	nf = lab_parse(prog, nprog, nl, fac, 64);
	if (nf < 0)
	{
		return -2;
	}
	for (int a = 0; a < nl; a++)
	{
		org[a] = -pad[a];
	}
	geom_init(&GI, nl, shape, zero);
	{
		i64 ws[LAB_MAXL];
		for (int a = 0; a < nl; a++)
		{
			ws[a] = shape[a] + 2 * pad[a];
		}
		geom_init(&GW, nl, ws, org);
	}
	F(view_in)(&view, in, GI.nrows);
	src = &view;
	sg = &GI;
	memset(&cur, 0, sizeof(cur));
	for (int f = 0; f < nf; f++)
	{
		const lab_fac_t *fc = &fac[f];
		F(pass_t) p;
		memset(&p, 0, sizeof(p));
		p.erode = erode;
		if (fc->type == 0)
		{
			p.kind = PK_X;
			if (erode)
			{
				p.a1s = -fc->lo;
				p.a1e = -fc->hi;
			}
			else
			{
				p.a1s = fc->lo;
				p.a1e = fc->hi;
			}
			F(pass)(&nxt, &GW, src, sg, &p);
			if (have)
			{
				F(sfree)(&cur);
			}
			cur = nxt;
			have = 1;
		}
		else if (fc->type == 2)
		{
			p.kind = PK_ROWS;
			p.m = fc->m;
			p.rows = fc->rows;
			F(pass)(&nxt, &GW, src, sg, &p);
			if (have)
			{
				F(sfree)(&cur);
			}
			cur = nxt;
			have = 1;
		}
		else
		{
			/* segment {t v : nlo <= t <= nhi} by doubling; erosion uses -v */
			i64 sg1 = 1, cntt = fc->nhi - fc->nlo + 1, L;
			if (erode)
			{
				sg1 = -1;
			}
			/* first pass: shift(A, nlo v) [ u/n shift(A, (nlo+1) v) ] */
			p.kind = PK_PAIR;
			for (int a = 0; a < nl; a++)
			{
				p.d1[a] = -sg1 * fc->nlo * fc->vl[a];
				p.d2[a] = -sg1 * (fc->nlo + 1) * fc->vl[a];
			}
			p.a1s = p.a1e = sg1 * fc->nlo * fc->dx;
			p.a2s = p.a2e = sg1 * (fc->nlo + 1) * fc->dx;
			p.two = cntt > 1;
			F(pass)(&nxt, &GW, src, sg, &p);
			if (have)
			{
				F(sfree)(&cur);
			}
			cur = nxt;
			have = 1;
			L = 2;
			if (cntt < 2)
			{
				L = 1;
			}
			while (L < cntt)
			{
				i64 step = L;
				if (cntt - L < step)
				{
					step = cntt - L;
				}
				memset(&p, 0, sizeof(p));
				p.erode = erode;
				p.kind = PK_PAIR;
				p.two = 1;
				for (int a = 0; a < nl; a++)
				{
					p.d2[a] = -sg1 * step * fc->vl[a];
				}
				p.a2s = p.a2e = sg1 * step * fc->dx;
				F(pass)(&nxt, &GW, &cur, &GW, &p);
				F(sfree)(&cur);
				cur = nxt;
				L += step;
			}
		}
		src = &cur;
		sg = &GW;
	}
	/* crop to the input grid and the x range */
	{
		F(pass_t) p;
		memset(&p, 0, sizeof(p));
		p.kind = PK_CLIP;
		p.x0 = x0;
		p.x1 = x1;
		F(pass)(out, &GI, src, sg, &p);
	}
	if (have)
	{
		F(sfree)(&cur);
	}
	F(view_free)(&view);
	F(publish)(out);
	return 0;
}

RR_API int F(lab_setop)(const lstore_t *a, const lstore_t *b, i64 nrows, int op, lstore_t *out)
{
	lstore_t va, vb;
	int nt;
	i64 nch, *bb, *cnt;
	F(vec_t) *v;
	F(view_in)(&va, a, nrows);
	F(view_in)(&vb, b, nrows);
	nt = nthreads_for((a->n + b->n + nrows) / RUNS_GRAIN);
	nch = chunk_count(nrows, nt);
	bb = (i64 *)xmalloc(sizeof(i64) * (size_t)(nch + 1));
	for (i64 c = 0; c <= nch; c++)
	{
		bb[c] = (nrows * c) / nch;
	}
	cnt = (i64 *)xmalloc(sizeof(i64) * (size_t)(nrows + 1));
	v = (F(vec_t) *)xcalloc((size_t)nch, sizeof(F(vec_t)));
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		for (i64 r = bb[c]; r < bb[c + 1]; r++)
		{
			i64 before = v[c].n;
			F(lst_t) la, lb;
			F(row)(&la, &va, r, 0, 0);
			F(row)(&lb, &vb, r, 0, 0);
			if (op == 0)
			{
				F(u2)(&la, &lb, &v[c]);
			}
			else if (op == 1)
			{
				F(i2)(&la, &lb, &v[c]);
			}
			else
			{
				F(d2)(&la, &lb, &v[c]);
			}
			cnt[r] = v[c].n - before;
		}
	}
	F(assemble)(out, nrows, nch, bb, v, cnt, nt);
	xfree(bb);
	F(view_free)(&va);
	F(view_free)(&vb);
	F(publish)(out);
	return 0;
}

RR_API int F(lab_from_dense)(const uint8_t *m, i64 nrows, i64 W, i64 upp, lstore_t *out)
{
	int nt = nthreads_for(nrows * W / 64);
	i64 nch = chunk_count(nrows, nt);
	i64 *bb = (i64 *)xmalloc(sizeof(i64) * (size_t)(nch + 1));
	i64 *cnt = (i64 *)xmalloc(sizeof(i64) * (size_t)(nrows + 1));
	F(vec_t) *v = (F(vec_t) *)xcalloc((size_t)nch, sizeof(F(vec_t)));
	for (i64 c = 0; c <= nch; c++)
	{
		bb[c] = (nrows * c) / nch;
	}
	i64 c;
#pragma omp parallel for schedule(dynamic, 1) num_threads(nt)
	for (c = 0; c < nch; c++)
	{
		for (i64 r = bb[c]; r < bb[c + 1]; r++)
		{
			const uint8_t *row = m + r * W;
			i64 before = v[c].n;
			i64 x = 0, st = -1;
			while (x < W)
			{
				if (x + 8 <= W)
				{
					u64 wd;
					memcpy(&wd, row + x, 8);
					if ((st < 0 && wd == 0) || (st >= 0 && wd == 0x0101010101010101ULL))
					{
						x += 8;
						continue;
					}
				}
				if (row[x])
				{
					if (st < 0)
					{
						st = x;
					}
				}
				else if (st >= 0)
				{
					F(vpush)(&v[c], st * upp, x * upp);
					st = -1;
				}
				x++;
			}
			if (st >= 0)
			{
				F(vpush)(&v[c], st * upp, W * upp);
			}
			cnt[r] = v[c].n - before;
		}
	}
	F(assemble)(out, nrows, nch, bb, v, cnt, nt);
	xfree(bb);
	F(publish)(out);
	return 0;
}

RR_API int F(lab_to_dense)(const lstore_t *a, i64 nrows, i64 W, i64 upp, uint8_t *out)
{
	lstore_t va;
	int nt = nthreads_for((nrows * W / 16 + a->n) / RUNS_GRAIN);
	int sh = 0;
	while (((i64)1 << sh) < upp)
	{
		sh++;
	}
	F(view_in)(&va, a, nrows);
	i64 r;
#pragma omp parallel for schedule(static) num_threads(nt)
	for (r = 0; r < nrows; r++)
	{
		uint8_t *row = out + r * W;
		F(lst_t) l;
		F(row)(&l, &va, r, 0, 0);
		memset(row, 0, (size_t)W);
		for (i64 i = 0; i < l.n; i++)
		{
			i64 s = (i64)l.s[i * l.st] >> sh, e = (i64)l.e[i * l.st] >> sh;
			memset(row + s, 1, (size_t)(e - s));
		}
	}
	F(view_free)(&va);
	return 0;
}

#undef RS
#undef F
#undef LT
#undef LSOA
#undef LREC
#undef LSO
#undef LEO
#undef LROWO
#undef LRUNIMG
#undef LKEY
#undef SUF
