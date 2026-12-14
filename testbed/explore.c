// Exhaust a small, explicit domain on QNX. No clocks or simulator IPC.
#include "protocol.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { N = 4 };
static unsigned nodes, leaves, transitions;

static void visit(const Batch *b, const Phase *previous) {
  Phase s[N];
  memcpy(s, previous, sizeof s);
  reserve(b, s);
  nodes++;
  unsigned progress = 0, waiting = 0;

  for (unsigned i = 0; i < N; i++) {
    // Pairwise reference implementation. A blocked older job has already
    // been denied, so only surviving waiters are allowed to delay a grant.
    bool blocked = false, conflict = false;
    for (unsigned k = 0; k < N; k++) {
      if (k == i || !(b->plan[i].mask & b->plan[k].mask))
        continue;
      if (previous[k] == LOCKED || previous[k] == SAFE)
        blocked = true;
      if (previous[k] == PREPARE ||
          (k < i && (s[k] == WAIT || s[k] == PREPARE)))
        conflict = true;
      assert(s[i] != PREPARE ||
             (s[k] != PREPARE && s[k] != LOCKED && s[k] != SAFE));
    }

    if (previous[i] == WAIT)
      assert(s[i] == (blocked ? DENIED : conflict ? WAIT : PREPARE));
    else
      assert(previous[i] == s[i]);
    waiting += s[i] == WAIT;
    progress += s[i] == PREPARE;
  }

  assert(!waiting || progress);
  if (!progress) {
    leaves++;
    return;
  }

  const Phase outcomes[] = {DONE, SAFE, LOCKED};
  for (unsigned i = 0; i < N; i++)
    if (s[i] == PREPARE) {
      for (unsigned k = 0; k < 3; k++) {
        s[i] = outcomes[k];
        transitions++;
        visit(b, s);
      }

      s[i] = PREPARE;
    }
}

static int pressure(int ms, int onset, int rate) {
  return 80000 - rate * (ms > onset ? ms - onset
                                    : 0); // Pa, independent physical oracle
}

int explore(void) {
  Batch b = {.count = N};
  for (unsigned code = 0; code < 2401; code++) {
    unsigned c = code;
    for (unsigned i = 0; i < N; i++, c /= 7)
      b.plan[i].mask = c % 7 + 1;
    visit(&b, (Phase[N]){WAIT, WAIT, WAIT, WAIT});
  }

  printf("{\"sets\":2401,\"nodes\":%u,\"leaves\":%u,\"edges\":%u,\"grid\":[",
         nodes, leaves, transitions);
  // Each row holds actual loss in Pa/ms, positive sensor bias in kPa and
  // action duration. Compare a nominal contract to a bounded contract.
  const int durations[] = {5, 20, 40};
  unsigned row = 0;

  for (int rate = 240; rate <= 260; rate += 10)
    for (int bias = 0; bias <= 1; bias++)
      for (int d = 0; d < 3; d++) {
        int duration = durations[d];
        unsigned unsafe[2] = {0}, withheld[2] = {0}, supported = 0,
                 reclaimed = 0;

        for (int lag = 0; lag < 80; lag++)
          for (int onset = 161; onset <= 480; onset++) {
            unsigned reading =
                (pressure(400 - lag, onset, rate) + 999) / 1000 + bias;
            bool holds = pressure(400 + duration, onset, rate) >= 65000;
            supported += holds;
            Instant age = (lag + duration) * NS;
            bool grant[] = {projected(reading, 250, age, 0) >= 65,
                            projected(reading, 260, age, 2) >= 65};

            for (int k = 0; k < 2; k++) {
              unsafe[k] += grant[k] && !holds;
              withheld[k] += !grant[k] && holds;
            }
            assert(!grant[1] || holds);

            // Counterfactual only. Spend 5 ms acquiring one new sample.
            // A late grant must be supported at the later completion time.
            if (!grant[1]) {
              unsigned fresh = (pressure(405, onset, rate) + 999) / 1000 + bias;
              if (projected(fresh, 260, duration * NS, 2) >= 65) {
                assert(holds && pressure(405 + duration, onset, rate) >= 65000);
                reclaimed++;
              }
            }
          }

        printf("%s[%d,%d,%d,%u,%u,%u,%u,%u,%u]", row++ ? "," : "", rate, bias,
               duration, supported, unsafe[0], withheld[0], unsafe[1],
               withheld[1], reclaimed);
      }
  puts("]}");
  return 0;
}
