/* SPDX-License-Identifier: Apache-2.0 */
#ifndef XDSL_VL_COMMON_H
#define XDSL_VL_COMMON_H

#include <stdint.h>

#define XDSL_VL_COMPONENT "xdsl"
#define XDSL_VL_API_OPTION "--xdsl-api"
#define XDSL_VL_MAGIC UINT32_C(0x584c5631)
#define XDSL_VL_MAX_PAYLOAD 8192U
#define XDSL_VL_TIMEOUT_MS 10000
#define XDSL_VL_DEFAULT_SOCKET_PATH "/tmp/xdsl_vl-run.sock"
#define XDSL_VL_SOCKET_ENV "XDSL_VL_SOCKET_PATH"
#define XDSL_JSON_HAL_CONFIG_ENV "XDSL_JSON_HAL_CONFIG"

/*
 * Local Unix-socket protocol: network-order uint32_t magic, type, size.
 * ACK type 2; request type 3; response type 4.
 * Command: byte 1 + command + NUL.
 * JSON: byte 2 + API name + newline + JSON object + NUL.
 * Response: status byte + result text + NUL.
 * Each header is acknowledged before its payload; one request per connection.
 * HAL TCP configuration is separate. Generic VL_* transport limits are
 * defined in vl_generic.h and must remain consistent with these limits.
 */

#endif
