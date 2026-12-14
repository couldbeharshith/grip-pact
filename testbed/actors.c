// Simulation adapters. Each peer supplies only its own observations. A distinct
// driver polls for authority, accepts a command once and reports completion.
#include "protocol.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <sys/neutrino.h>
#include <time.h>
#include <unistd.h>

// The driver owns the request until publication. A distinct process owns
// effect and feedback. One outstanding command per job, with atomic handoff.
static unsigned endpoint(unsigned j, unsigned op, Instant token, Instant end) {
  Plant *a = &plant[j];
  atomic_store(&a->offered, token);
  atomic_store(&a->expires, end);
  atomic_store(&a->reply, 0);
  atomic_store(&a->request, op);
  Instant limit = now_ns() + 700 * NS;

  while (!atomic_load(&a->reply)) {
    if (now_ns() >= limit)
      return 0;
    sleep_ms(1);
  }

  return atomic_load(&a->reply);
}

int run_endpoint(void) {
  // Private to this process. Exported separately from the broker stream.
  FILE *history = fopen("endpoint.csv", "w");
  if (!history)
    return 74;
  fprintf(history, "sequence,endpoint,job,token,event,at_ns,mask\n");
  unsigned seq = 0;
  Instant feedback_due[MAX_JOBS] = {0};

  while (now_ns() - origin < 17000 * NS) {
    for (unsigned j = 0; j < batch.count; j++) {
      Plant *a = &plant[j];
      unsigned op = atomic_load(&a->request);
      if (!op)
        continue;
      if (op == OFFLINE) {
        fprintf(history, "%u,%d,0,0,end,%llu,0\n", ++seq, getpid(),
                (unsigned long long)(now_ns() - origin));
        return ferror(history) || fclose(history) ? 74 : 0;
      }

      unsigned result;
      if (op == SECURE_MASK) {
        if (!feedback_due[j])
          feedback_due[j] = now_ns() + 18 * NS;
        if (now_ns() < feedback_due[j])
          continue;
        atomic_store(&a->secured_at, now_ns() - origin);
        atomic_store(&a->secured, batch.plan[j].mask);
        result = SECURE_OK;
      } else {
        Instant token = atomic_load(&a->offered);
        Instant end = atomic_load(&a->expires);
        Instant authority = atomic_load(&a->grant_token);

        // This timestamp defines the simulated event. The shared counters
        // publish that event and are not measurements of hardware latency.
        Instant at = now_ns();
        if (atomic_load(&a->secured) || atomic_load(&a->applied))
          result = REVOKED_GRANT;
        else if (at >= end)
          result = EXPIRED_GRANT;
        else if (!token || token != authority || end != atomic_load(&a->grant_end))
          result = REVOKED_GRANT;
        else {
          atomic_store(&a->applied_at, at - origin);
          atomic_store(&a->applied, 1);
          result = APPLIED_OK;
        }

        if (result != APPLIED_OK) {
          atomic_store(&a->rejected_at, at - origin);
          atomic_store(&a->rejection, result);
        }
      }

      Instant recorded = result == APPLIED_OK ? atomic_load(&a->applied_at)
                         : result == SECURE_OK ? atomic_load(&a->secured_at)
                                              : atomic_load(&a->rejected_at);
      const char *name = result == APPLIED_OK ? "applied"
                         : result == SECURE_OK ? "secured"
                         : result == EXPIRED_GRANT ? "expired" : "revoked";
      fprintf(history, "%u,%d,%u,%llu,%s,%llu,%u\n", ++seq, getpid(), j,
              (unsigned long long)atomic_load(&a->offered), name,
              (unsigned long long)recorded, batch.plan[j].mask);
      atomic_store(&a->request, 0);
      atomic_store(&a->reply, result);
    }

    sleep_ms(1);
  }
  return 73;
}

static int rpc(int fd, Packet *p) {
  uint64_t limit = 500 * NS;
  struct sigevent ev;
  SIGEV_UNBLOCK_INIT(&ev);
  if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, &ev,
                   &limit, NULL) < 0)
    return errno;
  return devctl(fd, GP_CALL, p, sizeof(*p), NULL);
}

int run_actor(unsigned j, unsigned peer) {
  Plan *plan = &batch.plan[j];
  bool driver = peer == plan->count;
  Fault fault = batch.target == j ? batch.fault : NORMAL;
  bool victim = peer == batch.victim;
  int fd = -1;
  unsigned sent = 0;
  Instant held = 0, old_end = 0;
  bool took = false, recovered = false, triggered = false;

  while (now_ns() - origin < 15500 * NS) {
    if (fd < 0)
      fd = open(DEVICE, O_RDWR);
    Packet p = {.job = j, .op = QUERY};
    if (fd < 0 || rpc(fd, &p)) {
      if (fd >= 0)
        close(fd);
      fd = -1;
      sleep_ms(10);
      continue;
    }

    if (p.phase >= DONE)
      return 0;
    if (p.phase == WAIT) {
      sleep_ms(12);
      continue;
    }

    if (!held)
      held = p.token;
    if (held != p.token)
      return 72;
    if (driver) {
      if (p.phase == ARMED && !took) {
        if (fault == LATE) {
          // Stall only the action request. Keep polling for a recovery order.
          triggered = true;
          sleep_ms(3);
          continue;
        }

        p.op = TAKE;
        if (!rpc(fd, &p) && p.phase == SENT) {
          atomic_store(&plant[j].received, now_ns() - origin);
          took = true;
          // Even a successful devctl reply may have stalled in the scheduler.
          if (now_ns() >= p.captured)
            continue;

          // Test preemption after the reply check, before the plant boundary.
          if (fault == STALL_DRIVER)
            inject_delay(j, plan->budget_ms + 10);
          old_end = p.captured;
          unsigned result = endpoint(j, APPLY_ONCE, p.token, old_end);
          if (result == EXPIRED_GRANT || result == REVOKED_GRANT)
            continue;
          if (result != APPLIED_OK)
            return 74;

          // A simulated device may apply a command but lose its reply.
          if (fault == SLOW_ACK)
            inject_delay(j, plan->budget_ms + 30);
          p.op = APPLIED;
          p.captured = now_ns();
          rpc(fd, &p);
        }
      } else if (p.phase == RECOVER && !recovered && fault != JAMMED) {
        if (fault == LATE && triggered) {
          Packet delayed = p;
          delayed.op = TAKE;
          if (rpc(fd, &delayed) != EBUSY)
            return 75;
          triggered = false;
        }

        if (endpoint(j, SECURE_MASK, p.token, 0) != SECURE_OK)
          return 74;
        if (fault == SLOW_ACK && old_end &&
            endpoint(j, APPLY_ONCE, p.token, old_end) != REVOKED_GRANT)
          return 75;
        p.op = SECURED;
        p.value = plan->mask;
        p.captured = now_ns();
        recovered = rpc(fd, &p) == 0;
      }

      sleep_ms(3);
      continue;
    }
    if (p.phase == RECOVER)
      return 0;
    if ((p.phase != PREPARE && p.phase != CONFIRM && p.phase != GUARDED) ||
        p.round == sent) {
      sleep_ms(6);
      continue;
    }

    sleep_ms(20 + peer * 3);
    Rule *r = &plan->peers[peer];
    if (victim && p.phase == CONFIRM && fault == DROP_AFTER)
      return 33;
    if (victim && p.phase == PREPARE && fault == FREEZE)
      for (;;)
        pause();
    p.op = REPORT;
    p.captured = now_ns();
    p.value = p.phase == PREPARE
                  ? r->before
                  : (atomic_load(&plant[j].applied) == 1 ? r->after : 0);
    if (victim) {
      if (p.phase == PREPARE) {
        if (fault == STALE_DATA)
          p.captured -= plan->lease_ms * NS;
        if (fault == REFUSE || fault == JAMMED || fault == KILL_RECOVERY)
          p.value = 0;
        if (fault == WRONG_FENCE)
          p.token--;
      }

      if (p.phase == CONFIRM && fault == BAD_EFFECT)
        p.value = 0;
      if (p.phase == GUARDED && fault == POST_FAIL)
        p.value = 0;
    }

    Packet copy = p;
    int rc = rpc(fd, &p);
    if (!rc) {
      sent = copy.round;
      if (victim && fault == DUPLICATE && !triggered) {
        triggered = true;
        rpc(fd, &copy);
      }
    }
  }

  return 73;
}
