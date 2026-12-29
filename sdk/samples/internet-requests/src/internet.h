/* internet.h - requests to the internet and their answers (internet.c) */
#pragma once
#include <ihu/ihu.h>

#ifdef __cplusplus
extern "C" {
#endif
/* Both only on the main thread, the one with the Qt application. */

/* Start a request, for example (L"POST", L"https://example.com/posts", L"{\"title\":\"foo\"}"); without a body: L"".
 * https:// goes to port 443 and is encrypted (tls.c), http:// goes to port 80. Does nothing while a request is running. */
void internet_send(const wchar_t *method, const wchar_t *url, const wchar_t *body);
int internet_poll(void);                 /* Call it a few times a second after that, until it returns 0: finished */

extern const wchar_t *internet_status;   /* for the screen: what is happening, or how it ended */
extern const wchar_t *internet_response; /* the body of the answer, "" until there is one */
#ifdef __cplusplus
}
#endif
