// QNX SDP 8.0, native local IPC only.
#include "scenarios.h"
#include <errno.h>
#include <inttypes.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { TICK = _PULSE_CODE_MINAVAIL, CAPACITY = 64 };

typedef struct {
  Time at;
  Frame input;
  Phase phase;
  Authority owner;
  Reason reason;
  unsigned votes, commands, requested, observed;
  int op;
  bool transfer;
} Entry;

static Entry logbook[CAPACITY];
static unsigned count, ticks;
static Time largest_gap, previous_tick;

static Time stamp(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts))
    abort();
  return (Time)ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}

static void record(const Pact *p, const Plant *s, const Frame *input) {
  if (count >= CAPACITY)
    abort();
  Entry *e = &logbook[count++];
  *e = (Entry){.at = p->now,
               .phase = p->phase,
               .owner = p->resource->owner,
               .reason = p->reason,
               .votes = p->votes,
               .requested = s->requested,
               .observed = s->observed,
               .commands = s->commands,
               .op = s->commands ? (int)s->latest : -1,
               .transfer = p->transferred};
  if (input)
    e->input = *input;
}

static void emit(const Pact *p, Fault fault) {
  static const char *const states[] = {"prepare", "verify",    "shared",
                                       "confirm", "committed", "recover",
                                       "safe",    "locked"};
  static const char *const reasons[] = {
      "start",         "accept", "timeout",      "silence",   "identity",
      "order",         "stale",  "precondition", "invariant", "witness",
      "postcondition", "io",     "compensated",  "escalated", "protocol",
      "action_overrun"};
  static const char *const owners[] = {"source", "both", "pending",
                                       "destination", "interlock"};
  static const char *const ops[] = {"reserve", "engage", "transfer",
                                    "compensate"};
  const Contract *c = p->contract;
  struct sched_param actual = {0};
  if (sched_getparam(0, &actual) < 0)
    abort();
  printf("{\"pulse_count\":%u,\"max_gap_ns\":%" PRIu64 ",\"fifo_priority\":%d,",
         ticks, largest_gap, actual.sched_priority);
  printf("\"scenario\":\"%s\",\"fault\":\"%s\",\"tx\":\"%" PRIu64
         "\",\"quorum\":%u,\"fresh_ms\":%u,\"watch_ms\":%u,\"limit_ms\":%u,"
         "\"recovery_ms\":%u,\"events\":[",
         c->name, faults[fault], p->tx, c->quorum,
         (unsigned)(c->freshness / MS), (unsigned)(c->watchdog / MS),
         (unsigned)(c->deadline / MS), (unsigned)(c->recovery / MS));
  unsigned prior = 0;

  for (unsigned i = 0; i < count; i++) {
    const Entry *e = &logbook[i];
    const Frame *f = &e->input;
    printf("%s{\"ns\":%" PRIu64
           ",\"state\":\"%s\",\"owner\":\"%s\",\"reason\":\"%s\",\"votes\":%u,"
           "\"attempted\":%s,\"action\":\"%s\"",
           i ? "," : "", e->at - p->start, states[e->phase], owners[e->owner],
           reasons[e->reason], e->votes, e->transfer ? "true" : "false",
           e->commands == prior ? "" : ops[e->op]);
    printf(",\"requested\":%u,\"observed\":%u", e->requested, e->observed);
    prior = e->commands;
    if (f->seq)
      printf(",\"input\":{\"tx\":\"%" PRIu64
             "\",\"seq\":%u,\"phase\":%d,\"age_ns\":%" PRId64
             ",\"values\":[%d,%d,%d,%d]}",
             f->tx, f->seq, (int)f->expected,
             (int64_t)e->at - (int64_t)f->captured, f->source, f->environment,
             f->destination, f->effect);
    putchar('}');
  }

  puts("]}");
}

// Coordinator owns the sensor schedule. Never ask for a transition beyond
// the last synchronous grant. The supervisor independently checks every gate.
static int coordinate(int chid, pid_t parent, Plant *s, uint64_t id) {
  int coid = ConnectAttach(0, parent, chid, _NTO_SIDE_CHANNEL, 0);
  if (coid < 0) {
    perror("ConnectAttach");
    return 2;
  }

  Sensor sensor = {s, sample};
  Phase phase = PREPARE;
  for (unsigned seq = 1; seq <= s->c->quorum + 3; seq++) {
    struct timespec interval = {0, 80000000};
    while (nanosleep(&interval, &interval) < 0)
      if (errno != EINTR)
        return 2;
    Frame request = {
        .tx = id, .seq = seq, .captured = stamp(), .expected = phase};
    if (s->fault == STALL && seq == 4)
      for (;;)
        pause();
    if (!sensor.read(sensor.ctx, &request))
      return 3;
    uint64_t budget = s->c->watchdog;
    struct sigevent timeout;
    SIGEV_UNBLOCK_INIT(&timeout);
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     &timeout, &budget, NULL) < 0)
      return 2;
    Phase grant = LOCKED;
    if (MsgSend(coid, &request, sizeof request, &grant, sizeof grant) < 0)
      return 2;
    if (grant == RECOVER || grant == LOCKED || grant == SAFE)
      return 0;
    Phase next = seq == 1                  ? VERIFY
                 : seq < s->c->quorum + 2  ? SHARED
                 : seq == s->c->quorum + 2 ? CONFIRM
                                           : COMMITTED;
    if (grant != next)
      return 2;
    phase = grant;
  }

  return 0;
}

static int supervise(int chid, pid_t child, Pact *p, Plant *s) {
  union {
    struct _pulse pulse;
    Frame frame;
  } msg;
  record(p, s, NULL);

  while (!pact_done(p)) {
    struct _msg_info info;
    rcvid_t rc = MsgReceive(chid, &msg, sizeof msg, &info);
    if (rc < 0) {
      if (errno == EINTR)
        continue;
      perror("MsgReceive");
      pact_abort(p, IO_ERROR, stamp());
      record(p, s, NULL);
      return 2;
    }

    if (rc == 0) {
      if (msg.pulse.code != TICK)
        continue;
      Phase before = p->phase;
      Time tick = stamp();
      if (tick - previous_tick > largest_gap)
        largest_gap = tick - previous_tick;
      previous_tick = tick;
      ++ticks;
      pact_tick(p, tick);
      if (p->phase != before)
        record(p, s, NULL);
      continue;
    }

    if (info.pid != child || info.srcmsglen != sizeof(Frame)) {
      MsgError(rc, EINVAL);
      continue;
    }
    if (p->phase != RECOVER) {
      pact_submit(p, &msg.frame, stamp());
      record(p, s, &msg.frame);
    }

    if (MsgReply(rc, 0, &p->phase, sizeof p->phase) < 0 && !pact_done(p) &&
        p->phase != RECOVER) {
      pact_abort(p, IO_ERROR, stamp());
      record(p, s, NULL);
    }
  }

  return 0;
}

int main(int argc, char **argv) {
  int i = 0, j = 0;
  if (argc == 3) {
    while (i < CASES && strcmp(cases[i].name, argv[1]))
      i++;

    while (j < FAULTS && strcmp(faults[j], argv[2]))
      j++;
  }
  if (argc != 3 || i == CASES || j == FAULTS) {
    fprintf(stderr, "usage: grippact wafer|lift|aisle|sample "
                    "clean|stale|replay|foreign|slip|hazard|crash|post|jam|"
                    "write|stall|lost|decay\n");
    return 2;
  }

  int chid = ChannelCreate(_NTO_CHF_FIXED_PRIORITY);
  if (chid < 0) {
    perror("ChannelCreate");
    return 2;
  }

  int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
  if (coid < 0) {
    perror("timer connection");
    return 2;
  }

  struct sigevent event;
  SIGEV_PULSE_INIT(&event, coid, SIGEV_PULSE_PRIO_INHERIT, TICK, 0);
  timer_t timer;
  struct itimerspec rate = {{0, 10000000}, {0, 10000000}};
  if (timer_create(CLOCK_MONOTONIC, &event, &timer) ||
      timer_settime(timer, 0, &rate, NULL)) {
    perror("watchdog");
    return 2;
  }

  Resource resource = {0};
  Pact pact;
  Time start = stamp();
  Plant plant = {.c = &cases[i], .fault = (Fault)j, .fence = start};
  Actuator actuator = simulator(&plant);
  actuator.clock_now = stamp;
  if (!pact_begin(&pact, plant.c, &resource, actuator, start, start))
    return 2;
  pid_t parent = getpid(), child = fork();
  if (child < 0) {
    perror("fork");
    return 2;
  }

  if (child == 0)
    _exit(coordinate(chid, parent, &plant, start));
  struct sched_param priority = {.sched_priority = 15};
  if (sched_setscheduler(0, SCHED_FIFO, &priority) < 0) {
    perror("SCHED_FIFO");
    kill(child, SIGKILL);
    return 2;
  }

  previous_tick = start;
  int result = supervise(chid, child, &pact, &plant);
  timer_delete(timer);
  ConnectDetach(coid);
  ChannelDestroy(chid);
  emit(&pact, (Fault)j);
  fflush(stdout);
  int status;
  Time until = stamp() + 100 * MS;

  for (;;) {
    pid_t got = waitpid(child, &status, WNOHANG);
    if (got == child) {
      if (j == STALL ? (!WIFSIGNALED(status) || WTERMSIG(status) != SIGKILL)
                     : (!WIFEXITED(status) ||
                        WEXITSTATUS(status) !=
                            ((j == CRASH || j == LOST_CONFIRM) ? 3 : 0)))
        result = 2;
      break;
    }

    if (got < 0 && errno != EINTR)
      return 2;
    if (stamp() >= until) {
      kill(child, SIGKILL);
      return 2;
    }

    if (j == STALL)
      kill(child, SIGKILL);
    nanosleep(&(struct timespec){0, 1000000}, NULL);
  }
  return result;
}
