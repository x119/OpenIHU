# Winsock on the unit (WS2.dll). All of these are in the firmware of the IHU 3.0 and of the 3.2.
@dll WS2.dll
int WSAStartup(WORD ver, void *data);
int WSAGetLastError(void);
void WSASetLastError(int error);
struct hostent *gethostbyname(const char *name);
SOCKET socket(int af, int type, int proto);
int connect(SOCKET s, const void *addr, int len);
int send(SOCKET s, const char *buf, int len, int flags);
int select(int n, fd_set *r, fd_set *w, fd_set *e, const struct timeval *tv);
int recv(SOCKET s, char *buf, int len, int flags);
int closesocket(SOCKET s);
