/* OpenIHU SDK - helpers: logging, files, simple app config. by X119 / OpenIHU. */
#include <ihu/ihu.h>

static HANDLE g_logfile = INVALID_HANDLE_VALUE;

void ihu_log_to_file(LPCWSTR path)
{
  g_logfile = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (g_logfile != INVALID_HANDLE_VALUE) SetFilePointer(g_logfile, 0, 0, FILE_END);
}

/* NKDbgPrintfW-style format (%d %u %x %s with wide strings). No floats: varargs
 * floats are doubles and the CE formatter does not print them. */
void ihu_log(LPCWSTR fmt, ...)
{
  wchar_t buf[512];
  __builtin_va_list ap;
  __builtin_va_start(ap, fmt);
  /* wsprintfW has no va_list twin exported by name on every image, so format
   * the common cases ourselves */
  int o = 0;
  for (const wchar_t *f = fmt; *f && o < 500; f++) {
    if (*f != L'%') { buf[o++] = *f; continue; }
    f++;
    if (*f == L's') {
      const wchar_t *s = __builtin_va_arg(ap, const wchar_t *);
      if (!s) s = L"(null)";
      while (*s && o < 500) buf[o++] = *s++;
    } else if (*f == L'd' || *f == L'u' || *f == L'x') {
      unsigned v = __builtin_va_arg(ap, unsigned);
      wchar_t tmp[12]; int n = 0, neg = 0;
      unsigned base = (*f == L'x') ? 16 : 10;
      if (*f == L'd' && (int)v < 0) { neg = 1; v = (unsigned)(-(int)v); }
      do { unsigned d = v % base; tmp[n++] = (wchar_t)(d < 10 ? L'0' + d : L'a' + d - 10); v /= base; } while (v);
      if (neg) buf[o++] = L'-';
      while (n && o < 500) buf[o++] = tmp[--n];
    } else if (*f == L'%') {
      buf[o++] = L'%';
    } else if (!*f) {
      break;
    }
  }
  __builtin_va_end(ap);
  buf[o++] = L'\r'; buf[o++] = L'\n'; buf[o] = 0;
  OutputDebugStringW(buf);
  if (g_logfile != INVALID_HANDLE_VALUE) {
    char a[520]; int i;
    for (i = 0; i < o; i++) a[i] = buf[i] < 128 ? (char)buf[i] : '?';
    DWORD put; WriteFile(g_logfile, a, (DWORD)o, &put, 0); FlushFileBuffers(g_logfile);
  }
}

void *ihu_alloc(size_t n) { return LocalAlloc(LMEM_ZEROINIT, n); }
void ihu_free(void *p) { if (p) LocalFree(p); }

/* read a whole file into a new buffer (NUL-terminated); returns NULL on failure */
void *ihu_read_file(LPCWSTR path, DWORD *size)
{
  HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE) return 0;
  DWORD n = GetFileSize(h, 0), got = 0;
  if (n == 0xFFFFFFFFu) { CloseHandle(h); return 0; }
  BYTE *b = ihu_alloc(n + 2);
  if (b && !(ReadFile(h, b, n, &got, 0) && got == n)) { ihu_free(b); b = 0; }
  CloseHandle(h);
  if (b && size) *size = n;
  return b;
}

BOOL ihu_file_exists(LPCWSTR path) { return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES; }

/* start another program; returns TRUE if CreateProcessW succeeded */
BOOL ihu_spawn(LPCWSTR exe, LPWSTR args)
{
  PROCESS_INFORMATION pi;
  if (!CreateProcessW(exe, args, 0, 0, FALSE, 0, 0, 0, 0, &pi)) return FALSE;
  CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
  return TRUE;
}
