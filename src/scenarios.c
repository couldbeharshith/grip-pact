#include "scenarios.h"
#define LIMITS(n) n, 320 * MS, 240 * MS, 1800 * MS, 300 * MS

// Each row binds four independent measurement channels, in the order documented
// in docs/SDK.md.
const Contract cases[CASES] = {{"wafer",
                                "W17",
                                "gripper A",
                                "vacuum B",
                                "clamp cradle",
                                {18, 30},
                                {0, 3},
                                {65, 90},
                                {0, 2},
                                LIMITS(3),
                                4 * MS,
                                2 * MS},
                               {"lift",
                                "P42",
                                "hoist",
                                "carrier pair",
                                "lower to stands",
                                {90, 110},
                                {-2, 2},
                                {45, 55},
                                {98, 102},
                                LIMITS(4),
                                0,
                                0},
                               {"aisle",
                                "Z09",
                                "rover A",
                                "rover B",
                                "brake both",
                                {1, 1},
                                {0, 0},
                                {120, 500},
                                {1, 1},
                                LIMITS(2),
                                0,
                                0},
                               {"sample",
                                "V03",
                                "rack",
                                "cold pod",
                                "seal quarantine",
                                {1, 1},
                                {20, 80},
                                {8, 14},
                                {1, 1},
                                LIMITS(3),
                                0,
                                0}};
const char *const faults[FAULTS] = {
    "clean", "stale", "replay", "foreign", "slip", "hazard", "crash",
    "post",  "jam",   "write",  "stall",   "lost", "decay"};

// Per-plant line assignments for the simulated emergency actuator bank.
enum {
  CLAMP = 1,
  STAND_L = 2,
  STAND_R = 4,
  BRAKE_A = 8,
  BRAKE_B = 16,
  LID = 32,
  ISOLATE = 64
};

static const unsigned safe_lines[CASES] = {CLAMP, STAND_L | STAND_R,
                                           BRAKE_A | BRAKE_B, LID | ISOLATE};

static bool apply(void *ctx, uint64_t id, Command op) {
  Plant *s = ctx;
  if (id != s->fence)
    return false;
  if (op == COMPENSATE) {
    for (int i = 0; i < CASES; i++)
      if (s->c == &cases[i])
        s->requested = safe_lines[i];
    if (!s->requested)
      return false;
  }

  s->commands++;
  s->latest = op;
  return !(op == TRANSFER && s->fault == WRITE_FAIL);
}

static bool feedback(void *ctx, uint64_t id) {
  Plant *s = ctx;
  if (id != s->fence || s->latest != COMPENSATE || !s->requested)
    return false;
  // Model one poll of transport latency, then one feedback line per poll.
  unsigned pending = s->requested & ~s->observed;
  if (++s->checks > 1 && pending && s->fault != JAM)
    s->observed |= pending & (0u - pending);
  return s->observed == s->requested;
}

Actuator simulator(Plant *s) { return (Actuator){s, apply, feedback, 0}; }
static int middle(Range r) { return (r.low + r.high) / 2; }
bool sample(void *ctx, Frame *f) {
  Plant *s = ctx;
  const Contract *c = s->c;
  f->source = middle(c->pre);
  f->environment = middle(c->invariant);
  f->destination = f->expected == PREPARE ? 0 : middle(c->witness);
  f->effect = f->expected == CONFIRM ? middle(c->post) : 0;
  if (s->fault == LOST_CONFIRM && f->expected == CONFIRM)
    return false;
  if (f->seq == 4)
    switch (s->fault) {
    case DECAY:
      // Only wafer has a calibrated decay assumption in this fixture.
      f->destination = c->witness.low + (c->witness_step_ns ? 1 : -1);
      f->captured -= 20 * MS;
      break;

    case OLD:
      f->captured = 0;
      break;
    case REPLAY:
      f->seq--;
      break;

    case CROSS:
      f->tx--;
      break;
    case SLIP:
    case JAM:
      f->destination = c->witness.low - 1;
      break;

    case HAZARD:
      f->environment = c->invariant.high + 1;
      break;
    case STALL:
    case CRASH:
      return false;

    default:
      break;
    }
  if (f->expected == CONFIRM && s->fault == UNCERTAIN)
    f->effect = c->post.high + 1;
  return true;
}
