#ifndef SCENARIOS_H
#define SCENARIOS_H
#include "grippact.h"
#define CASES 4
extern const Contract cases[CASES];

typedef enum {
  CLEAN,
  OLD,
  REPLAY,
  CROSS,
  SLIP,
  HAZARD,
  CRASH,
  UNCERTAIN,
  JAM,
  WRITE_FAIL,
  STALL,
  LOST_CONFIRM,
  DECAY,
  FAULTS
} Fault;

extern const char *const faults[FAULTS];

typedef struct {
  const Contract *c;
  Fault fault;
  uint64_t fence;
  unsigned commands, checks;
  unsigned requested, observed; // simulated safety output and feedback lines
  Command latest;
} Plant;

Actuator simulator(Plant *);
bool sample(void *, Frame *);
#endif
