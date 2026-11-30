/* Match the original two- and three-term, unit-stride weighted sums on x86 CPUs.
 * All other calls use the CBLAS routine in the installed NumPy wheel. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef double (*dot_fn)(int64_t, const double *, int64_t, const double *, int64_t);
static pthread_once_t provider_once = PTHREAD_ONCE_INIT;
static dot_fn provider;

static void load_provider(void) {
    const char *path = getenv("G4_NUMPY_BLAS");
    void *handle = path ? dlopen(path, RTLD_LAZY | RTLD_LOCAL) : NULL;
    if (handle) provider = (dot_fn)dlsym(handle, "scipy_cblas_ddot64_");
    if (!provider) {
        fputs("G4 replay could not resolve the NumPy CBLAS provider.\n", stderr);
        abort();
    }
}

double scipy_cblas_ddot64_(int64_t n, const double *x, int64_t incx,
                          const double *y, int64_t incy) {
    if ((n == 2 || n == 3) && incx == 1 && incy == 1) {
        double sum = 0.0;
        for (int64_t i = 0; i < n; ++i) sum = fma(x[i], y[i], sum);
        return sum;
    }
    pthread_once(&provider_once, load_provider);
    return provider(n, x, incx, y, incy);
}
