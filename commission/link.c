/* QNX SDK adapter probe. The Windows peer owns the simulated effect. */
#include "grippact.h"
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static Time now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(2);
  return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

static void mark(const char *name) {
  printf("%s %llu\n", name, (unsigned long long)now());
  fflush(stdout);
}

static bool apply(void *ctx, uint64_t tx, Command cmd) {
  (void)ctx;
  if (cmd == TRANSFER) {
    printf("grant %llu %llu\n", (unsigned long long)tx, (unsigned long long)now());
    fflush(stdout);
    if (getchar() != 'A') exit(3);
  }

  return true;
}

static bool feedback(void *ctx, uint64_t tx) {
  (void)ctx; (void)tx;
  return false;
}

int main(void) {
  unsigned long long token;
  if (scanf("%llu", &token)!=1 || getchar()!='\n') return 1;
  for (int i=0;i<8;i++) {
    mark("ping");
    if (getchar()!='P') return 2;
    mark("pong");
  }

  Contract c = {.quorum=1,.witness={0,100},.witness_step_ns=MS,
                .actuation_ns=40*MS,.freshness=500*MS,.deadline=1000*MS,
                .watchdog=500*MS,.recovery=50*MS};
  Pact p;
  Resource r={0};
  Actuator a={NULL,apply,feedback,now};
  if (!pact_begin(&p,&c,&r,a,token,now())) return 3;

  for (unsigned i=1;i<=3;i++) {
    usleep(1000);
    Frame f={.tx=token,.seq=i,.expected=p.phase,.destination=100,.captured=now()};
    pact_submit(&p,&f,now());
  }

  if (!p.transferred || p.reason!=ACTION_OVERRUN || p.phase!=RECOVER) return 4;
  printf("overrun %llu %llu\n",(unsigned long long)p.last,(unsigned long long)p.transfer_at);
  usleep(60000);
  pact_tick(&p,now());
  if (p.phase!=LOCKED || !r.busy || r.owner!=INTERLOCK) return 5;
  mark("locked");
  return 0;
}
