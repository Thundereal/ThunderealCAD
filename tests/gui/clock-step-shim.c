/* A wall clock that steps when told to: the time of day plus an offset
 * that fc_clock_step() moves, or that a schedule moves by itself. Preloaded
 * into FreeCAD by the clock step tests (tests/gui/clock-step.py,
 * tests/gui/drain-clock-step.py), which call it through ctypes -- what a
 * clock resync does on its own schedule (WSL2 with two time masters: back
 * about a second every half minute).
 *
 * Both readings of the time of day are covered:
 *
 * - gettimeofday(), which Coin reads (SbTime::getTimeOfDay): every event
 *   stamp and every sensor;
 * - clock_gettime(CLOCK_REALTIME), which is what libstdc++'s
 *   std::chrono::system_clock reads -- and high_resolution_clock, which
 *   is the same clock there.
 *
 * The steady clock is clock_gettime(CLOCK_MONOTONIC) and is passed on
 * untouched.
 *
 * And the waits that take the time of day as a deadline, so that the stepped
 * world is of one piece, as a real step is -- the kernel and the process see
 * the same clock then. The process reads the stepped time of day here, adds
 * its timeout and hands the sum to the kernel, which waits by the true one:
 * after thirty steps back that deadline lies half a minute in the kernel's
 * past, the wait returns at once, and a caller that then finds its steady
 * deadline not reached waits again -- a busy loop no real step makes. The
 * conda toolchain's libstdc++ has no pthread_cond_clockwait, so every
 * std::condition_variable::wait_for is such a wait: ServiceWorkers' idle
 * helper read the time of day a million times in one stepped load, and
 * drain-clock-step failed on it now and then (2026-11-30). Covered, their
 * deadline moved back by the shift:
 *
 * - pthread_cond_timedwait(), on a condition variable that waits by the time
 *   of day -- not one made with pthread_condattr_setclock(CLOCK_MONOTONIC),
 *   as Qt's and Python's are, whose deadline is the steady clock's;
 * - sem_timedwait(), which is by the time of day always (Python's locks);
 * - clock_nanosleep(CLOCK_REALTIME, TIMER_ABSTIME).
 *
 * Left alone, nothing in the program or what it loads calling them:
 * pthread_mutex_timedlock(), pthread_rwlock_timed*lock(), mq_timed*().
 *
 * The schedule is for a step that has to fall INSIDE something the test
 * cannot interrupt -- a slice of work on the thread the test itself runs
 * on. Its steps are a function of the steady clock and of nothing else,
 * so a step is made at its time whether or not anybody is reading. */
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdatomic.h>

static double offset;
static long calls;
static long reads;

/* The schedule: `sched_count` steps of `sched_amount` seconds, the first
 * at `sched_first` on the steady clock, one every `sched_every` seconds */
static double sched_amount;
static double sched_first;
static double sched_every;
static volatile int sched_count;

/* The kernel's clocks, asked directly: no dlsym(RTLD_NEXT, ...) on the way.
 * A lookup there can allocate and free (its dlerror buffer), and the clock is
 * read from inside allocators -- AddressSanitizer's free() quarantines through
 * MonotonicNanoTime(), which reached this lookup, whose free() ran nested in
 * the first and freed the buffer twice. A syscall is slower than the vDSO,
 * which a test does not notice. */
static int raw_clock_gettime(clockid_t id, struct timespec* ts)
{
    return (int)syscall(SYS_clock_gettime, id, ts);
}

static double steady(void)
{
    struct timespec ts;
    raw_clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

/* How many of the schedule's steps have been made by now */
static long stepped(void)
{
    int count = sched_count;
    if (count <= 0) {
        return 0;
    }
    double t = steady();
    if (t < sched_first) {
        return 0;
    }
    long n = (long)((t - sched_first) / sched_every) + 1;
    return n > count ? count : n;
}

static double shift(void)
{
    return offset + sched_amount * (double)stepped();
}

void fc_clock_step(double seconds)
{
    offset += seconds;
}

/* `count` steps of `seconds`, the first `delay` seconds from now and one
 * every `every` seconds after it. Replaces a schedule that is running. */
void fc_clock_schedule(double seconds, double delay, double every, int count)
{
    sched_count = 0;
    sched_amount = seconds;
    sched_first = steady() + delay;
    sched_every = every > 0.0 ? every : 1.0;
    sched_count = count;
}

/* End the schedule and take its steps back: the time of day is where it
 * was before the schedule, as after a resync that has caught up. Answers
 * how many steps were made. */
long fc_clock_unschedule(void)
{
    long n = stepped();
    sched_count = 0;
    return n;
}

/* How often the time of day was read: proof for the test that the shim is
 * in the path at all */
long fc_clock_calls(void)
{
    return calls;
}

/* The same for clock_gettime(CLOCK_REALTIME) */
long fc_clock_reads(void)
{
    return reads;
}

int gettimeofday(struct timeval* restrict tv, void* restrict tz)
{
    int r = (int)syscall(SYS_gettimeofday, tv, tz);  /* see raw_clock_gettime() */
    ++calls;
    if (r == 0 && tv) {
        double by = shift();
        if (by != 0.0) {
            long long us = (long long)tv->tv_sec * 1000000LL + tv->tv_usec
                + (long long)(by * 1e6);
            tv->tv_sec = (time_t)(us / 1000000LL);
            tv->tv_usec = (suseconds_t)(us % 1000000LL);
        }
    }
    return r;
}

int clock_gettime(clockid_t id, struct timespec* ts)
{
    int r = raw_clock_gettime(id, ts);
    if (id != CLOCK_REALTIME) {
        return r;
    }
    ++reads;
    if (r == 0 && ts) {
        double by = shift();
        if (by != 0.0) {
            long long ns = (long long)ts->tv_sec * 1000000000LL + ts->tv_nsec
                + (long long)(by * 1e9);
            ts->tv_sec = (time_t)(ns / 1000000000LL);
            ts->tv_nsec = (long)(ns % 1000000000LL);
        }
    }
    return r;
}

/* The deadline a caller made from the stepped time of day, as the kernel's
 * own clock has it */
static struct timespec unshifted(const struct timespec* at)
{
    struct timespec out = *at;
    double by = shift();
    if (by != 0.0) {
        long long ns = (long long)at->tv_sec * 1000000000LL + at->tv_nsec - (long long)(by * 1e9);
        if (ns < 0) {
            ns = 0;
        }
        out.tv_sec = (time_t)(ns / 1000000000LL);
        out.tv_nsec = (long)(ns % 1000000000LL);
    }
    return out;
}

/* The next definition of a function this file defines too: looked up when
 * first wanted, not at load -- these are reached before main() */
static void* next(const char* name, void* _Atomic* kept)
{
    void* f = atomic_load(kept);
    if (!f) {
        f = dlsym(RTLD_NEXT, name);
        atomic_store(kept, f);
    }
    return f;
}

/* The condition variables that wait by the steady clock: those initialised
 * with an attribute saying so. By address, in a table nothing allocates;
 * one made by PTHREAD_COND_INITIALIZER, or without an attribute, waits by
 * the time of day. A table too small for them all would shift a steady
 * deadline, so it says when it is full. */
#define STEADY_SLOTS 8192
static _Atomic(pthread_cond_t*) steady_cond[STEADY_SLOTS];
static atomic_int steady_full;

static unsigned slot_of(const pthread_cond_t* cond)
{
    return (unsigned)(((unsigned long)cond >> 4) * 2654435761UL) % STEADY_SLOTS;
}

static void steady_add(pthread_cond_t* cond)
{
    for (unsigned i = 0, at = slot_of(cond); i < STEADY_SLOTS; ++i, at = (at + 1) % STEADY_SLOTS) {
        pthread_cond_t* none = NULL;
        if (atomic_load(&steady_cond[at]) == cond
            || atomic_compare_exchange_strong(&steady_cond[at], &none, cond)) {
            return;
        }
    }
    if (!atomic_exchange(&steady_full, 1)) {
        static const char said[] =
            "clock-step-shim: more steady condition variables than its table "
            "holds; a wait among the rest has its deadline shifted wrongly\n";
        (void)!write(STDERR_FILENO, said, sizeof(said) - 1);
    }
}

static int steady_has(const pthread_cond_t* cond)
{
    for (unsigned i = 0, at = slot_of(cond); i < STEADY_SLOTS; ++i, at = (at + 1) % STEADY_SLOTS) {
        pthread_cond_t* held = atomic_load(&steady_cond[at]);
        if (held == cond) {
            return 1;
        }
        if (!held) {
            return 0;
        }
    }
    return 0;
}

int pthread_cond_init(pthread_cond_t* restrict cond, const pthread_condattr_t* restrict attr)
{
    static void* _Atomic real;
    int (*init)(pthread_cond_t*, const pthread_condattr_t*) = next("pthread_cond_init", &real);
    clockid_t id = CLOCK_REALTIME;
    int r = init(cond, attr);
    if (r == 0 && attr && pthread_condattr_getclock(attr, &id) == 0 && id != CLOCK_REALTIME) {
        steady_add(cond);
    }
    return r;
}

int pthread_cond_timedwait(pthread_cond_t* restrict cond,
                           pthread_mutex_t* restrict mutex,
                           const struct timespec* restrict abstime)
{
    static void* _Atomic real;
    int (*wait)(pthread_cond_t*, pthread_mutex_t*, const struct timespec*) =
        next("pthread_cond_timedwait", &real);
    if (steady_has(cond)) {
        return wait(cond, mutex, abstime);
    }
    struct timespec at = unshifted(abstime);
    return wait(cond, mutex, &at);
}

int sem_timedwait(sem_t* restrict sem, const struct timespec* restrict abstime)
{
    static void* _Atomic real;
    int (*wait)(sem_t*, const struct timespec*) = next("sem_timedwait", &real);
    struct timespec at = unshifted(abstime);
    return wait(sem, &at);
}

int clock_nanosleep(clockid_t id,
                    int flags,
                    const struct timespec* request,
                    struct timespec* remain)
{
    static void* _Atomic real;
    int (*sleep_)(clockid_t, int, const struct timespec*, struct timespec*) =
        next("clock_nanosleep", &real);
    if (id != CLOCK_REALTIME || !(flags & TIMER_ABSTIME) || !request) {
        return sleep_(id, flags, request, remain);
    }
    struct timespec at = unshifted(request);
    return sleep_(id, flags, &at, remain);
}
