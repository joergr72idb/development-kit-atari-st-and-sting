# For the Makefiles in platforms/: NETWORK is 1 when a C file in core/ includes rp_net.h, else empty. The file
# build/network changes with it, so that everything is built again then.
NETWORK := $(if $(shell grep -lE '^[[:space:]]*.[[:space:]]*include[[:space:]]+"rp_net[.]h"' $(filter-out %/rp_net.c,$(wildcard ../../core/*.c)) /dev/null),1)
$(shell mkdir -p build; [ "`cat build/network 2>/dev/null`" = "network $(NETWORK)" ] || echo "network $(NETWORK)" > build/network)
