/* lzss.c - the encoder of deploy-vbf.py (lzss_compress) in C, for the PC: the WAD takes Python minutes.
 * Same format, byte for byte the same output; deploy-vbf.py reads every file back with its own decoder. */
#include <stdio.h>
#include <stdlib.h>
#define N 1024
static unsigned long long acc;
static int nb;
static FILE *out;
static void bits(unsigned v, int n) { acc = (acc << n) | v; nb += n; while (nb >= 8) { putc((int)(acc >> (nb - 8)) & 255, out); nb -= 8; } }
int main(int argc, char **argv)
{
  static int head[65536], prev[N];
  FILE *in = argc == 3 ? fopen(argv[1], "rb") : 0;
  if (!in || !(out = fopen(argv[2], "wb"))) return 2;
  fseek(in, 0, SEEK_END);
  int n = (int)ftell(in);
  rewind(in);
  unsigned char *s = malloc((size_t)n + 1);
  if (!s || fread(s, 1, (size_t)n, in) != (size_t)n) return 1;
  for (int i = 0; i < 65536; i++) head[i] = -1;
  for (int p = 0; p < n; ) {
    int best = 0, at = 0, adv = 1;
    if (p + 1 < n) {
      int most = n - p < 17 ? n - p : 17;
      for (int c = head[s[p] | s[p + 1] << 8], tries = 0; c >= 0 && p - c <= 1000 && tries < 64; tries++) {
        if ((c + 1) & (N - 1)) {
          int l = 0;
          while (l < most && s[c + l] == s[p + l]) l++;
          if (l > best) { best = l; at = c; if (l == most) break; }
        }
        if (prev[c & (N - 1)] >= c) break;
        c = prev[c & (N - 1)];
      }
    }
    if (best >= 2) { bits((unsigned)((at + 1) & (N - 1)) << 4 | (unsigned)(best - 2), 15); adv = best; }
    else bits(0x100u | s[p], 9);
    for (; adv; adv--, p++) if (p + 1 < n) { int k = s[p] | s[p + 1] << 8; prev[p & (N - 1)] = head[k]; head[k] = p; }
  }
  bits(0, 11);
  if (nb) putc((int)(acc << (8 - nb)) & 255, out);
  return fclose(out) ? 1 : 0;
}
