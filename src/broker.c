// QNX process-death experiment. A cell directory represents one physical
// fixture. Only the broker holds the write-ahead log and the actuator adapter.
#include "scenarios.h"
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

typedef struct {
  uint64_t fence;
  Command command;
} Request;

static bool persist(int fd, const char *line) {
  size_t n = strlen(line);
  return write(fd, line, n) == (ssize_t)n && fsync(fd) == 0;
}

static bool send_command(void *ctx, uint64_t id, Command cmd) {
  Request r = {id, cmd};
  uint64_t limit = 500 * MS;
  struct sigevent ev;
  SIGEV_UNBLOCK_INIT(&ev);
  if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, &ev,
                   &limit, NULL) < 0)
    return false;
  return MsgSend(*(int *)ctx, &r, sizeof r, NULL, 0) == 0;
}

static bool unknown(void *ctx, uint64_t id) {
  (void)ctx;
  (void)id;
  return false;
}

static int controller(pid_t parent, int chid, uint64_t id) {
  int coid = ConnectAttach(0, parent, chid, _NTO_SIDE_CHANNEL, 0);
  if (coid < 0)
    return 2;
  // Two deliberate negative probes before submitting the actual transaction.
  if (send_command(&coid, id - 1, RESERVE) || errno != EINVAL)
    return 2;
  if (send_command(&coid, id, TRANSFER) || errno != EINVAL)
    return 2;
  Resource r = {0};
  Plant sensor = {.c = &cases[0]};
  Pact p;
  Actuator a = {&coid, send_command, unknown, NULL};
  if (!pact_begin(&p, sensor.c, &r, a, id, 0))
    return 2;

  for (unsigned i = 1; i <= 5; ++i) {
    Frame f = {
        .seq = i, .expected = p.phase, .tx = id, .captured = i * 80 * MS};
    if (!sample(&sensor, &f))
      return 2;
    pact_submit(&p, &f, f.captured);
  }

  if (p.phase != CONFIRM)
    return 2;
  // No confirmation or cleanup can run.
  raise(SIGKILL);
  return 2;
}

int main(void) {
  int fd = open("W17.claim", O_CREAT | O_EXCL | O_WRONLY, 0600);
  if (fd < 0) {
    if (errno != EEXIST)
      return 2;
    puts("INTERLOCK W17 prior claim exists, no command issued");
    return 3;
  }

  struct timespec now;
  if (clock_gettime(CLOCK_MONOTONIC, &now))
    return 2;
  uint64_t id = now.tv_sec * 1000000000ULL + now.tv_nsec;
  char header[96];
  snprintf(header, sizeof header, "W17 fence=%" PRIu64 " interlock armed\n",
           id);
  if (!persist(fd, header))
    return 2;
  int chid = ChannelCreate(0);
  if (chid < 0)
    return 2;
  pid_t parent = getpid(), child = fork();
  if (child < 0)
    return 2;
  if (!child) {
    close(fd);
    _exit(controller(parent, chid, id));
  }

  Plant plant = {.c = &cases[0], .fence = id};
  Actuator actuator = simulator(&plant);
  const char *intent[] = {"reserve\n", "engage\n", "transfer intent\n"};
  unsigned next = 0, rejected = 0;
  for (unsigned i = 0; i < 5; ++i) {
    union {
      Request r;
      struct _pulse pulse;
    } msg;
    struct _msg_info info;
    uint64_t limit = 700 * MS;
    struct sigevent ev;
    SIGEV_UNBLOCK_INIT(&ev);
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, &ev, &limit, NULL) <
        0)
      return 2;
    rcvid_t rc = MsgReceive(chid, &msg, sizeof msg, &info);
    if (rc <= 0)
      return 2;
    if (info.pid != child || info.srcmsglen != sizeof(Request) ||
        msg.r.fence != id || next >= 3 || msg.r.command != (Command)next) {
      MsgError(rc, EINVAL);
      rejected++;
      continue;
    }

    if (!persist(fd, intent[next]) ||
        !actuator.apply(&plant, id, msg.r.command))
      return 2;
    ++next;
    if (MsgReply(rc, 0, NULL, 0) < 0)
      return 2;
  }

  int status;
  for (unsigned i = 0; i < 500; ++i) {
    if (waitpid(child, &status, WNOHANG) == child) {
      if (!WIFSIGNALED(status) || WTERMSIG(status) != SIGKILL ||
          rejected != 2 || next != 3 || plant.commands != 3)
        return 2;
      if (!persist(fd,
                   "supervisor killed, outcome unknown\ncompensate intent\n") ||
          !actuator.apply(&plant, id, COMPENSATE))
        return 2;

      for (unsigned k = 0; k < 3; k++)
        if (actuator.safe_feedback(&plant, id)) {
          if (!persist(fd, "clamp confirmed, manual inspection required\n"))
            return 2;
          puts("PASS stale fence and early release denied, SIGKILL after "
               "transfer, clamp confirmed");
          return 0;
        }

      return 2;
    }
    nanosleep(&(struct timespec){0, 1000000}, NULL);
  }
  kill(child, SIGKILL);
  return 2;
}
