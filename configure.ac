# If not stated otherwise in this file or this component's LICENSE file the
# following copyright and licenses apply:
#
# Copyright 2026 RDK Management
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

AC_PREREQ([2.69])
AC_INIT([vts-xdsl], [1.0.0])
AC_CONFIG_SRCDIR([dispatcher/src/xdslhal_apis.c])
AM_INIT_AUTOMAKE([foreign subdir-objects])
AC_PROG_CC
AM_PROG_AR
AC_PROG_RANLIB
AC_LANG([C])

AC_ARG_VAR([JSON_HAL_CFLAGS], [include flags for json_hal_common.h and json_hal_client.h])
AC_ARG_VAR([JSON_HAL_LIBS], [JSON HAL client link flags (default: -ljson_hal_client)])
AC_ARG_VAR([JSON_C_CFLAGS], [include flags for json-c/json.h])
AC_ARG_VAR([JSON_C_LIBS], [json-c link flags (default: -ljson-c)])
AC_ARG_VAR([PTHREAD_CFLAGS], [POSIX thread compiler flags (default: -pthread)])
AC_ARG_VAR([PTHREAD_LIBS], [POSIX thread linker flags (default: -pthread)])

AS_IF([test -z "$JSON_HAL_LIBS"], [JSON_HAL_LIBS="-ljson_hal_client"])
AS_IF([test -z "$JSON_C_LIBS"], [JSON_C_LIBS="-ljson-c"])
AS_IF([test -z "$PTHREAD_CFLAGS"], [PTHREAD_CFLAGS="-pthread"])
AS_IF([test -z "$PTHREAD_LIBS"], [PTHREAD_LIBS="-pthread"])

saved_CFLAGS=$CFLAGS
saved_CPPFLAGS=$CPPFLAGS
saved_LIBS=$LIBS

CFLAGS="$CFLAGS -std=c11"
AC_MSG_CHECKING([whether the compiler supports ISO C11])
AC_COMPILE_IFELSE([AC_LANG_SOURCE([[
#if !defined(__STDC_VERSION__) || __STDC_VERSION__ < 201112L
#error ISO C11 is required
#endif
int main(void) { _Static_assert(sizeof(char) == 1, "char size"); return 0; }
]])], [AC_MSG_RESULT([yes])],
    [AC_MSG_RESULT([no])
     AC_MSG_ERROR([a compiler supporting -std=c11 is required])])

CPPFLAGS="$CPPFLAGS $JSON_HAL_CFLAGS $JSON_C_CFLAGS"
AC_CHECK_HEADERS([json-c/json.h json_hal_common.h], [],
    [AC_MSG_ERROR([stage json-hal-lib and json-c development headers in the BSP sysroot; set JSON_HAL_CFLAGS and JSON_C_CFLAGS for nonstandard include directories])])
AC_CHECK_HEADERS([json_hal_client.h], [],
    [AC_MSG_ERROR([stage json_hal_client.h in the BSP sysroot or set JSON_HAL_CFLAGS])],
    [[#include <json_hal_common.h>]])

CFLAGS="$CFLAGS $PTHREAD_CFLAGS"
LIBS="$PTHREAD_LIBS $saved_LIBS"
AC_MSG_CHECKING([whether POSIX threads compile and link])
AC_LINK_IFELSE([AC_LANG_PROGRAM([[
#include <pthread.h>
static void *worker(void *arg) { return arg; }
]], [[
pthread_t thread;
if (pthread_create(&thread, 0, worker, 0)) return 1;
return pthread_join(thread, 0);
]])], [AC_MSG_RESULT([yes])],
    [AC_MSG_RESULT([no])
     AC_MSG_ERROR([POSIX threads are required; set PTHREAD_CFLAGS and PTHREAD_LIBS])])

LIBS="$JSON_C_LIBS $PTHREAD_LIBS $saved_LIBS"
AC_MSG_CHECKING([whether json-c links])
AC_LINK_IFELSE([AC_LANG_PROGRAM([[#include <json-c/json.h>]],
    [[json_object *object = json_object_new_object(); json_object_put(object);]])],
    [AC_MSG_RESULT([yes])],
    [AC_MSG_RESULT([no])
     AC_MSG_ERROR([stage json-c in the BSP sysroot or set JSON_C_LIBS])])

LIBS="$JSON_HAL_LIBS $JSON_C_LIBS $PTHREAD_LIBS $saved_LIBS"
AC_MSG_CHECKING([whether the JSON HAL client links])
AC_LINK_IFELSE([AC_LANG_PROGRAM([[
#include <json_hal_common.h>
#include <json_hal_client.h>
]], [[return json_hal_client_init("/etc/rdk/conf/xdsl_manager_conf.json");]])],
    [AC_MSG_RESULT([yes])],
    [AC_MSG_RESULT([no])
     AC_MSG_ERROR([stage json-hal-lib in the BSP sysroot or set JSON_HAL_LIBS and its dependencies])])

CFLAGS=$saved_CFLAGS
CPPFLAGS=$saved_CPPFLAGS
LIBS=$saved_LIBS

AC_CONFIG_FILES([Makefile])
AC_OUTPUT
