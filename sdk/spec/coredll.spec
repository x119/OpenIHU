@dll COREDLL.dll
# --- debug / time ---
void OutputDebugStringW(LPCWSTR s);
void NKDbgPrintfW(LPCWSTR fmt, ...);
void Sleep(DWORD ms);
DWORD GetTickCount(void);
DWORD GetLastError(void);
void SetLastError(DWORD e);
# --- files ---
HANDLE CreateFileW(LPCWSTR name, DWORD access, DWORD share, void *sa, DWORD disp, DWORD flags, HANDLE tmpl);
BOOL ReadFile(HANDLE h, void *buf, DWORD n, DWORD *got, void *ovl);
BOOL WriteFile(HANDLE h, const void *buf, DWORD n, DWORD *put, void *ovl);
DWORD SetFilePointer(HANDLE h, LONG dist, LONG *hi, DWORD method);
DWORD GetFileSize(HANDLE h, DWORD *hi);
BOOL FlushFileBuffers(HANDLE h);
BOOL DeleteFileW(LPCWSTR name);
BOOL CreateDirectoryW(LPCWSTR name, void *sa);
DWORD GetFileAttributesW(LPCWSTR name);
HANDLE FindFirstFileW(LPCWSTR pattern, WIN32_FIND_DATAW *fd);
BOOL FindNextFileW(HANDLE h, WIN32_FIND_DATAW *fd);
BOOL FindClose(HANDLE h);
BOOL CloseHandle(HANDLE h);
# --- processes / threads / sync ---
BOOL CreateProcessW(LPCWSTR image, LPWSTR cmd, void *psa, void *tsa, BOOL inherit, DWORD flags, void *env, LPCWSTR cwd, void *si, PROCESS_INFORMATION *pi);
BOOL TerminateProcess(HANDLE h, DWORD code);
BOOL GetExitCodeProcess(HANDLE h, DWORD *code);
HANDLE CreateThread(void *sa, DWORD stack, DWORD (*fn)(void *), void *arg, DWORD flags, DWORD *tid);
DWORD WaitForSingleObject(HANDLE h, DWORD ms);
DWORD WaitForMultipleObjects(DWORD n, const HANDLE *hs, BOOL all, DWORD ms);
HANDLE CreateEventW(void *sa, BOOL manual, BOOL initial, LPCWSTR name);
BOOL EventModify(HANDLE h, DWORD func);
HANDLE CreateMutexW(void *sa, BOOL owner, LPCWSTR name);
BOOL ReleaseMutex(HANDLE h);
HANDLE CreateFileMappingW(HANDLE file, void *sa, DWORD prot, DWORD hi, DWORD lo, LPCWSTR name);
void *MapViewOfFile(HANDLE map, DWORD access, DWORD offhi, DWORD offlo, DWORD n);
BOOL UnmapViewOfFile(const void *p);
# --- memory / modules ---
void *LocalAlloc(UINT flags, DWORD n);
void *LocalFree(void *p);
HANDLE LoadLibraryW(LPCWSTR name);
void *GetProcAddressW(HANDLE mod, LPCWSTR name);
BOOL FreeLibrary(HANDLE mod);
DWORD GetModuleFileNameW(HANDLE mod, LPWSTR out, DWORD n);
# --- registry ---
LONG RegOpenKeyExW(HANDLE key, LPCWSTR sub, DWORD opt, DWORD sam, HANDLE *out);
LONG RegCreateKeyExW(HANDLE key, LPCWSTR sub, DWORD res, LPWSTR cls, DWORD opt, DWORD sam, void *sa, HANDLE *out, DWORD *disp);
LONG RegQueryValueExW(HANDLE key, LPCWSTR name, DWORD *res, DWORD *type, void *data, DWORD *n);
LONG RegSetValueExW(HANDLE key, LPCWSTR name, DWORD res, DWORD type, const void *data, DWORD n);
LONG RegCloseKey(HANDLE key);
# --- strings ---
int wsprintfW(LPWSTR out, LPCWSTR fmt, ...);
int MultiByteToWideChar(UINT cp, DWORD flags, const char *s, int n, LPWSTR out, int outn);
# --- GWES windows ---
WORD RegisterClassW(const WNDCLASSW *wc);
HWND CreateWindowExW(DWORD exstyle, LPCWSTR cls, LPCWSTR title, DWORD style, int x, int y, int w, int h, HWND parent, HANDLE menu, HANDLE inst, void *param);
LRESULT DefWindowProcW(HWND w, UINT msg, WPARAM wp, LPARAM lp);
BOOL DestroyWindow(HWND w);
BOOL ShowWindow(HWND w, int cmd);
BOOL UpdateWindow(HWND w);
BOOL SetWindowPos(HWND w, HWND after, int x, int y, int cx, int cy, UINT flags);
BOOL SetForegroundWindow(HWND w);
BOOL InvalidateRect(HWND w, const RECT *r, BOOL erase);
BOOL GetMessageW(MSG *m, HWND w, UINT lo, UINT hi);
BOOL PeekMessageW(MSG *m, HWND w, UINT lo, UINT hi, UINT remove);
BOOL TranslateMessage(const MSG *m);
LRESULT DispatchMessageW(const MSG *m);
BOOL PostMessageW(HWND w, UINT msg, WPARAM wp, LPARAM lp);
void PostQuitMessage(int code);
UINT SetTimer(HWND w, UINT id, UINT ms, void *fn);
BOOL KillTimer(HWND w, UINT id);
int GetSystemMetrics(int idx);
HDC BeginPaint(HWND w, PAINTSTRUCT *ps);
BOOL EndPaint(HWND w, const PAINTSTRUCT *ps);
HDC GetDC(HWND w);
int ReleaseDC(HWND w, HDC dc);
HANDLE SetCursor(HANDLE c);
