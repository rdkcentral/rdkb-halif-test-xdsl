/*
 * If not stated otherwise in this file or this component's LICENSE file the
 * following copyright and licenses apply:
 *
 * Copyright 2026 RDK Management
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
*/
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
