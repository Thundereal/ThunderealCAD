// SPDX-License-Identifier: LGPL-2.1-or-later

// The clock step shim (clock-step-shim.c) keeps a timed wait a wait: under a
// time of day that steps back, std::condition_variable::wait_for() and
// sem_timedwait() last their timeout and read the clock a handful of times.
//
// The toolchain's libstdc++ has no pthread_cond_clockwait, so wait_for() adds
// its timeout to the time of day it reads -- the stepped one -- and hands the
// kernel that as the deadline. Before the shim moved the deadline too, the
// kernel, which keeps the true time of day, found it in its past and returned
// at once; wait_for() found its steady deadline not reached and went round
// again: a busy loop, a hundred thousand reads of the clock in half a second
// (ServiceWorkers' idle helper did it in drain-clock-step, 2026-11-30).
//
// Run with LD_PRELOAD naming the shim (tests/gui/CMakeLists.txt). Prints PASS
// or FAIL per claim; exits 0 when all hold.

#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <mutex>

#include <dlfcn.h>
#include <semaphore.h>
#include <time.h>

namespace
{

using Schedule = void (*)(double, double, double, int);
using Counter = long (*)();

int failures = 0;

void check(const char* claim, bool holds, double seconds, long reads)
{
    std::printf("%s %s | %.3f s, %ld reads of the time of day\n",
                holds ? "PASS" : "FAIL",
                claim,
                seconds,
                reads);
    failures += holds ? 0 : 1;
}

double steady()
{
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

}  // namespace

int main()
{
    auto schedule = reinterpret_cast<Schedule>(dlsym(RTLD_DEFAULT, "fc_clock_schedule"));
    auto unschedule = reinterpret_cast<Counter>(dlsym(RTLD_DEFAULT, "fc_clock_unschedule"));
    auto reads = reinterpret_cast<Counter>(dlsym(RTLD_DEFAULT, "fc_clock_reads"));
    if (!schedule || !unschedule || !reads) {
        std::printf("FAIL the shim is preloaded | LD_PRELOAD names no clock step shim\n");
        return 1;
    }
    const double timeout = 0.5;
    // generous: a wait takes two or three reads, a busy loop a hundred thousand
    const long few = 1000;

    // The time of day back 0.97 s every 50 ms, from now on
    schedule(-0.97, 0.0, 0.05, 1000);
    {
        timespec pause {0, 200000000};
        nanosleep(&pause, nullptr);  // four steps made: 3.9 s back already
    }

    {
        std::mutex m;
        std::condition_variable cv;
        std::unique_lock<std::mutex> lock(m);
        const long before = reads();
        const double start = steady();
        const bool woken = cv.wait_for(lock, std::chrono::duration<double>(timeout), [] {
            return false;
        });
        const double took = steady() - start;
        const long made = reads() - before;
        check("wait_for() under a stepping clock lasts its timeout",
              !woken && took > 0.9 * timeout && took < 4 * timeout,
              took,
              made);
        check("... and does not poll the clock meanwhile", made < few, took, made);
    }

    {
        sem_t sem;
        sem_init(&sem, 0, 0);
        timespec at {};
        clock_gettime(CLOCK_REALTIME, &at);  // the stepped time of day, as a caller reads it
        at.tv_nsec += static_cast<long>(timeout * 1e9);
        at.tv_sec += at.tv_nsec / 1000000000L;
        at.tv_nsec %= 1000000000L;
        const double start = steady();
        const int r = sem_timedwait(&sem, &at);
        const double took = steady() - start;
        // the deadline was made at one reading of a clock that goes on stepping:
        // it may come up to a step late or early, not at once
        check("sem_timedwait() by the stepped time of day waits, not returning at once",
              r != 0 && took > 0.2 * timeout,
              took,
              0);
        sem_destroy(&sem);
    }

    const long steps = unschedule();
    std::printf("%s the clock did step meanwhile | %ld steps\n",
                steps > 5 ? "PASS" : "FAIL",
                steps);
    failures += steps > 5 ? 0 : 1;
    return failures ? 1 : 0;
}
