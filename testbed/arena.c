// One invocation represents one isolated simulation. The same directory is
// reused on restart. The harness never erases or resets an interlock.
#include "protocol.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

Batch batch;
Plant *plant;
pid_t actors[MAX_JOBS][MAX_PEERS + 1];
Instant origin;

Instant now_ns(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    _exit(70);
  return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

void sleep_ms(unsigned ms) {
  struct timespec t = {ms / 1000, (ms % 1000) * 1000000};
  while (nanosleep(&t, &t) < 0 && errno == EINTR) {
  }
}

void inject_delay(unsigned j, unsigned ms) {
  atomic_store(&plant[j].injection, batch.fault);
  atomic_store(&plant[j].stall_begin, now_ns() - origin);
  sleep_ms(ms);
  atomic_store(&plant[j].stall_end, now_ns() - origin);
}

static unsigned number(unsigned lo, unsigned hi) {
  char input[32], *tail;
  if (scanf("%31s", input) != 1)
    exit(64);
  unsigned long n = strtoul(input, &tail, 10);
  if (*tail || n < lo || n > hi)
    exit(64);
  return (unsigned)n;
}

static void read_plan(void) {
  batch.count = number(1, MAX_JOBS);
  batch.fault = number(0, KILL_WORKER_RECOVER);
  batch.target = number(0, batch.count - 1);
  for (unsigned j = 0; j < batch.count; j++) {
    Plan *p = &batch.plan[j];
    p->mask = number(1, 65535);
    p->count = number(2, MAX_PEERS);
    p->rounds = number(1, 5);
    p->lease_ms = number(80, 500);
    p->monitor_ms = number(80, 1200);
    p->budget_ms = number(5, 100);
    p->capacity = number(0, 500000);
    p->recovery_ms = number(80, 500);

    for (unsigned i = 0; i < p->count; i++) {
      Rule *r = &p->peers[i];
      r->before = number(0, 100000);
      r->after = number(0, 100000);
      r->minimum = number(1, 100000);
      r->maximum = number(r->minimum, 100000);
      r->post_minimum = number(1, r->maximum);
      r->loss_per_second = number(0, 10000);
      r->weight = number(0, 1);
      r->error = number(0, 100000);
    }
  }

  batch.victim = number(0, batch.plan[batch.target].count - 1);
  char extra;
  if (scanf(" %c", &extra) != EOF)
    exit(64);
}

// Workers are created before the broker so it has a fixed PID allowlist.
static int start_actors(void) {
  for (unsigned j = 0; j < batch.count; j++)
    for (unsigned i = 0; i <= batch.plan[j].count; i++) {
      pid_t child = fork();
      if (child < 0)
        return -1;
      if (!child)
        _exit(run_actor(j, i));
      actors[j][i] = child;
    }

  return 0;
}

static int supervise(bool recover) {
  pid_t server = fork();
  if (server < 0)
    return 70;
  if (!server)
    _exit(run_service(recover));
  int status;
  Instant until = now_ns() + 16000 * NS;
  do {
    pid_t got = waitpid(server, &status, WNOHANG);
    if (got == server) {
      if (WIFEXITED(status))
        return WEXITSTATUS(status);
      if (!recover && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL) {
        printf("{\"killed\":%d}\n", server);
        return supervise(true);
      }

      return 70;
    }
    if (got < 0 && errno != EINTR)
      return 70;
    sleep_ms(10);
  } while (now_ns() < until);
  kill(server, SIGKILL);
  return 71;
}

int main(int argc, char **argv) {
  if (argc == 2 && !strcmp(argv[1], "--explore"))
    return explore();
  bool recover = argc == 2 && !strcmp(argv[1], "--recover");
  if (argc != 1 && !recover)
    return 64;

  // Flush each complete NDJSON line, including the marker before SIGKILL.
  // Unbuffered formatting can issue many writes per event on QNX.
  static char output[4096];
  if (setvbuf(stdout, output, _IOLBF, sizeof output))
    return 70;
  read_plan();
  int lock = open("/data/grippact.lock", O_RDWR | O_CREAT, 0600);
  struct flock exclusive = {.l_type = F_WRLCK, .l_whence = SEEK_SET};
  if (lock < 0 || fcntl(lock, F_SETLK, &exclusive) < 0) {
    perror("arena lock");
    return 77;
  }

  plant = mmap(NULL, sizeof(Plant) * batch.count, PROT_READ | PROT_WRITE,
               MAP_SHARED | MAP_ANON, -1, 0);
  if (plant == MAP_FAILED)
    return 70;
  for (unsigned j = 0; j < batch.count; j++) {
    atomic_init(&plant[j].applied, 0);
    atomic_init(&plant[j].secured, 0);
    atomic_init(&plant[j].applied_at, 0);
    atomic_init(&plant[j].stall_begin, 0);
    atomic_init(&plant[j].stall_end, 0);
    atomic_init(&plant[j].injection, 0);
    atomic_init(&plant[j].request, 0);
    atomic_init(&plant[j].reply, 0);
    atomic_init(&plant[j].received, 0);
    atomic_init(&plant[j].grant_token, 0);
    atomic_init(&plant[j].grant_end, 0);
    atomic_init(&plant[j].offered, 0);
    atomic_init(&plant[j].expires, 0);
    atomic_init(&plant[j].secured_at, 0);
    atomic_init(&plant[j].rejected_at, 0);
    atomic_init(&plant[j].rejection, 0);
  }

  origin = now_ns();
  pid_t device = fork();
  if (device < 0)
    return 70;
  if (!device)
    _exit(run_endpoint());
  int result = start_actors() == 0 ? supervise(recover) : 70;
  sleep_ms(40);

  for (unsigned j = 0; j < batch.count; j++)
    for (unsigned i = 0; i <= batch.plan[j].count; i++) {
      pid_t child = actors[j][i];
      if (child <= 0)
        continue;
      int status = 0;
      if (waitpid(child, &status, WNOHANG) == 0) {
        kill(child, SIGKILL);
        waitpid(child, &status, 0);
      }

      printf("{\"exit\":%d,\"code\":%d}\n", child,
             WIFEXITED(status) ? WEXITSTATUS(status) : -WTERMSIG(status));
    }
  atomic_store(&plant[0].request, OFFLINE);
  int device_status = 0;
  if (waitpid(device, &device_status, 0) != device || !WIFEXITED(device_status) ||
      WEXITSTATUS(device_status) != 0)
    return 73;

  for (unsigned j = 0; j < batch.count; j++)
    printf("{\"plant\":%u,\"applications\":%u,\"secured\":%u,"
           "\"applied_ns\":%llu,\"injection\":%u,\"stall_begin_ns\":%llu,"
           "\"stall_end_ns\":%llu,\"endpoint\":%d,\"secured_ns\":%llu,"
           "\"rejection\":%u,\"rejected_ns\":%llu,\"received_ns\":%llu}\n", j,
           atomic_load(&plant[j].applied), atomic_load(&plant[j].secured),
           (unsigned long long)atomic_load(&plant[j].applied_at),
           atomic_load(&plant[j].injection),
           (unsigned long long)atomic_load(&plant[j].stall_begin),
           (unsigned long long)atomic_load(&plant[j].stall_end), device,
           (unsigned long long)atomic_load(&plant[j].secured_at),
           atomic_load(&plant[j].rejection),
           (unsigned long long)atomic_load(&plant[j].rejected_at),
           (unsigned long long)atomic_load(&plant[j].received));
  return result;
}
