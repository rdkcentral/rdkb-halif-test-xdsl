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
