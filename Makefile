CC := qcc
FLAGS := -Vgcc_ntox86_64 -std=gnu11 -O2 -g -Wall -Wextra -Iinclude -Isrc
COMMON := src/pact.c src/scenarios.c
HEADERS := include/grippact.h src/scenarios.h
.PHONY: all check clean
all: build/grippact build/pact-test build/sweep build/broker build/load
check:
	@test -f "$$QNX_TARGET/usr/include/sys/neutrino.h" && command -v qcc || { echo 'Call qnxsdp-env.bat first' >&2; exit 1; }
	@mkdir -p build
build/grippact: src/qnx.c $(COMMON) $(HEADERS) | check
	$(CC) $(FLAGS) $(filter %.c,$^) -o $@
build/pact-test: tests/native.c $(COMMON) $(HEADERS) | check
	$(CC) $(FLAGS) $(filter %.c,$^) -o $@
build/sweep: src/sweep.c $(COMMON) $(HEADERS) | check
	$(CC) $(FLAGS) $(filter %.c,$^) -o $@
build/broker: src/broker.c $(COMMON) $(HEADERS) | check
	$(CC) $(FLAGS) $(filter %.c,$^) -o $@
build/load: tests/load.c | check
	$(CC) $(FLAGS) $< -o $@
clean:
	rm -f build/grippact build/pact-test build/sweep build/broker build/load
