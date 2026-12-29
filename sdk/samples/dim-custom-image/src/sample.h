/* sample.h - what the files share */
#pragma once
#include <ihu/ihu.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef unsigned int u32;
typedef unsigned char u8;

/* a line in the log, with the seconds since the unit started in front */
#define LOG(f, ...) ihu_log(L"%u.%u " f, GetTickCount() / 1000u, GetTickCount() / 100u % 10u, ##__VA_ARGS__)

/* main.cpp */
extern wchar_t g_data[300];                          /* "\HDD3\Qt\0x000000DD\data\" */
extern wchar_t g_pictures[300];                      /* "\HDD3\Qt\0x000000DD\app\qml\pictures\" */
HANDLE dll_load(const wchar_t *name);
void *dll_function(HANDLE dll, const char *name);    /* with a line in the log if it is not there */
int keep(const wchar_t *path, const void *what, DWORD n);       /* 1: all of it is on the disk */
int picture_load(const wchar_t *path, u32 *to, int w, int h);   /* a PNG of exactly this size, by the unit's Qt */
int unpack(const u8 *from, int n, u8 *to, int cap);  /* by the unit's Qt; how many bytes came out */

/* display.c: the driver display */
enum { W = 640, H = 480 };
extern u32 display_sheet[W * H];                     /* what is to be shown is drawn here */
void display_changed(int row, int rows);             /* these rows of it are new */
int display_put(void);                               /* 1: the driver display shows it. 0: it does not work, and all is put back */
void display_close(void);                            /* the car's own map is back */
void display_repair(void);                           /* at the start: what a run that died has left on the display */
void display_crash(void);                            /* from the crash handler, on any thread */
extern const wchar_t *volatile display_note;         /* why it did not work */

/* show.c: the thread that shows what is chosen */
void show_start(void);
void show_ask(int what);                             /* 1, 2, 3: a picture; 4: the video; 0: nothing, the car's own map */
extern volatile int show_now, show_drives;           /* what is on the driver display; the car drives */
#ifdef __cplusplus
}
#endif
