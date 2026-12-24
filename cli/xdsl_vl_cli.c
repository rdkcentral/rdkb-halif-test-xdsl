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
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static void usage(const char *program)
{
    printf("Usage: %s [--json=OBJECT] [--socket=PATH] [--component=xdsl]\n"
           "Action: --action=init|terminate|getSchema|getParameters|setParameters|subscribeEvent.\n"
           "--xdsl-api is an alias for --action; default: setParameters.\n"
           "--list-apis lists dispatcher operations without initializing HAL.\n"
           "Subscribe: one name/notificationType=onChange; optional waitSeconds=1..10.\n"
           "One subscription attempt per dispatcher process; restart before retry.\n"
           "Get/set JSON must contain only a params array (1-64 entries).\n"
           "Other actions default to an empty JSON object.\n"
           "Getter entries: name only. Setter entries: name, type, value.\n"
           "Exit: 0 success, 1 backend/transport error, 2 invalid request.\n", program);
}

int main(int argc, char **argv)
{
    const char *json = NULL, *path = XDSL_VL_SOCKET, *component = NULL;
    const char *action = "setParameters";
    int i, fd, n, socket_seen = 0, action_seen = 0;
    int list = 0, parameterized;
    uint32_t size;
    unsigned char request[VL_MAX_PAYLOAD], response[VL_MAX_PAYLOAD];
    for (i = 1; i < argc; ++i) {
        const char *value;
        size_t key_len;
        const char **target;
        if (!strcmp(argv[i], "--help")) { usage(argv[0]); return 0; }
        if (!strcmp(argv[i], "--list-apis")) {
            if (list++) goto invalid;
            continue;
        }
        if (!strncmp(argv[i], "--json=", 7) || !strcmp(argv[i], "--json")) {
            target = &json; key_len = 6;
            if (json) goto invalid;
        } else if (!strncmp(argv[i], "--socket=", 9) || !strcmp(argv[i], "--socket")) {
            target = &path; key_len = 8;
            if (socket_seen++) goto invalid;
        } else if (!strncmp(argv[i], "--component=", 12) || !strcmp(argv[i], "--component")) {
            target = &component; key_len = 11;
            if (component) goto invalid;
        } else if (!strncmp(argv[i], "--action=", 9) || !strcmp(argv[i], "--action")) {
            target = &action; key_len = 8;
            if (action_seen++) goto invalid;
        } else if (!strncmp(argv[i], "--xdsl-api=", 11) || !strcmp(argv[i], "--xdsl-api")) {
            target = &action; key_len = 10;
            if (action_seen++) goto invalid;
        } else goto invalid;
        if (argv[i][key_len] == '=') value = argv[i] + key_len + 1;
        else if (++i < argc) value = argv[i];
        else goto invalid;
        if (!*value || !strncmp(value, "--", 2)) goto invalid;
        *target = value;
    }
    if (component && strcmp(component, XDSL_VL_COMPONENT)) goto invalid;
    parameterized = !strcmp(action, "setParameters") || !strcmp(action, "getParameters") ||
                    !strcmp(action, "subscribeEvent");
    if (list) {
        if (action_seen || json) goto invalid;
        request[0] = VL_REQ_HAL;
        n = snprintf((char *)request + 1, sizeof(request) - 1, "--list-apis");
    } else {
        if (!parameterized && strcmp(action, "init") && strcmp(action, "terminate") &&
            strcmp(action, "getSchema")) goto invalid;
        if (!json && parameterized) goto invalid;
        request[0] = VL_REQ_HAL_JSON;
        n = snprintf((char *)request + 1, sizeof(request) - 1,
                     "%s\n%s", action, json ? json : "{}");
    }
    if (n < 0 || (size_t)n >= sizeof(request) - 1) goto invalid;
    /* Allow ten-second lazy client startup plus the backend reply and IPC overhead. */
    if (vl_set_timeout_ms(30000) < 0) { perror("Set xDSL timeout"); return 1; }
    fd = vl_connect(path);
    if (fd < 0) { perror("Connect to VL"); return 1; }
    if (vl_send_frame(fd, XDSL_VL_MAGIC, VL_MSG_REQUEST, request, (uint32_t)n + 2) < 0 ||
        vl_recv_frame(fd, XDSL_VL_MAGIC, VL_MSG_RESPONSE, response, sizeof(response), &size) < 0) {
        perror("VL exchange"); close(fd); return 1;
    }
    close(fd);
    if (size < 2 || response[size - 1] || memchr(response + 1, 0, size - 2) ||
        response[0] > VL_HAL_ERROR) {
        fprintf(stderr, "Invalid dispatcher response\n"); return 1;
    }
    fwrite(response + 1, 1, size - 2, stdout);
    return response[0] == VL_OK ? 0 : response[0] == VL_INVALID_REQUEST ? 2 : 1;
invalid:
    usage(argv[0]);
    return 2;
}
