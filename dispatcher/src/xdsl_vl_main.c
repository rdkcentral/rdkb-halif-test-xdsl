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
#define _POSIX_C_SOURCE 200809L
#include "vl_generic.h"
#include "xdslhal_apis.h"
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

const vl_component vl_component_config = {
    XDSL_VL_COMPONENT, XDSL_VL_API_OPTION, XDSL_VL_SOCKET_ENV, XDSL_VL_SOCKET,
    XDSL_VL_MAGIC, "status: -1\nerror: invalid xDSL request\n",
    xdslhal_dispatch_command, xdslhal_dispatch_json
};
static volatile sig_atomic_t stopped;
static void stop_server(int signal_number) { (void)signal_number; stopped = 1; }

int main(int argc, char **argv)
{
    const char *path = getenv(XDSL_VL_SOCKET_ENV), *config = NULL;
    struct sigaction action;
    int i, fd, rc, saved;
    if (!path || !*path) path = XDSL_VL_SOCKET;
    for (i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--help")) {
            printf("Usage: %s [--hal-config=PATH] [--socket=PATH]\n"
                   "HAL config: --hal-config=PATH overrides %s.\n"
                   "Default when the environment is unset or empty: "
                   "/etc/rdk/conf/xdsl_manager_conf.json\n"
                   "HAL connects on init or the first get/set/schema request.\n",
                   argv[0], XDSL_JSON_HAL_CONFIG_ENV);
            return 0;
        }
        if (!strncmp(argv[i], "--socket=", 9)) path = argv[i] + 9;
        else if (!strncmp(argv[i], "--hal-config=", 13)) config = argv[i] + 13;
        else { fprintf(stderr, "Unknown option: %s\n", argv[i]); return 2; }
    }
    if (!path || !*path || (config && !*config)) {
        fprintf(stderr, "Socket and explicit configuration paths must be nonempty\n");
        return 2;
    }
    if (config && setenv(XDSL_JSON_HAL_CONFIG_ENV, config, 1) < 0) {
        perror("Set HAL configuration"); return 1;
    }
    memset(&action, 0, sizeof(action));
    action.sa_handler = stop_server;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, NULL) || sigaction(SIGTERM, &action, NULL)) {
        perror("sigaction"); return 1;
    }
    fd = vl_create_server(path);
    if (fd < 0) { perror("Create xDSL socket"); return 1; }
    fprintf(stderr, "xDSL dispatcher listening on %s (HAL initialization is lazy)\n", path);
    rc = vl_server_loop(fd, &stopped);
    saved = errno;
    if (rc < 0) fprintf(stderr, "Server failed: %s\n", strerror(saved));
    rc = rc < 0 ? 1 : 0;
    if (xdslhal_shutdown() < 0) rc = 1;
    close(fd);
    unlink(path);
    return rc;
}
