// The broker and bounded exploration both call these two pure functions.
#include "protocol.h"

unsigned projected(unsigned value, unsigned rate, Instant age, unsigned error) {
  // The lease and action budget bound age. Round the loss up, then saturate.
  uint64_t loss = (age * rate + 999999999ULL) / 1000000000ULL + error;
  return loss >= value ? 0 : value - (unsigned)loss;
}

void reserve(const Batch *b, Phase *state) {
  unsigned occupied = 0, blocked = 0, older = 0;
  for (unsigned j = 0; j < b->count; j++) {
    Phase phase = state[j];
    if (phase == SAFE || phase == LOCKED || phase == RECOVER)
      blocked |= b->plan[j].mask;
    if (phase > WAIT && phase < DONE)
      occupied |= b->plan[j].mask;
  }

  for (unsigned j = 0; j < b->count; j++)
    if (state[j] == WAIT) {
      unsigned mask = b->plan[j].mask;
      if (mask & blocked)
        state[j] = DENIED;
      else if (mask & (occupied | older))
        older |= mask;
      else {
        occupied |= mask;
        state[j] = PREPARE;
      }
    }
}
