/* Winsock types for the IHU build, written from the public Winsock API. */
#pragma once
#include <ihu/ihu.h>
typedef unsigned int SOCKET;
struct in_addr { unsigned long s_addr; };
struct sockaddr_in { short sin_family; unsigned short sin_port; struct in_addr sin_addr; char sin_zero[8]; };
struct hostent { char *h_name; char **h_aliases; short h_addrtype; short h_length; char **h_addr_list; };
struct timeval { long tv_sec; long tv_usec; };
typedef struct { unsigned int fd_count; SOCKET fd_array[64]; } fd_set;
