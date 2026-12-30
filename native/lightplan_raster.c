/* 光源順を保って放射輝度を合成する。 / Accumulate lightplan.py radiance in emitter order. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#ifdef _MSC_VER
#define restrict __restrict
#endif

#if (defined(__GNUC__) || defined(__clang__)) && defined(__x86_64__) && !defined(_MSC_VER)
#define INLINE inline __attribute__((always_inline))
#define HAVE_AVX2 1
#else
#define INLINE inline
#endif

typedef struct {
    const double *geometry[10];
    const double *emitters, *directions, *body;
    double *out;
    Py_ssize_t pixels, lights;
    double diffuse, a2, a2_pi, f0;
    int cone;
} Raster;

static double clamp(double value, double low, double high)
{
    return value < low ? low : value > high ? high : value;
}

static double smith(double cosine, double a2)
{
    double c = clamp(cosine, 1e-12, 1.0);
    return c + sqrt(a2 + (1.0 - a2) * c * c);
}

static INLINE int accumulate(const Raster *raster)
{
    const double *const *geometry = raster->geometry;
    const double *e = raster->emitters, *d = raster->directions, *body = raster->body;
    double *restrict out = raster->out;
    double diffuse = raster->diffuse, a2 = raster->a2, a2_pi = raster->a2_pi, f0 = raster->f0;
    Py_ssize_t pixels = raster->pixels, lights = raster->lights;
    int cone = raster->cone;
    /* 素地の座標をキャッシュに保つ。 / Keep the surface coordinates in cache. */
    enum { tile = 2048 };
    double view_smith[tile];
    int coincident = 0;
    for (Py_ssize_t start = 0; start < pixels; start += tile) {
        Py_ssize_t stop = pixels - start < tile ? pixels : start + tile;
        for (Py_ssize_t i = start; i < stop; ++i) {
            view_smith[i - start] = smith(geometry[9][i], a2);
        }
        for (Py_ssize_t k = 0; k < lights; ++k) {
            double ex = e[3 * k], ey = e[3 * k + 1], ez = e[3 * k + 2];
            double dx = d[3 * k], dy = d[3 * k + 1], dz = d[3 * k + 2];
            for (Py_ssize_t i = start; i < stop; ++i) {
                double lx = ex - geometry[0][i], ly = ey - geometry[1][i], lz = ez - geometry[2][i];
                double d2 = lx * lx + ly * ly + lz * lz;
                coincident |= d2 == 0.0;
                double inv = 1.0 / sqrt(d2);
                lx *= inv;
                ly *= inv;
                lz *= inv;
                double ndl = lx * geometry[3][i] + ly * geometry[4][i] + lz * geometry[5][i];
                double ndv = geometry[9][i];
                double hx = lx + geometry[6][i], hy = ly + geometry[7][i], hz = lz + geometry[8][i];
                double half = sqrt(hx * hx + hy * hy + hz * hz);
                double ch = clamp((ndl + ndv) / (half < 1e-150 ? 1e-150 : half), 0.0, 1.0);
                double denom = (1.0 - ch * ch) + a2 * ch * ch;
                double schlick = 1.0 - clamp(0.5 * half, 0.0, 1.0);
                double square = schlick * schlick;
                double fresnel = f0 + (1.0 - f0) * (square * square * schlick);
                double specular = a2_pi * fresnel / (denom * denom * smith(ndl, a2) * view_smith[i - start]);
                double alb = body ? body[i] : diffuse;
                double value = (alb + specular) * (ndv > 0.0 ? (ndl < 0.0 ? 0.0 : ndl) : 0.0) / d2;
                if (cone) {
                    double cosine = -(dx * lx + dy * ly + dz * lz);
                    value *= cosine < 0.0 ? 0.0 : cosine;
                }
                out[i] += value;
            }
        }
        if (coincident) {
            return 0;
        }
    }
    return 1;
}

#ifdef HAVE_AVX2
/* 対応 CPU のみで幅の広い命令を使う。 / Use the wider instructions only on supporting CPUs. */
static __attribute__((target("avx2"))) int accumulate_avx2(const Raster *raster)
{
    return accumulate(raster);
}
#endif

static int doubles(PyObject *object, Py_buffer *buf, int flags)
{
    if (PyObject_GetBuffer(object, buf, PyBUF_C_CONTIGUOUS | PyBUF_FORMAT | flags) < 0) {
        return 0;
    }
    if (strcmp(buf->format, "d") || buf->itemsize != sizeof(double) ||
        (uintptr_t)buf->buf % sizeof(double)) {
        PyErr_SetString(PyExc_ValueError, "raster buffers must be aligned native doubles");
        return 0;
    }
    return 1;
}

static PyObject *render(PyObject *self, PyObject *args)
{
    PyObject *geometry, *e, *d, *albedo, *out;
    double diffuse, a2, a2_pi, f0;
    int cone;
    Py_buffer g[10] = {0}, emitters = {0}, aims = {0}, body = {0}, image = {0};
    Raster raster;
    PyObject *result = NULL;
    if (!PyArg_ParseTuple(args, "OOOOOddddp:render", &geometry, &e, &d, &albedo, &out,
                          &diffuse, &a2, &a2_pi, &f0, &cone)) {
        return NULL;
    }
    if (!PyTuple_Check(geometry) || PyTuple_GET_SIZE(geometry) != 10) {
        PyErr_SetString(PyExc_ValueError, "expected ten geometry arrays");
        return NULL;
    }
    if (!doubles(out, &image, PyBUF_WRITABLE) || !doubles(e, &emitters, 0) || !doubles(d, &aims, 0) ||
        (albedo != Py_None && !doubles(albedo, &body, 0))) {
        goto done;
    }
    if (emitters.len != aims.len || emitters.len % (3 * sizeof(double)) ||
        (body.obj && body.len != image.len)) {
        PyErr_SetString(PyExc_ValueError, "inconsistent raster buffer sizes");
        goto done;
    }
    for (int i = 0; i < 10; ++i) {
        if (!doubles(PyTuple_GET_ITEM(geometry, i), &g[i], 0)) {
            goto done;
        }
        if (g[i].len != image.len) {
            PyErr_SetString(PyExc_ValueError, "inconsistent raster geometry size");
            goto done;
        }
        raster.geometry[i] = g[i].buf;
    }
    raster.emitters = emitters.buf;
    raster.directions = aims.buf;
    raster.body = body.buf;
    raster.out = image.buf;
    raster.pixels = image.len / sizeof(double);
    raster.lights = emitters.len / (3 * sizeof(double));
    raster.diffuse = diffuse;
    raster.a2 = a2;
    raster.a2_pi = a2_pi;
    raster.f0 = f0;
    raster.cone = cone;
    int ok;
    Py_BEGIN_ALLOW_THREADS
#ifdef HAVE_AVX2
    if (__builtin_cpu_supports("avx2")) {
        ok = accumulate_avx2(&raster);
    } else
#endif
    {
        ok = accumulate(&raster);
    }
    Py_END_ALLOW_THREADS
    if (ok) {
        result = Py_NewRef(Py_None);
    } else {
        PyErr_SetString(PyExc_ValueError, "light emitter coincides with a surface sample");
    }

done:
    for (int i = 0; i < 10; ++i) {
        PyBuffer_Release(&g[i]);
    }
    PyBuffer_Release(&emitters);
    PyBuffer_Release(&aims);
    PyBuffer_Release(&body);
    PyBuffer_Release(&image);
    return result;
}

static PyMethodDef methods[] = {
    {"render", render, METH_VARARGS, NULL},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "_lightplan_raster", NULL, -1, methods};

PyMODINIT_FUNC PyInit__lightplan_raster(void)
{
    return PyModule_Create(&module);
}
