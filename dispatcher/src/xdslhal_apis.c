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
#include "xdslhal_apis.h"
#include "vl_generic.h"
#include <json_hal_client.h>
#include <limits.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

/* Lifecycle and dispatch calls must run on the dispatcher thread. */
static int initialized, ready;
static hal_config_t config;
static const char *const apis =
    "init terminate getParameters setParameters getSchema subscribeEvent";

static int error_reply(char *out, size_t cap, int status, const char *message)
{
    if (out && cap) snprintf(out, cap, "status: -1\nerror: %s\n", message);
    return status;
}

static int success_reply(char *out, size_t cap, const char *text)
{
    int n = snprintf(out, cap, "status: 0\n%s\n", text);
    if (n < 0 || (size_t)n >= cap)
        return error_reply(out, cap, VL_HAL_ERROR, "response too large");
    return VL_OK;
}

static int string_field(json_object *object, const char *key, const char **text)
{
    json_object *value;
    if (!object || !json_object_is_type(object, json_type_object) ||
        !json_object_object_get_ex(object, key, &value) ||
        !json_object_is_type(value, json_type_string)) return 0;
    *text = json_object_get_string(value);
    return (size_t)json_object_get_string_len(value) == strlen(*text);
}

int xdslhal_shutdown(void)
{
    ready = 0;
    if (initialized && json_hal_client_terminate() != RETURN_OK) {
        fprintf(stderr, "[xdsl:init] client termination failed\n");
        return -1;
    }
    initialized = 0;
    return 0;
}

static int initialize(void)
{
    const char *path = getenv(XDSL_JSON_HAL_CONFIG_ENV);
    const struct timespec delay = {0, 100000000L};
    int i;
    if (ready && json_hal_is_client_connected()) return 1;
    if (xdslhal_shutdown() < 0) return 0;
    if (!path || !*path)
        path = "/etc/rdk/conf/xdsl_manager_conf.json";
    memset(&config, 0, sizeof(config));
    if (json_hal_load_config(path, &config) != RETURN_OK) {
        fprintf(stderr, "[xdsl:init] cannot load %s\n", path);
        return 0;
    }
    if (config.server_port_number < 1 || config.server_port_number > 65535) {
        fprintf(stderr, "[xdsl:init] server_port must be 1..65535\n");
        return 0;
    }
    fprintf(stderr, "[xdsl:init] configured HAL port: %d\n",
            config.server_port_number);
    if (json_hal_client_init(path) != RETURN_OK) return 0;
    initialized = 1;
    if (json_hal_client_run() != RETURN_OK) goto failure;
    for (i = 0; i < 100 && !json_hal_is_client_connected(); ++i)
        (void)nanosleep(&delay, NULL);
    if (!json_hal_is_client_connected()) goto failure;
    /* Client readiness only: no VoiceHalInit or invented DSL command. */
    ready = 1;
    return 1;
failure:
    (void)xdslhal_shutdown();
    return 0;
}

enum { MAX_REQUEST_PARAMS = 64 };

/* Validate the full batch before contacting the backend. */
static int valid_params(json_object *params, int is_get)
{
    size_t i, count;
    if (!json_object_is_type(params, json_type_array)) return 0;
    count = json_object_array_length(params);
    if (!count || count > MAX_REQUEST_PARAMS) return 0;
    for (i = 0; i < count; ++i) {
        json_object *p = json_object_array_get_idx(params, i), *value;
        const char *name, *type;
        size_t j;
        if (!json_object_is_type(p, json_type_object) ||
            json_object_object_length(p) != (is_get ? 1 : 3) ||
            !string_field(p, "name", &name) || !*name) return 0;
        if (strncmp(name, "Device.DSL.", 11) && strncmp(name, "Device.ATM.", 11) &&
            strncmp(name, "Device.PTM.", 11)) return 0;
        if (!name[11]) return 0;
        for (j = 0; j < i; ++j) {
            const char *previous;
            if (!string_field(json_object_array_get_idx(params, j), "name", &previous) ||
                !strcmp(name, previous)) return 0;
        }
        if (is_get) continue;
        if (!string_field(p, "type", &type) ||
            !json_object_object_get_ex(p, "value", &value)) return 0;
        if (!strcmp(type, "boolean")) {
            if (!json_object_is_type(value, json_type_boolean)) return 0;
        } else if (!strcmp(type, "string")) {
            const char *text;
            if (!string_field(p, "value", &text)) return 0;
        } else if (!strcmp(type, "int")) {
            int64_t n;
            if (!json_object_is_type(value, json_type_int)) return 0;
            n = json_object_get_int64(value);
            if (n < INT32_MIN || n > INT32_MAX) return 0;
        } else if (!strcmp(type, "unsignedInt")) {
            int64_t n;
            if (!json_object_is_type(value, json_type_int)) return 0;
            n = json_object_get_int64(value);
            if (n < 0 || (uint64_t)n > UINT32_MAX) return 0;
        } else return 0;
    }
    return 1;
}

enum get_reply_status {
    GET_STATUS_ABSENT,
    GET_STATUS_SUCCESS,
    GET_STATUS_REJECTED,
    GET_STATUS_INVALID
};

static enum get_reply_status read_get_reply_status(json_object *reply)
{
    json_object *result;
    const char *status;

    if (!json_object_object_get_ex(reply, "Result", &result))
        return GET_STATUS_ABSENT;

    if (!string_field(result, "Status", &status))
        return GET_STATUS_INVALID;

    if (strcmp(status, "Success") == 0)
        return GET_STATUS_SUCCESS;

    if (strcmp(status, "Failed") == 0 ||
        strcmp(status, "Not Supported") == 0)
        return GET_STATUS_REJECTED;

    return GET_STATUS_INVALID;
}

static int valid_get_value(json_object *entry)
{
    const char *type, *text;
    json_object *value;
    int64_t number;

    if (!string_field(entry, "type", &type) ||
        !json_object_object_get_ex(entry, "value", &value))
        return 0;

    if (strcmp(type, "boolean") == 0)
        return json_object_is_type(value, json_type_boolean);

    if (strcmp(type, "string") == 0 ||
        strcmp(type, "hexBinary") == 0 ||
        strcmp(type, "base64") == 0)
        return string_field(entry, "value", &text);

    if (!json_object_is_type(value, json_type_int))
        return 0;

    number = json_object_get_int64(value);

    if (strcmp(type, "int") == 0)
        return number >= INT32_MIN && number <= INT32_MAX;

    if (strcmp(type, "unsignedInt") == 0)
        return number >= 0 && (uint64_t)number <= UINT32_MAX;

    if (strcmp(type, "long") == 0)
        return number < 0 || json_object_get_uint64(value) <= INT64_MAX;

    if (strcmp(type, "unsignedLong") == 0)
        return number >= 0;

    return 0;
}

static int valid_get_reply(json_object *reply, json_object *requested)
{
    json_object *returned, *seen, *ignored;
    unsigned char covered[MAX_REQUEST_PARAMS] = {0};
    size_t request_count = json_object_array_length(requested);
    size_t response_count, i, j;
    int valid = 0;

    if (request_count == 0 || request_count > MAX_REQUEST_PARAMS ||
        !json_object_object_get_ex(reply, "params", &returned) ||
        !json_object_is_type(returned, json_type_array))
        return 0;

    response_count = json_object_array_length(returned);
    if (response_count == 0)
        return 0;

    seen = json_object_new_object();
    if (!seen)
        return 0;

    for (i = 0; i < response_count; ++i) {
        json_object *entry = json_object_array_get_idx(returned, i);
        const char *name;
        int matched = 0;

        if (!string_field(entry, "name", &name) || !*name ||
            !valid_get_value(entry) ||
            json_object_object_get_ex(seen, name, &ignored) ||
            json_object_object_add(seen, name, NULL) < 0)
            goto done;

        for (j = 0; j < request_count; ++j) {
            const char *query;
            size_t len;

            if (!string_field(json_object_array_get_idx(requested, j),
                              "name", &query) || !*query)
                goto done;

            len = strlen(query);
            if (query[len - 1] == '.') {
                /* An object query can expand to multiple child parameters. */
                if (strncmp(name, query, len) != 0 || name[len] == '\0')
                    continue;
            } else if (strcmp(name, query) != 0) {
                continue;
            }

            covered[j] = 1;
            matched = 1;
        }

        if (!matched)
            goto done;
    }

    for (j = 0; j < request_count; ++j) {
        if (!covered[j])
            goto done;
    }

    valid = 1;
done:
    json_object_put(seen);
    return valid;
}

/* Permanent callback storage: termination is not documented to join callbacks.
 * No unsubscribe exists, so never reuse this capture within the process. */
static atomic_flag event_lock = ATOMIC_FLAG_INIT;
static int subscription_used, event_active, event_received;
static char event_name[512], event_text[VL_MAX_PAYLOAD - 64];

static void lock_event(void)
{
    while (atomic_flag_test_and_set_explicit(&event_lock, memory_order_acquire)) {}
}

static void unlock_event(void)
{
    atomic_flag_clear_explicit(&event_lock, memory_order_release);
}

static void receive_event(const char *message, const int length)
{
    json_tokener *tok;
    json_object *event = NULL, *params;
    const char *action, *text;
    char buffer[VL_MAX_PAYLOAD];
    size_t size, end, i;
    int valid;
    if (!message || length <= 0 || (size_t)length >= sizeof(buffer)) return;
    size = (size_t)length;
    if (!message[size - 1]) --size;
    if (!size || memchr(message, 0, size)) return;
    memcpy(buffer, message, size);
    buffer[size] = 0;
    tok = json_tokener_new();
    if (!tok) return;
    json_tokener_set_flags(tok, JSON_TOKENER_STRICT);
    event = json_tokener_parse_ex(tok, buffer, (int)size + 1);
    end = json_tokener_get_parse_end(tok);
    valid = json_tokener_get_error(tok) == json_tokener_success;
    json_tokener_free(tok);
    if (end > size) end = size;
    while (end < size && strchr(" \t\r\n", buffer[end])) ++end;
    /* Metadata is preserved, but module/version/reqId are not required. */
    if (!valid || end != size ||
        !json_object_is_type(event, json_type_object) ||
        !string_field(event, "action", &action) ||
        strcmp(action, "publishEvent") != 0) goto done;
    if (!json_object_object_get_ex(event, "params", &params) ||
        !json_object_is_type(params, json_type_array)) goto done;
    text = json_object_to_json_string_ext(event, JSON_C_TO_STRING_PLAIN);
    if (strlen(text) >= sizeof(event_text)) goto done;
    lock_event();
    if (event_active && !event_received) {
        for (i = 0; i < json_object_array_length(params); ++i) {
            json_object *p = json_object_array_get_idx(params, i);
            const char *name, *value;
            if (string_field(p, "name", &name) && !strcmp(name, event_name) &&
                string_field(p, "value", &value) && *value) {
                strcpy(event_text, text);
                event_received = 1;
                break;
            }
        }
    }
    unlock_event();
done:
    if (event) json_object_put(event);
}

static int subscribe_event(json_object *args, char *out, size_t cap)
{
    json_object *params, *entry, *wait;
    const char *name, *mode;
    const struct timespec delay = {0, 10000000L};
    struct timespec start, now;
    int seconds = 10, received = 0, helper, cleanup, n;
    int fields = json_object_object_length(args);
    if (fields < 1 || fields > 2 ||
        !json_object_object_get_ex(args, "params", &params) ||
        !json_object_is_type(params, json_type_array) ||
        json_object_array_length(params) != 1) goto invalid;
    if (json_object_object_get_ex(args, "waitSeconds", &wait)) {
        if (!json_object_is_type(wait, json_type_int) ||
            json_object_get_int64(wait) < 1 || json_object_get_int64(wait) > 10)
            goto invalid;
        seconds = json_object_get_int(wait);
    } else if (fields != 1) goto invalid;
    entry = json_object_array_get_idx(params, 0);
    if (!json_object_is_type(entry, json_type_object) ||
        json_object_object_length(entry) != 2 ||
        !string_field(entry, "name", &name) || !*name || strlen(name) >= 512 ||
        (strncmp(name, "Device.ATM.", 11) && strncmp(name, "Device.PTM.", 11) &&
         strncmp(name, "Device.DSL.", 11) && strncmp(name, "Device.FAST.", 12)) ||
        !string_field(entry, "notificationType", &mode) || strcmp(mode, "onChange"))
        goto invalid;
    if (subscription_used)
        return error_reply(out, cap, VL_HAL_ERROR, "restart dispatcher before another subscription");
    if (!initialize())
        return error_reply(out, cap, VL_HAL_ERROR, "subscription client initialization failed");
    subscription_used = 1;
    lock_event();
    strcpy(event_name, name);
    event_active = 1;
    event_received = 0;
    unlock_event();
    /* A zero helper return is connection evidence, not backend acceptance. */
    helper = json_hal_client_subscribe_event(receive_event, name, mode);
    if (clock_gettime(CLOCK_MONOTONIC, &start) == 0 && helper == RETURN_OK) {
        do {
            lock_event();
            received = event_received;
            unlock_event();
            if (received) break;
            (void)nanosleep(&delay, NULL);
            if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) break;
        } while ((double)(now.tv_sec - start.tv_sec) +
                 (double)(now.tv_nsec - start.tv_nsec) / 1e9 < seconds);
    }
    lock_event();
    received = event_received;
    event_active = 0;
    unlock_event();
    cleanup = xdslhal_shutdown();
    if (helper != RETURN_OK || !received || cleanup < 0)
        return error_reply(out, cap, VL_HAL_ERROR,
                           "subscription failed, no matching event, or disconnect failed; restart dispatcher");
    n = snprintf(out, cap, "status: 0\nresult: %s\n", event_text);
    if (n < 0 || (size_t)n >= cap)
        return error_reply(out, cap, VL_HAL_ERROR, "event response too large");
    return VL_OK;
invalid:
    return error_reply(out, cap, VL_INVALID_REQUEST, "invalid subscription fields or params");
}

static int dispatch(const char *api, json_object *args, char *out, size_t cap)
{
    json_object *params = NULL, *wire = NULL, *reply = NULL;
    json_bool success = 0;
    const char *action, *expected;
    int fields = json_object_object_length(args);
    int writing = !strcmp(api, "setParameters");
    int is_get = !strcmp(api, "getParameters");
    int rc = VL_HAL_ERROR, n;
    int backend_rejected = 0;
    if (!strcmp(api, "subscribeEvent")) return subscribe_event(args, out, cap);
    if (!strcmp(api, "init")) {
        if (fields) goto invalid;
        if (!initialize()) goto failure;
        return success_reply(out, cap, "initialized: true");
    }
    if (!strcmp(api, "terminate")) {
        if (fields) goto invalid;
        if (xdslhal_shutdown() < 0)
            return error_reply(out, cap, VL_HAL_ERROR, "client termination failed");
        return success_reply(out, cap, "initialized: false");
    }
    if (is_get || writing) {
        if (fields != 1 || !json_object_object_get_ex(args, "params", &params) ||
            !valid_params(params, is_get)) goto invalid;
        expected = writing ? "result" : "getParametersResponse";
    } else if (!strcmp(api, "getSchema")) {
        if (fields) goto invalid;
        expected = "getSchemaResponse";
    } else {
        return error_reply(out, cap, VL_INVALID_REQUEST,
                           "unknown API; use --list-apis");
    }
    if (!initialize()) goto failure;
    wire = json_hal_client_get_request_header(api);
    if (!wire || !json_object_is_type(wire, json_type_object)) goto failure;
    if (params && json_object_object_add(wire, "params", json_object_get(params)) < 0)
        goto failure;
    /* Never automatically resend a setter after an ambiguous transport failure. */
    if (json_hal_client_send_and_get_reply_with_timeout(wire, 5, &reply) != RETURN_OK ||
        !reply || !string_field(reply, "action", &action))
        goto failure;

    if (is_get) {
        enum get_reply_status status = read_get_reply_status(reply);

        if (strcmp(action, expected) != 0) {
            /* A GET may use a generic result only for explicit rejection. */
            if (strcmp(action, "result") != 0 || status != GET_STATUS_REJECTED)
                goto failure;
            backend_rejected = 1;
        } else if (status == GET_STATUS_REJECTED) {
            /* Preserve the backend rejection and its reply JSON. */
            backend_rejected = 1;
        } else if (status == GET_STATUS_INVALID ||
                   !valid_get_reply(reply, params)) {
            rc = error_reply(out, cap, VL_HAL_ERROR,
                             "invalid getParameters response");
            goto done;
        }
    } else {
        if (strcmp(action, expected) != 0)
            goto failure;
        if (writing) {
            /* An unreadable setter result is a protocol/response failure. */
            if (json_hal_get_result_status(reply, &success) != RETURN_OK)
                goto failure;
            if (!success)
                backend_rejected = 1;
        } else if (json_hal_get_result_status(reply, &success) == RETURN_OK &&
                   !success) {
            /* Preserve existing getSchema rejection handling. */
            backend_rejected = 1;
        }
    }

    if (!backend_rejected && !strcmp(api, "getSchema")) {
        json_object *info;
        const char *path;
        if (!json_object_object_get_ex(reply, "SchemaInfo", &info) ||
            !string_field(info, "FilePath", &path) || !*path ||
            strcmp(path, config.hal_schema_path)) {
            rc = error_reply(out, cap, VL_HAL_ERROR,
                             "schema path missing or differs from configuration");
            goto done;
        }
    }
    n = snprintf(out, cap, "status: %d\n%sresult: %s\n",
                 backend_rejected ? -1 : 0,
                 backend_rejected ? "message: HAL operation failed\n" : "",
                 json_object_to_json_string_ext(reply, JSON_C_TO_STRING_PLAIN));
    rc = backend_rejected ? VL_HAL_ERROR : VL_OK;
    if (n < 0 || (size_t)n >= cap)
        rc = error_reply(out, cap, VL_HAL_ERROR,
                        writing ? "reply too large; setter may have completed" :
                                  "backend reply too large");
    goto done;
invalid:
    return error_reply(out, cap, VL_INVALID_REQUEST, "invalid API fields or params");
failure:
    rc = error_reply(out, cap, VL_HAL_ERROR,
                     writing ? "HAL initialization, transport or response failure; "
                               "if sent, setter outcome may be unknown" :
                               "HAL initialization, transport or response failure");
done:
    if (reply) json_object_put(reply);
    if (wire) json_object_put(wire);
    return rc;
}

int xdslhal_dispatch_json(char *request, char *out, size_t cap)
{
    char *body;
    json_tokener *tok;
    json_object *args;
    size_t end, length;
    int valid, rc;
    if (!out || !cap) return VL_INVALID_REQUEST;
    if (!request || !(body = strchr(request, '\n')))
        return error_reply(out, cap, VL_INVALID_REQUEST, "missing JSON envelope");
    *body++ = 0;
    length = strlen(body);
    if (!length || length >= VL_MAX_PAYLOAD)
        return error_reply(out, cap, VL_INVALID_REQUEST, "invalid JSON size");
    tok = json_tokener_new();
    if (!tok) return error_reply(out, cap, VL_HAL_ERROR, "allocation failed");
    json_tokener_set_flags(tok, JSON_TOKENER_STRICT);
    args = json_tokener_parse_ex(tok, body, (int)length + 1);
    end = json_tokener_get_parse_end(tok);
    valid = json_tokener_get_error(tok) == json_tokener_success;
    json_tokener_free(tok);
    if (end > length) end = length;
    while (end < length && strchr(" \t\r\n", body[end])) ++end;
    if (!valid || end != length || !args ||
        !json_object_is_type(args, json_type_object)) {
        if (args) json_object_put(args);
        return error_reply(out, cap, VL_INVALID_REQUEST, "expected a JSON object");
    }
    rc = dispatch(request, args, out, cap);
    json_object_put(args);
    return rc;
}

int xdslhal_dispatch_command(char *request, char *out, size_t cap)
{
    char *token, *api = NULL, *save = NULL;
    json_object *args;
    int rc;
    if (!out || !cap) return VL_INVALID_REQUEST;
    if (!request) return error_reply(out, cap, VL_INVALID_REQUEST, "missing command");
    token = strtok_r(request, " \t\r\n", &save);
    if (token && !strcmp(token, "--list-apis") &&
        !strtok_r(NULL, " \t\r\n", &save))
        return success_reply(out, cap, apis);
    if (token && !strncmp(token, "--xdsl-api=", 11)) api = token + 11;
    else if (token && !strncmp(token, "--api=", 6)) api = token + 6;
    else if (token && (!strcmp(token, "--xdsl-api") || !strcmp(token, "--api")))
        api = strtok_r(NULL, " \t\r\n", &save);
    if (!api || !*api || strtok_r(NULL, " \t\r\n", &save))
        return error_reply(out, cap, VL_INVALID_REQUEST,
                           "use --xdsl-api=NAME; parameterized actions require JSON");
    args = json_object_new_object();
    if (!args) return error_reply(out, cap, VL_HAL_ERROR, "allocation failed");
    rc = dispatch(api, args, out, cap);
    json_object_put(args);
    return rc;
}
