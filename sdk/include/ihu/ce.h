/* OpenIHU SDK - minimal Windows CE 7 (ARM) declarations for the Volvo SPA IHU.
 * Hand-written from the public Win32/CE API; no Microsoft or Volvo headers needed.
 * by X119 / OpenIHU. */
#pragma once
#ifdef __cplusplus
extern "C" {
#endif

#ifndef __cplusplus
typedef unsigned short wchar_t;
#endif
typedef unsigned char  BYTE;
typedef unsigned short WORD;
typedef unsigned long  DWORD;
typedef long           LONG;
typedef unsigned int   UINT;
typedef int            BOOL;
typedef void          *HANDLE;
typedef HANDLE         HWND, HDC, HINSTANCE;
typedef const wchar_t *LPCWSTR;
typedef wchar_t       *LPWSTR;
typedef unsigned int   WPARAM;
typedef long           LPARAM;
typedef long           LRESULT;
typedef unsigned int   size_t;
typedef unsigned int   ihu_f32bits;

static inline ihu_f32bits ihu_fbits(float f) { union { float f; ihu_f32bits u; } x; x.f = f; return x.u; }

#define TRUE  1
#define FALSE 0
#ifdef __cplusplus
#define NULL  __null
#else
#define NULL  ((void *)0)
#endif
#define INFINITE 0xFFFFFFFFu
#define INVALID_HANDLE_VALUE ((HANDLE)-1)
#define WAIT_OBJECT_0 0
#define WAIT_TIMEOUT  258

/* files */
#define GENERIC_READ   0x80000000u
#define GENERIC_WRITE  0x40000000u
#define FILE_SHARE_READ  1
#define FILE_SHARE_WRITE 2
#define CREATE_NEW 1
#define CREATE_ALWAYS 2
#define OPEN_EXISTING 3
#define OPEN_ALWAYS 4
#define FILE_ATTRIBUTE_NORMAL 0x80
#define FILE_ATTRIBUTE_DIRECTORY 0x10
#define FILE_BEGIN 0
#define FILE_END 2
#define INVALID_FILE_ATTRIBUTES 0xFFFFFFFFu

typedef struct { DWORD lo, hi; } FILETIME;
typedef struct {
  DWORD dwFileAttributes; FILETIME ftCreationTime, ftLastAccessTime, ftLastWriteTime;
  DWORD nFileSizeHigh, nFileSizeLow, dwOID; wchar_t cFileName[260];
} WIN32_FIND_DATAW;

typedef struct { HANDLE hProcess, hThread; DWORD dwProcessId, dwThreadId; } PROCESS_INFORMATION;

/* events: CE has no SetEvent export; it is EventModify(h, EVENT_SET) */
#define EVENT_PULSE 1
#define EVENT_RESET 2
#define EVENT_SET   3

/* memory mapping */
#define PAGE_READWRITE 4
#define FILE_MAP_ALL_ACCESS 0xF001F
#define LMEM_FIXED 0
#define LMEM_ZEROINIT 0x40

/* registry */
#define HKEY_LOCAL_MACHINE ((HANDLE)0x80000002)
#define HKEY_CURRENT_USER  ((HANDLE)0x80000001)
#define REG_SZ 1
#define REG_DWORD 4
#define KEY_ALL_ACCESS 0xF003F

/* GWES */
typedef struct { LONG left, top, right, bottom; } RECT;
typedef struct { LONG x, y; } POINT;
typedef struct { HWND hwnd; UINT message; WPARAM wParam; LPARAM lParam; DWORD time; POINT pt; } MSG;
typedef LRESULT (*WNDPROC)(HWND, UINT, WPARAM, LPARAM);
typedef struct {
  UINT style; WNDPROC lpfnWndProc; int cbClsExtra, cbWndExtra; HINSTANCE hInstance;
  HANDLE hIcon, hCursor, hbrBackground; LPCWSTR lpszMenuName, lpszClassName;
} WNDCLASSW;
typedef struct { HDC hdc; BOOL fErase; RECT rcPaint; BOOL fRestore, fIncUpdate; BYTE rgbReserved[32]; } PAINTSTRUCT;

#define WS_POPUP    0x80000000u
#define WS_VISIBLE  0x10000000u
#define WS_EX_TOPMOST 0x00000008u
#define WS_EX_NOACTIVATE 0x08000000u
#define SW_SHOW 5
#define SW_HIDE 0
#define HWND_TOPMOST ((HWND)-1)
#define SWP_NOSIZE 1
#define SWP_NOMOVE 2
#define SWP_SHOWWINDOW 0x40
#define SM_CXSCREEN 0
#define SM_CYSCREEN 1
#define PM_REMOVE 1

#define WM_CREATE      0x0001
#define WM_DESTROY     0x0002
#define WM_PAINT       0x000F
#define WM_CLOSE       0x0010
#define WM_QUIT        0x0012
#define WM_ERASEBKGND  0x0014
#define WM_KEYDOWN     0x0100
#define WM_KEYUP       0x0101
#define WM_TIMER       0x0113
#define WM_MOUSEMOVE   0x0200
#define WM_LBUTTONDOWN 0x0201
#define WM_LBUTTONUP   0x0202
#define WM_USER        0x0400
#define GET_X_LPARAM(lp) ((int)(short)((lp) & 0xFFFF))
#define GET_Y_LPARAM(lp) ((int)(short)(((DWORD)(lp) >> 16) & 0xFFFF))

#include "imports_coredll.h"

static inline BOOL SetEvent(HANDLE h)   { return EventModify(h, EVENT_SET); }
static inline BOOL ResetEvent(HANDLE h) { return EventModify(h, EVENT_RESET); }
#ifdef __cplusplus
}
#endif
