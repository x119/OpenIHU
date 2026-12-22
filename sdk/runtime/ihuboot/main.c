/* ihuboot - OpenIHU app launcher.
 * Started once per boot by the autostart hook (see tools/ihu-autostart-patch.py).
 * Reads \SD2\APL\OpenIHU\autostart.txt and starts each program listed there.
 *
 * autostart.txt format (ASCII, one entry per line):
 *   # comment
 *   wait 20                      <- pause 20 s before the next entry
 *   \SD2\APL\OpenIHU\hello-tile.exe
 * by X119 / OpenIHU. */
#include <ihu/ihu.h>

#define CFG IHU_OPENIHU_DIR L"\\autostart.txt"

int ihu_main(void)
{
  DWORD n; char *cfg; char *p;
  ihu_log(L"[ihuboot] OpenIHU launcher started");
  cfg = ihu_read_file(CFG, &n);
  if (!cfg) { ihu_log(L"[ihuboot] no %s, nothing to start", CFG); return 0; }
  cfg[n] = 0;
  p = cfg;
  if ((BYTE)p[0] == 0xEF && (BYTE)p[1] == 0xBB && (BYTE)p[2] == 0xBF) p += 3;   /* UTF-8 BOM from a Windows editor */
  while (*p) {
    char *e = p; wchar_t w[260]; int i = 0;
    while (*e && *e != '\n' && *e != '\r') e++;
    while (p < e && (*p == ' ' || *p == '\t')) p++;
    if (p < e && *p != '#') {
      if (e - p > 5 && p[0] == 'w' && p[1] == 'a' && p[2] == 'i' && p[3] == 't' && p[4] == ' ') {
        int s = 0; char *q = p + 5;
        while (q < e && (*q == ' ' || *q == '\t')) q++;
        while (q < e && *q >= '0' && *q <= '9') s = s * 10 + (*q++ - '0');
        ihu_log(L"[ihuboot] wait %d s", s);
        Sleep((DWORD)s * 1000);
      } else {
        while (p < e && i < 259) w[i++] = (wchar_t)(unsigned char)*p++;
        while (i && (w[i - 1] == L' ' || w[i - 1] == L'\t')) i--;
        w[i] = 0;
        ihu_log(L"[ihuboot] start %s -> %d", w, ihu_spawn(w, 0));
      }
    }
    p = e;
    while (*p == '\n' || *p == '\r') p++;
  }
  ihu_free(cfg);
  return 0;
}
