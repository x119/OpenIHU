/* OpenIHU SDK - main include. by X119 / OpenIHU. */
#pragma once
#include "ce.h"
#ifdef __cplusplus
extern "C" {
#endif

extern HINSTANCE ihu_instance;   /* set by crt0 */
extern LPWSTR    ihu_cmdline;

/* Your app's entry point (crt0 calls it). Return value = process exit code. */
int ihu_main(void);

void  ihu_log(LPCWSTR fmt, ...);        /* -> OutputDebugStringW (+ log file) */
void  ihu_log_to_file(LPCWSTR path);    /* also append log lines to this file */
void *ihu_alloc(size_t n);              /* zeroed */
void  ihu_free(void *p);
void *ihu_read_file(LPCWSTR path, DWORD *size);
BOOL  ihu_file_exists(LPCWSTR path);
BOOL  ihu_spawn(LPCWSTR exe, LPWSTR args);
size_t ihu_wcslen(const wchar_t *s);
void *memset(void *d, int c, size_t n);
void *memcpy(void *d, const void *s, size_t n);
void *memmove(void *d, const void *s, size_t n);
int memcmp(const void *a, const void *b, size_t n);
size_t strlen(const char *s);

/* Where things live on the IHU */
#define IHU_APL_DIR     L"\\SD2\\APL"             /* app partition (flash block 32141790 / USB load mode) */
#define IHU_OPENIHU_DIR L"\\SD2\\APL\\OpenIHU"    /* OpenIHU convention for our files */
#ifdef __cplusplus
}
#endif
