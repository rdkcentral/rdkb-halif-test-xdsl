/* SPDX-License-Identifier: Apache-2.0 */
#ifndef VTS_XDSLHAL_APIS_H
#define VTS_XDSLHAL_APIS_H
#include <stddef.h>
#include "vl_common.h"
#define XDSL_VL_SOCKET XDSL_VL_DEFAULT_SOCKET_PATH
int xdslhal_dispatch_command(char *, char *, size_t);
int xdslhal_dispatch_json(char *, char *, size_t);
/* Dispatcher-thread lifecycle cleanup; nonzero means cleanup failed. */
int xdslhal_shutdown(void);
#endif
