// Offline signal replay on QNX. Use the same projection as /dev/grippact.
#include "protocol.h"
#include <inttypes.h>
#include <stdio.h>

enum { MAX_POINTS = 20000, LIMIT = 200 };
static Instant t[MAX_POINTS];
static int v[MAX_POINTS];

int main(void) {
  unsigned cases;
  if (scanf("%u", &cases) != 1 || !cases || cases > 100)
    return 64;
  for (unsigned c = 0; c < cases; c++) {
    unsigned n, fitted;
    if (scanf("%u%u", &n, &fitted) != 2 || n > MAX_POINTS || fitted > 1000)
      return 64;

    for (unsigned i = 0; i < n; i++)
      if (scanf("%" SCNu64 "%d", &t[i], &v[i]) != 2 ||
          (i && t[i] <= t[i-1]) || v[i] < -100000 || v[i] > 100000)
        return 64;
    unsigned rates[] = {0, 10, 100, fitted};

    for (unsigned r = 0; r < 4; r++) {
      unsigned windows = 0, grants = 0, misses = 0, crossings = 0, withheld = 0;
      for (unsigned i = 0, k = 0; i < n; i++) {
        if (k < i)
          k = i;

        while (k < n && t[k] - t[i] < 40 * NS)
          k++;
        if (k == n)
          break;
        windows++;
        if (v[i] < LIMIT)
          continue;
        if (t[k] - t[i] > 500 * NS)
          return 65;
        int floor = (int)projected((unsigned)v[i], 10 * rates[r], t[k] - t[i], 0);
        misses += floor > v[k];
        if (floor >= LIMIT) {
          grants++;
          crossings += v[k] < LIMIT;
        } else
          withheld += v[k] >= LIMIT;
      }

      printf("%u %u %u %u %u %u %u\n", c, rates[r], windows, grants,
             misses, crossings, withheld);
    }
  }
  return 0;
}
