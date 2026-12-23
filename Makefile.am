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

AM_CPPFLAGS = \
    -I$(srcdir)/cli \
    -I$(srcdir)/dispatcher/include
AM_CFLAGS = -std=c11

noinst_LIBRARIES = libxdsl_transport.a
libxdsl_transport_a_SOURCES = dispatcher/src/vl_transport.c

bin_PROGRAMS = xdsl_cli xdsl_vl

xdsl_cli_SOURCES = cli/xdsl_vl_cli.c
xdsl_cli_LDADD = libxdsl_transport.a

xdsl_vl_SOURCES = \
    dispatcher/src/xdsl_vl_main.c \
    dispatcher/src/vl_server.c \
    dispatcher/src/xdslhal_apis.c
xdsl_vl_CPPFLAGS = \
    $(AM_CPPFLAGS) \
    $(JSON_HAL_CFLAGS) \
    $(JSON_C_CFLAGS)
xdsl_vl_CFLAGS = $(AM_CFLAGS) $(PTHREAD_CFLAGS)
xdsl_vl_LDADD = \
    libxdsl_transport.a \
    $(JSON_HAL_LIBS) \
    $(JSON_C_LIBS) \
    $(PTHREAD_LIBS)

noinst_HEADERS = \
    cli/vl_generic.h \
    dispatcher/include/vl_common.h \
    dispatcher/include/xdslhal_apis.h
