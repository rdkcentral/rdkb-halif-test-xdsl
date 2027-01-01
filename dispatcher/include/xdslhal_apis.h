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
