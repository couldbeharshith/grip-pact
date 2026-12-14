#ifndef GP_PROTOCOL_H
#define GP_PROTOCOL_H
#include <devctl.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/types.h>

#define DEVICE "/dev/grippact"
#define MAX_JOBS 6
#define MAX_PEERS 5
#define NS 1000000ULL
typedef uint64_t Instant;

typedef enum {
  WAIT,
  PREPARE,
  ARMED,
  SENT,
  CONFIRM,
  GUARDED,
  RECOVER,
  DONE,
  SAFE,
  LOCKED,
  DENIED
} Phase;

typedef enum {
  NORMAL,
  REFUSE,
  STALE_DATA,
  DUPLICATE,
  FREEZE,
  DROP_AFTER,
  POST_FAIL,
  JAMMED,
  LATE,
  KILL_BROKER,
  WRONG_FENCE,
  BAD_EFFECT,
  SLOW_ACK,
  STALL_SYNC,
  STALL_DRIVER,
  KILL_ARMED,
  KILL_RECOVERY,
  WORKER_STALL,
  WORKER_CLEAN,
  KILL_BEFORE_WRITE,
  KILL_PENDING,
  KILL_WORKER_ARMED,
  KILL_WORKER_RECOVER
} Fault;

typedef struct {
  unsigned before, after, minimum, maximum, post_minimum, loss_per_second,
      weight, error;
} Rule;

typedef struct {
  unsigned mask, count, rounds, lease_ms, monitor_ms, budget_ms, capacity,
      recovery_ms;
  Rule peers[MAX_PEERS];
} Plan;

typedef struct {
  unsigned count, fault, target, victim;
  Plan plan[MAX_JOBS];
} Batch;

typedef enum { QUERY, REPORT, TAKE, APPLIED, SECURED } Operation;

typedef struct {
  Instant token, captured;
  unsigned job, op, phase, round, value;
} Packet;

#define GP_CALL __DIOTF(_DCMD_MISC, 0x76, Packet)

typedef struct {
  Phase state;
  Instant since, token, epoch, applied, checked, decision;
  unsigned round, seen;
  Instant captured[MAX_PEERS];
  unsigned value[MAX_PEERS];
} Slot;

extern Batch batch;

typedef struct {
  atomic_uint applied, secured;
  _Atomic Instant applied_at, stall_begin, stall_end;
  atomic_uint injection, request, reply;
  _Atomic Instant received, grant_token, grant_end, offered, expires, secured_at, rejected_at;
  atomic_uint rejection;
} Plant;

enum { APPLY_ONCE = 1, SECURE_MASK, OFFLINE };
enum { APPLIED_OK = 1, EXPIRED_GRANT, REVOKED_GRANT, SECURE_OK };
extern Plant *plant;

int run_endpoint(void);
extern pid_t actors[MAX_JOBS][MAX_PEERS + 1];
extern Instant origin;

Instant now_ns(void);
void sleep_ms(unsigned);
void inject_delay(unsigned job, unsigned ms);
int run_service(bool restart);
int run_actor(unsigned job, unsigned peer);
unsigned projected(unsigned value, unsigned rate, Instant age, unsigned error);
void reserve(const Batch *, Phase *);
int explore(void);
#endif
