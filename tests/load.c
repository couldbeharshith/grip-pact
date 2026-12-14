// Launch two bounded CPU workers below the supervisor priority.
#include <sched.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static uint64_t now(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts))
    _exit(2);
  return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}

int main(void) {
  pid_t workers[2];
  for (int i = 0; i < 2; i++) {
    workers[i] = fork();
    if (workers[i] < 0)
      return 2;
    if (!workers[i]) {
      if (sched_setscheduler(0, SCHED_RR,
                             &(struct sched_param){.sched_priority = 8}) < 0)
        _exit(2);
      uint64_t end = now() + 800000000;
      volatile uint32_t n = 123;
      do {
        for (int j = 0; j < 10000; j++)
          n = n * 1664525u + 1013904223u;
      } while (now() < end);
      _exit(0);
    }
  }

  nanosleep(&(struct timespec){0, 20000000}, NULL);
  pid_t sim = fork();
  if (sim < 0)
    return 2;
  if (!sim) {
    execl("./grippact", "grippact", "wafer", "stall", (char *)NULL);
    _exit(2);
  }

  for (int i = 0; i < 3; i++) {
    int status;
    if (waitpid(i == 2 ? sim : workers[i], &status, 0) < 0 ||
        !WIFEXITED(status) || WEXITSTATUS(status))
      return 2;
  }

  return 0;
}
