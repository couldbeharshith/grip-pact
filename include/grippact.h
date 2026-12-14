#ifndef GRIPPACT_H
#define GRIPPACT_H
#include <stdbool.h>
#include <stdint.h>

#define MS 1000000ULL
typedef uint64_t Time; // CLOCK_MONOTONIC nanoseconds, one boot
typedef enum {
  PREPARE,
  VERIFY,
  SHARED,
  CONFIRM,
  COMMITTED,
  RECOVER,
  SAFE,
  LOCKED
} Phase;

typedef enum {
  START,
  ACCEPT,
  TIMEOUT,
  SILENCE,
  IDENTITY,
  ORDER,
  STALE,
  PRECONDITION,
  INVARIANT,
  WITNESS,
  POSTCONDITION,
  IO_ERROR,
  COMPENSATED,
  ESCALATED,
  PROTOCOL,
  ACTION_OVERRUN
} Reason;

typedef enum { SOURCE, BOTH, PENDING, DESTINATION, INTERLOCK } Authority;

typedef struct {
  int low, high;
} Range;

typedef struct {
  const char *name, *resource, *from, *to, *compensation;
  Range pre, invariant, witness, post;
  unsigned quorum;
  Time freshness, watchdog, deadline, recovery;

  // One-sided receiver loss model. Zero step disables projection.
  Time witness_step_ns, actuation_ns;
} Contract;

typedef struct {
  uint64_t tx;
  unsigned seq;
  Time captured;
  int source, environment, destination, effect;
  Phase expected;
} Frame;

typedef enum { RESERVE, ENGAGE, TRANSFER, COMPENSATE } Command;

// One writer per resource. Persist the fence externally across restarts.
typedef struct {
  uint64_t fence;
  Authority owner;
  bool busy;
} Resource;

typedef struct {
  void *ctx;
  bool (*apply)(void *, uint64_t, Command);
  bool (*safe_feedback)(void *, uint64_t);
  Time (*clock_now)(void);
} Actuator;

typedef struct {
  void *ctx;
  bool (*read)(void *, Frame *);
} Sensor;

typedef struct {
  const Contract *contract;
  Resource *resource;
  Actuator actuator;
  uint64_t tx;
  Time start, last, captured, recover_at, now, transfer_at;
  unsigned seq, votes;
  Phase phase;
  Reason reason;
  bool transferred;
} Pact;

bool pact_begin(Pact *, const Contract *, Resource *, Actuator, uint64_t, Time);
bool pact_done(const Pact *);
void pact_tick(Pact *, Time);
void pact_submit(Pact *, const Frame *, Time);
void pact_abort(Pact *, Reason, Time);
#endif
