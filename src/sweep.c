// Deterministic counterfactual experiment. Times are logical milliseconds.
// Vacuum is represented in quarter-kPa units. One unit is lost per ms.
#include "scenarios.h"
#include <assert.h>
#include <stdio.h>

static int vacuum(int t, int leak) {
  int v = 320 - (t > leak ? t - leak : 0);
  return v > 0 ? v : 0;
}

// Sensor lag affects the final transfer observation. The bounded-rate
// adapter supplies a conservative lower bound at decision time.
static bool release(int leak, int lag, bool guard) {
  Plant s = {.c = &cases[0], .fence = 1};
  Resource r = {0};
  Pact p;
  Contract c = *s.c;
  c.witness = (Range){260, 360}; // quarter kPa
  c.witness_step_ns = guard ? MS : 0;
  c.actuation_ns = 0; // instantaneous release in the grid model
  assert(pact_begin(&p, &c, &r, simulator(&s), 1, 0));

  for (int i = 1; i <= 5 && p.phase != RECOVER; ++i) {
    int t = i * 80, age = i == 5 ? lag : 0;
    Frame f = {
        .seq = i, .expected = p.phase, .tx = 1, .captured = (t - age) * MS};
    assert(sample(&s, &f));
    f.destination = vacuum(t - age, leak);
    pact_submit(&p, &f, t * MS);
  }

  return p.transferred;
}

int main(void) {
  // For each delay, store the first leak onset that permits release.
  // Check monotonicity before compressing the exhaustive grid.
  printf("{\"first_leak\":161,\"last_leak\":480,\"release_ms\":400,\"rows\":[");
  for (int lag = 0; lag < 80; ++lag) {
    int first[] = {481, 481, 481};

    for (int leak = 161; leak <= 480; ++leak) {
      bool go[] = {vacuum(160, leak) >= 260, release(leak, lag, false),
                   release(leak, lag, true)};
      for (int k = 0; k < 3; k++) {
        if (go[k] && first[k] == 481)
          first[k] = leak;
        assert(go[k] == (leak >= first[k]));
      }

      assert(!go[2] || (go[1] && vacuum(400, leak) >= 260));
    }
    printf("%s[%d,%d,%d]", lag ? "," : "", first[0], first[1], first[2]);
  }
  puts("]}");
}
