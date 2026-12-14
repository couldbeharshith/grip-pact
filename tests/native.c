#include "scenarios.h"
#include <assert.h>
#include <stdio.h>

static void exercise(int index, Fault fault) {
  const Contract *c = &cases[index];
  Resource r = {0};
  Plant s = {.c = c, .fault = fault, .fence = 41};
  Pact p, other;
  assert(pact_begin(&p, c, &r, simulator(&s), 41, 0));
  assert(!pact_begin(&other, c, &r, simulator(&s), 42, 0));

  for (unsigned n = 1;
       n <= c->quorum + 3 && !pact_done(&p) && p.phase != RECOVER; n++) {
    Frame f = {
        .seq = n, .expected = p.phase, .tx = 41, .captured = n * 80 * MS};
    if (!sample(&s, &f)) {
      pact_tick(&p, p.last + c->watchdog);
      break;
    }

    pact_submit(&p, &f, n * 80 * MS);
  }
  const Reason expected[] = {
      ACCEPT,        STALE,   ORDER,    IDENTITY, WITNESS, INVARIANT, SILENCE,
      POSTCONDITION, WITNESS, IO_ERROR, SILENCE,  SILENCE, WITNESS};
  assert(p.reason == expected[fault]);
  assert(p.transferred == (fault == CLEAN || fault == UNCERTAIN ||
                           fault == WRITE_FAIL || fault == LOST_CONFIRM));
  if (fault == CLEAN) {
    assert(p.phase == COMMITTED && !r.busy && r.owner == DESTINATION &&
           s.commands == 3);
  } else {
    assert(p.phase == RECOVER && r.busy && r.owner == INTERLOCK &&
           s.latest == COMPENSATE);

    for (int k = 1; k <= 30; k++)
      pact_tick(&p, p.recover_at + k * 10 * MS);
    assert(p.phase == (fault == JAM ? LOCKED : SAFE));
    assert(r.busy);
  }

  unsigned total = s.commands;
  pact_submit(&p, NULL, 3000 * MS);
  assert(total == s.commands);
  r.owner = SOURCE;
  r.busy = false;
  assert(!pact_begin(&other, c, &r, simulator(&s), 41, 3000 * MS));
}

// Mutate one dimension at each edge, including the final confirmation.
// A bad confirmation must never trigger a second transfer.
static void mutate(const Contract *c, unsigned edge, int dim) {
  Resource r = {0};
  Plant s = {.c = c, .fence = 7};
  Pact p;
  assert(pact_begin(&p, c, &r, simulator(&s), 7, 0));

  for (unsigned i = 1; i <= edge; i++) {
    Time t = i * 60 * MS;
    Frame f = {.seq = i, .tx = 7, .expected = p.phase, .captured = t};
    assert(sample(&s, &f));
    if (i == edge)
      switch (dim) {
      case 0:
        f.tx++;
        break;

      case 1:
        f.seq++;
        break;
      case 2:
        f.seq--;
        break;

      case 3:
        f.expected = COMMITTED;
        break;
      case 4:
        f.captured++;
        break;

      case 5:
        f.environment = c->invariant.low - 1;
        break;
      case 6:
        if (p.phase == CONFIRM)
          f.effect = c->post.low - 1;
        else
          f.source = c->pre.high + 1;
        break;

      case 7:
        t = p.last + c->watchdog;
        break;
      case 8:
        if (i > 1)
          f.captured = p.captured;
        else
          f.tx = 0;
        break;

      case 9:
        if (i > 1)
          f.destination = c->witness.high + 1;
        else
          f.source = c->pre.low - 1;
        break;
      }

    pact_submit(&p, &f, t);
  }
  assert(p.phase == RECOVER && r.owner == INTERLOCK);
  assert(p.transferred == (edge == c->quorum + 3));
  pact_tick(&p, p.recover_at + c->recovery);
  assert(p.phase == LOCKED && p.reason == ESCALATED);
}

static void boundaries(void) {
  Contract c = cases[0];
  Resource r = {0};
  Plant s = {.c = &cases[0], .fence = 1};
  Pact p;
  c.freshness = 30 * MS;
  c.deadline = 100 * MS;
  assert(pact_begin(&p, &c, &r, simulator(&s), 1, 0));
  Frame f = {
      .tx = 1, .seq = 1, .source = c.pre.low, .environment = c.invariant.high};
  pact_submit(&p, &f, c.freshness - 1);
  assert(p.phase == VERIFY);
  pact_tick(&p, c.freshness);
  assert(p.reason == STALE);
  r = (Resource){0};
  assert(pact_begin(&p, &c, &r, simulator(&s), 1, 0));
  pact_tick(&p, c.deadline);
  assert(p.reason == TIMEOUT);
}

static Time returned;

static Time completed(void) { return returned; }
static void causal_confirmation(void) {
  Contract c = cases[0];
  for (unsigned n = 0; n < 26; n++) {
    unsigned ms = n < 22 ? 390 + n : 411;
    c.actuation_ns = n < 22 ? 11 * MS : 2 * MS;
    returned = n < 22 ? 410 * MS : n == 25 ? 412 * MS : 402 * MS + n - 23;
    Resource r = {0};
    Plant s = {.c = &cases[0], .fence = 1};
    Actuator a = simulator(&s);
    a.clock_now = completed;
    Pact p;
    assert(pact_begin(&p, &c, &r, a, 1, 0));

    for (unsigned i = 1; i <= 6; i++) {
      Time t = i * 80 * MS;
      Frame f = {.seq = i,
                 .expected = p.phase,
                 .tx = 1,
                 .captured = i == 5   ? 350 * MS
                             : i == 6 ? ms * MS
                                      : t};
      assert(sample(&s, &f));
      if (i >= 5)
        f.destination = 90;
      pact_submit(&p, &f, t);
      if (n >= 23 && i == 5)
        break;
    }

    assert(p.transferred);
    if (n >= 23) {
      assert(p.phase == RECOVER && p.reason == ACTION_OVERRUN &&
             p.recover_at == returned && r.owner == INTERLOCK);
      continue;
    }

    assert(ms > 410 ? p.phase == COMMITTED
                    : (p.phase == RECOVER && p.reason == STALE &&
                       r.owner == INTERLOCK));
  }
}

static bool confirmed(void *ctx, uint64_t tx) {
  (void)ctx;
  return tx == 1;
}

static void recovery_boundaries(void) {
  const Contract *c = &cases[0];
  for (int delta = -2; delta <= 1; delta++) {
    Pact p;
    Resource r = {0};
    Plant s = {.c = c, .fence = 1};
    Actuator a = simulator(&s);
    a.clock_now = completed;
    a.safe_feedback = confirmed;
    assert(pact_begin(&p, c, &r, a, 1, 0));
    pact_abort(&p, IO_ERROR, 0);
    returned = c->recovery + delta;
    pact_tick(&p, c->recovery - 1);
    assert(r.busy && r.owner == INTERLOCK);
    assert(p.phase == (delta == -1 ? SAFE : LOCKED));
    assert(p.reason == (delta == -2 ? PROTOCOL :
                        delta == -1 ? COMPENSATED : ESCALATED));
  }
}

int main(void) {
  recovery_boundaries();
  causal_confirmation();
  for (Time delay = 2 * MS; delay <= 2 * MS + 1; ++delay) {
    Resource r = {0};
    Plant s = {.c = &cases[0], .fence = 1};
    Pact p;
    assert(pact_begin(&p, s.c, &r, simulator(&s), 1, 0));
    Frame f = {.seq = 1, .expected = PREPARE, .tx = 1, .captured = 80 * MS};
    assert(sample(&s, &f));
    pact_submit(&p, &f, 80 * MS);
    f = (Frame){
        .seq = 2, .expected = VERIFY, .tx = 1, .captured = 160 * MS - delay};
    assert(sample(&s, &f));
    f.destination = 66;
    pact_submit(&p, &f, 160 * MS);
    assert(delay == 2 * MS ? p.phase == SHARED
                           : (p.phase == RECOVER && p.reason == WITNESS));
  }

  unsigned mutations = 0;
  boundaries();
  for (int i = 0; i < CASES; i++) {
    for (int j = 0; j < FAULTS; j++)
      exercise(i, (Fault)j);

    for (unsigned n = 1; n <= cases[i].quorum + 3; n++)
      for (int d = 0; d < 10; d++) {
        mutate(&cases[i], n, d);
        mutations++;
      }
  }

  printf("PASS %d scenarios x %d paths, %u mutations and timing boundaries, 22 "
         "causal confirmations, 4 action and 4 recovery boundaries\n",
         CASES, FAULTS, mutations);
}
