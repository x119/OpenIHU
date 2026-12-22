/* OpenIHU SDK - tiny C runtime for WinCE7 ARM apps on the Volvo SPA IHU.
 * Provides the process entry point and the few routines the compiler may emit
 * calls to. No Microsoft CRT is linked. by X119 / OpenIHU. */
#include <ihu/ihu.h>

int ihu_main(void);

/* the CE loader calls this with (hInstance, hPrev, cmdline, show); we ignore them */
int WinMainCRTStartup(HINSTANCE inst, HINSTANCE prev, LPWSTR cmd, int show)
{
  (void)prev; (void)show;
  ihu_instance = inst;
  ihu_cmdline = cmd;
  return ihu_main();
}

HINSTANCE ihu_instance;
LPWSTR ihu_cmdline;

void *memset(void *d, int c, size_t n) { BYTE *p = d; while (n--) *p++ = (BYTE)c; return d; }
void *memcpy(void *d, const void *s, size_t n) { BYTE *p = d; const BYTE *q = s; while (n--) *p++ = *q++; return d; }
void *memmove(void *d, const void *s, size_t n)
{
  BYTE *p = d; const BYTE *q = s;
  if (p < q) while (n--) *p++ = *q++;
  else { p += n; q += n; while (n--) *--p = *--q; }
  return d;
}
int memcmp(const void *a, const void *b, size_t n)
{
  const BYTE *p = a, *q = b;
  for (; n; n--, p++, q++) if (*p != *q) return *p - *q;
  return 0;
}
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
size_t ihu_wcslen(const wchar_t *s) { size_t n = 0; while (s[n]) n++; return n; }
