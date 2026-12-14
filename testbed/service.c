// Single writer QNX resource manager. No job waits while holding a partial set.
#include "protocol.h"
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <sys/iofunc.h>

// iofunc supplies the OCB type used by dispatch.
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/resmgr.h>
#include <time.h>
#include <unistd.h>

static Slot slots[MAX_JOBS];
static int journal;
static unsigned serial, pulses, event_index;
static bool restarted;
static Instant last_tick, max_gap;

// The harness stops each service after 16 s (3200 nominal periods).
static Instant callbacks[4096];
static const char *names[] = {"wait",    "prepare", "armed",   "sent",
                              "confirm", "guarded", "recover", "done",
                              "safe",    "locked",  "denied"};

typedef struct {
  uint64_t token;
  uint32_t serial, job, state, mask, plan_hash, checksum;
} Record;

static uint32_t hash_bytes(const void *data, size_t n) {
  const unsigned char *s = data;
  uint32_t h = 2166136261u;
  while (n--)
    h = (h ^ *s++) * 16777619u;
  return h;
}

// Only the broker appends. The immutable ARMED record is already in serial
// order before its worker can synchronize it. An earlier concurrent fsync
// never substitutes for this job's own completion notification.
typedef struct {
  unsigned job;
  atomic_bool ready;
  pthread_t thread;
  bool pending;
} Stage;

static Stage stages[MAX_JOBS];

static void crash(void) {
  // Controlled fault only. Preserve the dying broker's callback history.
  printf("{\"stopped\":%d,\"pulse_ns\":[", getpid());
  for (unsigned i = 0; i <= pulses; i++)
    printf("%s%" PRIu64, i ? "," : "", callbacks[i]);
  puts("]}");
  raise(SIGKILL);
  _exit(76);
}

static void *sync_intent(void *arg) {
  Stage *w = arg;
  unsigned j = w->job;
  if (batch.target == j &&
      (batch.fault == STALL_SYNC || batch.fault == WORKER_STALL ||
       batch.fault == KILL_PENDING || batch.fault == KILL_WORKER_RECOVER))
    inject_delay(j, batch.plan[j].lease_ms + 10);
  if (fsync(journal))
    _exit(74);
  atomic_store(&w->ready, true);
  return NULL;
}

static void persist(unsigned j, Phase phase) {
  Record r = {slots[j].token,
              ++serial,
              j,
              phase,
              batch.plan[j].mask,
              hash_bytes(&batch.plan[j], sizeof(Plan)),
              0};
  r.checksum = hash_bytes(&r, offsetof(Record, checksum));
  if (write(journal, &r, sizeof r) != sizeof r)
    _exit(74);
  if (phase == ARMED) {
    Stage *w = &stages[j];
    w->job = j;
    if (w->pending)
      return;
    sync_intent(w);
  } else if (fsync(journal))
    _exit(74);
}

static void log_event(unsigned j, const char *why, int peer, unsigned value,
                      Instant sample) {
  Slot *s = &slots[j];
  Instant t = now_ns();
  printf("{\"index\":%u,\"us\":%" PRIu64
         ",\"j\":%u,\"state\":\"%s\",\"event\":\"%s\",\"tx\":\"%" PRIu64
         "\",\"round\":%u,\"votes\":%u,\"peer\":%d,\"value\":%u,\"age_us\":"
         "%" PRIu64 ",\"wal\":%u,\"stamp_ns\":%" PRIu64
         ",\"checked_ns\":%" PRIu64 ",\"ack_ns\":%" PRIu64
         ",\"decision_ns\":%" PRIu64 ",\"log_ns\":%" PRIu64 "}\n",
         ++event_index, (uint64_t)((t - origin) / 1000), j, names[s->state], why, s->token,
         s->round, s->seen, peer, value,
         (uint64_t)(sample && t >= sample ? (t - sample) / 1000 : 0), serial,
         (uint64_t)((sample ? sample : s->since) - origin),
         s->checked ? s->checked - origin : (uint64_t)0,
         s->applied ? s->applied - origin : (uint64_t)0,
         s->decision ? s->decision - origin : (uint64_t)0, t - origin);
}

static void change(unsigned j, Phase phase, const char *why) {
  Slot *s = &slots[j];
  // SENT is recorded via the preceding durable ARMED intent. A crash between
  // dispatch and acknowledgment must never make the grant available again.
  if (phase != SENT && !(phase == ARMED && stages[j].pending))
    persist(j, phase);
  s->state = phase;
  if (phase != SENT)
    s->since = now_ns();
  if (phase == PREPARE || phase == CONFIRM || phase == GUARDED) {
    s->seen = 0;
    s->round++;
    s->epoch = s->since;
  }

  if (phase == SENT) {
    atomic_store(&plant[j].grant_end, s->since + batch.plan[j].budget_ms * NS);
    atomic_store(&plant[j].grant_token, s->token);
  } else if (phase == RECOVER || phase >= DONE)
    atomic_store(&plant[j].grant_token, 0);
  log_event(j, why, -1, 0, 0);
  if (!restarted && batch.target == j &&
      ((phase == ARMED && (batch.fault == KILL_ARMED || batch.fault == KILL_WORKER_ARMED)) ||
       (phase == RECOVER && (batch.fault == KILL_RECOVERY || batch.fault == KILL_WORKER_RECOVER)))) {
    log_event(j, phase == ARMED ? "kill_before_dispatch" : "kill_in_recovery",
              -1, 0, 0);
    crash();
  }
}

static void compensate(unsigned j, const char *reason) {
  if (slots[j].state < RECOVER)
    change(j, RECOVER, reason);
}

static void restore(void) {
  Record r;
  ssize_t n;
  while ((n = read(journal, &r, sizeof r)) > 0) {
    if (n != sizeof r ||
        r.checksum != hash_bytes(&r, offsetof(Record, checksum)) ||
        r.serial != serial + 1 || r.job >= batch.count || r.state > DENIED ||
        r.mask != batch.plan[r.job].mask ||
        r.plan_hash != hash_bytes(&batch.plan[r.job], sizeof(Plan)) ||
        (slots[r.job].token && slots[r.job].token != r.token))
      _exit(75);
    slots[r.job].since = origin;
    slots[r.job].state = r.state;
    slots[r.job].token = r.token;
    serial++;
  }

  if (n < 0 || !serial)
    _exit(75);
  for (unsigned j = 0; j < batch.count; j++) {
    Slot *s = &slots[j];
    if (!s->token)
      _exit(75);
    log_event(j, "restore", -1, 0, 0);
    if (s->state == WAIT)
      change(j, DENIED, "restart_cancel");
    else if (s->state < RECOVER)
      compensate(j, "unknown_outcome");
    else if (s->state == RECOVER)
      change(j, LOCKED, "recovery_interrupted");
  }
}

static void schedule(void) {
  Phase state[MAX_JOBS];
  for (unsigned j = 0; j < batch.count; j++)
    state[j] = slots[j].state;
  reserve(&batch, state);

  for (unsigned j = 0; j < batch.count; j++)
    if (state[j] != slots[j].state)
      change(j, state[j], state[j] == DENIED ? "interlocked" : "reserved_all");
}

static const char *gate(unsigned j, Instant t, bool pre) {
  Slot *s = &slots[j];
  Plan *p = &batch.plan[j];
  s->decision = t;
  unsigned capacity = 0;

  for (unsigned i = 0; i < p->count; i++) {
    Rule *r = &p->peers[i];
    if (!s->captured[i] || t < s->captured[i] ||
        t - s->captured[i] >= p->lease_ms * NS)
      return "stale";
    Instant horizon = t - s->captured[i] + (pre ? p->budget_ms * NS : 0);
    unsigned lower =
        projected(s->value[i], r->loss_per_second, horizon, r->error);
    if (lower < (pre ? r->minimum : r->post_minimum) ||
        s->value[i] > r->maximum)
      return "margin";
    capacity += lower * r->weight;
  }

  if (capacity < p->capacity)
    return "capacity";
  s->checked = t;
  return NULL;
}

static void tick(void) {
  for (unsigned j = 0; j < batch.count; j++) {
    Instant t = now_ns();
    Slot *s = &slots[j];
    Plan *p = &batch.plan[j];
    s->decision = t;
    Stage *w = &stages[j];
    if (w->pending && batch.fault == KILL_PENDING && batch.target == j &&
        !restarted && atomic_load(&plant[j].stall_begin) &&
        t - origin >= atomic_load(&plant[j].stall_begin) + 70 * NS) {
      log_event(j, "kill_pending", -1, 0, 0);
      crash();
    }

    if (w->pending && atomic_load(&w->ready)) {
      if (pthread_join(w->thread, NULL))
        _exit(74);
      if (s->state == PREPARE) {
        t = now_ns();
        s->decision = t;
        if (t - s->epoch >= p->lease_ms * NS)
          compensate(j, "silence");
        else {
          const char *reason = gate(j, t, true);
          if (reason)
            compensate(j, reason);
          else
            change(j, ARMED, "intent_synced");
        }

        w->pending = false;
        continue;
      }
      w->pending = false;
    }

    if (s->state == WAIT || s->state >= DONE)
      continue;
    if (s->state == RECOVER) {
      if (t - s->since >= p->recovery_ms * NS)
        change(j, LOCKED, "feedback_timeout");
      continue;
    }

    if (s->state == SENT && t - s->since >= p->budget_ms * NS)
      compensate(j, "actuator_timeout");
    else if (s->state == ARMED) {
      const char *reason = gate(j, t, true);
      if (reason)
        compensate(j, reason);
    } else if (t - s->epoch >= p->lease_ms * NS && s->state != SENT)
      compensate(j, "silence");
    else if (s->state == GUARDED) {
      const char *reason = gate(j, t, false);
      if (reason)
        compensate(j, reason);
    }
  }

  schedule();
}

static void report(unsigned j, unsigned peer, Packet *m) {
  Slot *s = &slots[j];
  Plan *p = &batch.plan[j];
  Rule *r = &p->peers[peer];
  Instant t = now_ns();
  s->decision = t;
  if (t - s->epoch >= p->lease_ms * NS) {
    compensate(j, "silence");
    return;
  }

  if (m->round != s->round || m->phase != s->state ||
      (s->seen & (1u << peer))) {
    compensate(j, "replay");
    return;
  }

  if (m->captured <= s->epoch || m->captured > t ||
      t - m->captured >= p->lease_ms * NS) {
    compensate(j, "stale");
    return;
  }

  s->seen |= 1u << peer;
  s->captured[peer] = m->captured;
  s->value[peer] = m->value;
  log_event(j, "sample", peer, m->value, m->captured);
  bool pre = s->state == PREPARE;
  if (m->value < (pre ? r->minimum : r->post_minimum) ||
      m->value > r->maximum) {
    compensate(j, pre                   ? "vote_no"
                  : s->state == CONFIRM ? "bad_effect"
                                        : "invariant");
    return;
  }

  if (s->seen != (1u << p->count) - 1)
    return;
  t = now_ns();
  if (t - s->epoch >= p->lease_ms * NS) {
    s->decision = t;
    compensate(j, "silence");
    return;
  }

  const char *reason = gate(j, t, pre);
  if (reason) {
    compensate(j, reason);
    return;
  }

  if (pre && s->round >= p->rounds) {
    Stage *w = &stages[j];
    if (batch.fault == KILL_BEFORE_WRITE && batch.target == j && !restarted) {
      log_event(j, "kill_before_write", -1, 0, 0);
      crash();
    }

    if (batch.fault == WORKER_STALL || batch.fault == WORKER_CLEAN ||
        batch.fault >= KILL_PENDING) {
      w->pending = true;
      persist(j, ARMED);
      log_event(j, "sync_pending", -1, 0, 0);
      if (pthread_create(&w->thread, NULL, sync_intent, w))
        _exit(74);
    } else
      change(j, ARMED, "intent_synced");
  } else if (s->state == CONFIRM)
    change(j, GUARDED, "effect_confirmed");
  else if (s->state == GUARDED && t - s->since >= p->monitor_ms * NS)
    change(j, DONE, "released_all");
  else {
    s->epoch = t;
    s->round++;
    s->seen = 0;
    log_event(j, pre ? "round_ok" : "monitor_ok", -1, 0, 0);
  }
}

static int transact(pid_t pid, Packet *m) {
  unsigned j = m->job;
  if (j >= batch.count)
    return EINVAL;
  Plan *p = &batch.plan[j];
  Slot *s = &slots[j];
  unsigned peer = 0;

  while (peer <= p->count && actors[j][peer] != pid)
    peer++;
  if (peer > p->count)
    return EPERM;
  bool driver = peer == p->count;
  tick();
  if (m->op != QUERY) {
    if (s->state == WAIT || s->state >= DONE)
      return EBUSY;
    s->decision = now_ns();
    if (m->token != s->token) {
      compensate(j, "wrong_fence");
      return EINVAL;
    }

    if (!driver && m->op == REPORT &&
        (s->state == PREPARE || s->state == CONFIRM || s->state == GUARDED)) {
      report(j, peer, m);
    } else if (driver && m->op == TAKE && s->state == ARMED) {
      // Re-evaluate after durable intent and immediately before the only grant.
      s->since = now_ns();
      const char *reason = gate(j, s->since, true);
      if (reason)
        compensate(j, reason);
      else
        change(j, SENT, "dispatch_once");
    } else if (driver && m->op == APPLIED && s->state == SENT) {
      Instant t = now_ns();
      s->decision = t;
      if (t - s->since >= p->budget_ms * NS || m->captured <= s->since ||
          m->captured > t)
        compensate(j, "actuator_timeout");
      else {
        if (batch.fault == KILL_BROKER && batch.target == j && !restarted) {
          log_event(j, "kill_before_proof", peer, 0, 0);
          crash();
        }

        s->applied = t;
        change(j, CONFIRM, "await_effect");
      }
    } else if (driver && m->op == SECURED && s->state == RECOVER &&
               m->value == p->mask &&
               atomic_load(&plant[j].secured) == p->mask &&
               m->captured > s->since && m->captured <= now_ns()) {
      s->decision = now_ns();
      if (s->decision - s->since >= p->recovery_ms * NS)
        change(j, LOCKED, "feedback_timeout");
      else
        change(j, SAFE, "compensated");
    } else
      return EBUSY;
  }

  *m =
      (Packet){.job = j,
               .phase = s->state,
               .round = s->round,
               .token = s->token,
               .captured = s->state == SENT ? s->since + p->budget_ms * NS : 0};
  return 0;
}

static int control(resmgr_context_t *ctp, io_devctl_t *msg, iofunc_ocb_t *ocb) {
  int rc = iofunc_devctl_default(ctp, msg, ocb);
  if (rc != _RESMGR_DEFAULT)
    return rc;
  if (msg->i.dcmd != GP_CALL)
    return ENOTTY;
  if (msg->i.nbytes != sizeof(Packet) ||
      ctp->size < sizeof(msg->i) + sizeof(Packet))
    return EINVAL;
  Packet q;
  memcpy(&q, _DEVCTL_DATA(msg->i), sizeof q);
  rc = transact(ctp->info.pid, &q);
  if (rc)
    return rc;
  memset(&msg->o, 0, sizeof msg->o);
  msg->o.nbytes = sizeof q;
  memcpy(_DEVCTL_DATA(msg->o), &q, sizeof q);
  return _RESMGR_PTR(ctp, &msg->o, sizeof msg->o + sizeof q);
}

static int pulse(message_context_t *ctx, int code, unsigned flags, void *arg) {
  (void)ctx;
  (void)code;
  (void)flags;
  (void)arg;
  Instant t = now_ns();
  if (t - last_tick > max_gap)
    max_gap = t - last_tick;
  last_tick = t;
  if (pulses + 1 >= sizeof callbacks / sizeof callbacks[0])
    _exit(70);
  callbacks[++pulses] = t - origin;
  tick();
  return 0;
}

int run_service(bool restart) {
  restarted = restart;
  dispatch_t *d = dispatch_create();
  resmgr_connect_funcs_t connect;
  resmgr_io_funcs_t io;
  iofunc_attr_t attr;
  if (!d)
    return 70;
  iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect, _RESMGR_IO_NFUNCS, &io);
  io.devctl = control;
  iofunc_attr_init(&attr, S_IFCHR | 0600, NULL, NULL);
  resmgr_attr_t options = {.nparts_max = 1, .msg_max_size = 2048};
  if (resmgr_attach(d, &options, DEVICE, _FTYPE_ANY, _RESMGR_FLAG_OPAQUE,
                    &connect, &io, &attr) < 0) {
    perror("attach " DEVICE);
    return 70;
  }

  int code = pulse_attach(d, MSG_FLAG_ALLOC_PULSE, 0, pulse, NULL);
  int coid = message_connect(d, MSG_FLAG_SIDE_CHANNEL);
  dispatch_context_t *ctx = dispatch_context_alloc(d);
  if (code < 0 || coid < 0 || !ctx)
    return 70;
  if (sched_setscheduler(0, SCHED_FIFO,
                         &(struct sched_param){.sched_priority = 15}) < 0)
    return 70;
  journal = open("ledger", O_RDWR | O_APPEND | (restart ? 0 : O_CREAT | O_EXCL),
                 0600);
  if (journal < 0) {
    perror("ledger");
    return 74;
  }

  printf("{\"server\":%d,\"restart\":%s,\"device\":\"" DEVICE
         "\",\"us\":%" PRIu64 "}\n",
         getpid(), restart ? "true" : "false",
         (uint64_t)((now_ns() - origin) / 1000));
  if (restart)
    restore();
  else {
    for (unsigned j = 0; j < batch.count; j++) {
      slots[j].token = origin + j + 1;
      change(j, WAIT, "queued");

      for (unsigned i = 0; i <= batch.plan[j].count; i++)
        printf("{\"actor\":%d,\"j\":%u,\"peer\":%u}\n", actors[j][i], j, i);
    }
  }
  schedule();
  struct sigevent ev;
  SIGEV_PULSE_INIT(&ev, coid, 15, code, 0);
  timer_t timer;
  struct itimerspec cycle = {{0, 5000000}, {0, 5000000}};
  last_tick = now_ns();
  callbacks[0] = last_tick - origin;
  if (timer_create(CLOCK_MONOTONIC, &ev, &timer) ||
      timer_settime(timer, 0, &cycle, NULL))
    return 70;
  printf("{\"timer\":%d,\"armed_ns\":%" PRIu64 "}\n", getpid(), callbacks[0]);
  Instant drain = 0;

  for (;;) {
    unsigned active = 0;
    for (unsigned j = 0; j < batch.count; j++)
      active += slots[j].state < DONE || stages[j].pending;
    if (!active) {
      if (!drain)
        drain = now_ns() + 55 * NS;
      if (now_ns() >= drain)
        break;
    }

    if (!dispatch_block(ctx)) {
      if (errno == EINTR)
        continue;
      return 70;
    }

    dispatch_handler(ctx);
  }
  timer_delete(timer);
  printf("{\"complete\":true,\"ticks\":%u,\"max_gap_us\":%" PRIu64
         ",\"records\":%u,\"pulse_ns\":[",
         pulses, (uint64_t)(max_gap / 1000), serial);

  for (unsigned i = 0; i <= pulses; i++)
    printf("%s%" PRIu64, i ? "," : "", callbacks[i]);
  puts("]}");
  return 0;
}
