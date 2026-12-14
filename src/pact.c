#include "grippact.h"

static bool inside(Range r, int value) {
  return value >= r.low && value <= r.high;
}

static bool valid(Range r) { return r.low <= r.high; }

// A current reading may still expire while a physical command is in flight.
// Compare ceil((age + command budget) / step) with remaining headroom.
// Use division to avoid overflowing the product of headroom and step.
static bool supports(const Contract *c, int value, Time age) {
  if (!inside(c->witness, value))
    return false;
  if (!c->witness_step_ns)
    return true;
  if (age > UINT64_MAX - c->actuation_ns)
    return false;
  Time horizon = age + c->actuation_ns;
  Time loss =
      horizon / c->witness_step_ns + (horizon % c->witness_step_ns != 0);
  return loss <= (uint64_t)((int64_t)value - c->witness.low);
}

bool pact_begin(Pact *p, const Contract *c, Resource *r, Actuator a,
                uint64_t id, Time now) {
  if (!p || !c || !r || !a.apply || !a.safe_feedback || r->busy ||
      r->owner != SOURCE || id <= r->fence || !c->quorum || !c->freshness ||
      !c->watchdog || !c->deadline || !c->recovery || !valid(c->pre) ||
      (c->actuation_ns && !c->witness_step_ns) || !valid(c->invariant) ||
      !valid(c->witness) || !valid(c->post))
    return false;
  r->busy = true;
  r->fence = id;
  *p = (Pact){.contract = c,
              .resource = r,
              .actuator = a,
              .tx = id,
              .start = now,
              .last = now,
              .now = now};
  return true;
}

bool pact_done(const Pact *p) {
  return p->phase == COMMITTED || p->phase == SAFE || p->phase == LOCKED;
}

static bool issue(Pact *p, Command cmd) {
  return p->actuator.apply(p->actuator.ctx, p->tx, cmd);
}

void pact_abort(Pact *p, Reason reason, Time now) {
  if (pact_done(p) || p->phase == RECOVER)
    return;
  p->now = p->recover_at = now;
  p->phase = RECOVER;
  p->reason = reason;
  p->resource->owner = INTERLOCK;
  if (!issue(p, COMPENSATE)) {
    p->phase = LOCKED;
    p->reason = IO_ERROR;
  }
}

void pact_tick(Pact *p, Time now) {
  if (pact_done(p))
    return;
  const Contract *c = p->contract;
  if (now < p->now) {
    if (p->phase == RECOVER) {
      p->phase = LOCKED;
      p->reason = PROTOCOL;
    } else {
      pact_abort(p, PROTOCOL, p->now);
    }

    return;
  }
  p->now = now;
  if (p->phase == RECOVER) {
    if (now - p->recover_at >= c->recovery) {
      p->phase = LOCKED;
      p->reason = ESCALATED;
    } else {
      bool confirmed = p->actuator.safe_feedback(p->actuator.ctx, p->tx);
      Time end = p->actuator.clock_now ? p->actuator.clock_now() : now;
      if (end < now) {
        p->phase = LOCKED;
        p->reason = PROTOCOL;
        return;
      }

      p->now = end;
      if (end - p->recover_at >= c->recovery) {
        p->phase = LOCKED;
        p->reason = ESCALATED;
      } else if (confirmed) {
        p->phase = SAFE;
        p->reason = COMPENSATED;
      }
    }

    return;
  }
  if (now - p->start >= c->deadline)
    pact_abort(p, TIMEOUT, now);
  else if (now - p->last >= c->watchdog)
    pact_abort(p, SILENCE, now);
  else if (p->seq && now - p->captured >= c->freshness)
    pact_abort(p, STALE, now);
}

void pact_submit(Pact *p, const Frame *f, Time now) {
  pact_tick(p, now);
  if (pact_done(p) || p->phase == RECOVER)
    return;
  const Contract *c = p->contract;
  Reason error = ACCEPT;
  if (!f || f->tx != p->tx)
    error = IDENTITY;
  else if (f->seq <= p->seq || f->seq - p->seq != 1 || f->expected != p->phase)
    error = ORDER;
  else if (f->captured < p->start || f->captured > now ||
           now - f->captured >= c->freshness ||
           (p->phase == CONFIRM && f->captured <= p->transfer_at) ||
           (p->seq && f->captured <= p->captured))
    error = STALE;
  else if (!inside(c->invariant, f->environment))
    error = INVARIANT;
  else if (p->phase != CONFIRM && !inside(c->pre, f->source))
    error = PRECONDITION;
  else if (p->phase != PREPARE &&
           !supports(c, f->destination, now - f->captured))
    error = WITNESS;
  else if (p->phase == CONFIRM && !inside(c->post, f->effect))
    error = POSTCONDITION;
  if (error != ACCEPT) {
    pact_abort(p, error, now);
    return;
  }

  p->last = now;
  p->captured = f->captured;
  p->seq = f->seq;
  p->reason = ACCEPT;
  switch (p->phase) {
  case PREPARE:
    if (!issue(p, RESERVE))
      goto failed;
    p->phase = VERIFY;
    break;

  case VERIFY:
    if (!issue(p, ENGAGE))
      goto failed;
    p->resource->owner = BOTH;
    p->phase = SHARED;
    break;

  case SHARED:
    if (++p->votes >= c->quorum) {
      // A failed write can still have moved the mechanism.
      p->transferred = true;
      p->resource->owner = PENDING;
      if (!issue(p, TRANSFER))
        goto failed;
      p->transfer_at = p->actuator.clock_now ? p->actuator.clock_now() : now;
      if (p->transfer_at < now) {
        pact_abort(p, PROTOCOL, now);
        return;
      }

      if (c->actuation_ns && p->transfer_at - now >= c->actuation_ns) {
        pact_abort(p, ACTION_OVERRUN, p->transfer_at);
        return;
      }
      p->phase = CONFIRM;
      pact_tick(p, p->transfer_at);
    }

    break;
  case CONFIRM:
    p->phase = COMMITTED;
    p->resource->owner = DESTINATION;
    p->resource->busy = false;
    break;

  default:
    pact_abort(p, PROTOCOL, now);
  }
  return;
failed:
  pact_abort(p, IO_ERROR, now);
}
