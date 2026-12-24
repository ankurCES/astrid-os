#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int is_water(int r,int g,int b){ return (b > r + 12 && g > r + 5 && b > 150); }
static int is_road(int r,int g,int b){ int mx=r>g?(r>b?r:b):(g>b?g:b); int mn=r<g?(r<b?r:b):(g<b?g:b);
    if (mx - mn <= 8 && mn >= 236) return 1;
    if (r > 220 && g < r - 25 && b < g - 20) return 1;
    return 0; }
static void sweep(const unsigned char *m, unsigned char *out, int S, int MIN) {
    for (int y = 0; y < S; y++) { int run = 0;
        for (int x = 0; x <= S; x++) { int v = (x < S) ? m[y*S+x] : 0;
            if (v) run++; else { if (run >= MIN) for (int k = x - run; k < x; k++) out[y*S+k]++; run = 0; } } }
    for (int x = 0; x < S; x++) { int run = 0;
        for (int y = 0; y <= S; y++) { int v = (y < S) ? m[y*S+x] : 0;
            if (v) run++; else { if (run >= MIN) for (int k = y - run; k < y; k++) out[k*S+x]++; run = 0; } } }
    for (int dir = 0; dir < 2; dir++) {
        for (int start = -S + 1; start < S; start++) { int run = 0; int ys[2000], xs[2000];
            for (int t = 0; t <= S; t++) { int y = t; int x = dir == 0 ? (t - start) : (start - t);
                int v = (y < S && x >= 0 && x < S) ? m[y*S+x] : 0;
                if (v) { if (run < 2000) { ys[run] = y; xs[run] = x; } run++; }
                else { if (run >= MIN) for (int k = 0; k < run && k < 2000; k++) out[ys[k]*S+xs[k]]++; run = 0; } } } }
}
int main(int argc, char **argv){
    if (argc < 11) { fprintf(stderr, "usage: vela-tilemap out.txt tile0..tile8\n"); return 2; }
    const int S = 768; unsigned char *img = calloc((size_t)S*S*3, 1);
    for (int t = 0; t < 9; t++) {
        int w,h,n; unsigned char *d = stbi_load(argv[2+t], &w, &h, &n, 3);
        if (!d) continue;
        int ox = (t % 3) * 256, oy = (t / 3) * 256;
        for (int y = 0; y < 256; y++) for (int x = 0; x < 256; x++) {
            int sx = x * w / 256, sy = y * h / 256;
            unsigned char *p = d + (sy * w + sx) * 3;
            unsigned char *q = img + ((oy + y) * S + (ox + x)) * 3;
            q[0] = p[0]; q[1] = p[1]; q[2] = p[2];
        }
        stbi_image_free(d);
    }
    unsigned char *R = calloc(S*S, 1), *Wt = calloc(S*S, 1);
    for (int y = 0; y < S; y++) for (int x = 0; x < S; x++) {
        unsigned char *p = img + (y*S+x)*3;
        if (is_water(p[0], p[1], p[2])) Wt[y*S+x] = 1;
        else if (is_road(p[0], p[1], p[2])) R[y*S+x] = 1;
    }
    unsigned char *T = calloc(S*S, 1), *TH = calloc(S*S, 1), *K = calloc(S*S, 1);
    sweep(R, T, S, 4);
    for (int i = 0; i < S*S; i++) TH[i] = T[i] >= 2 ? 1 : 0;
    sweep(TH, K, S, 8);
    free(T); free(TH); free(R);
    enum { COLS = 66, ROWS = 40 };
    static char mask[40][66];
    for (int r = 0; r < ROWS; r++) {
        int y0 = r * S / ROWS, y1 = (r + 1) * S / ROWS;
        for (int c = 0; c < COLS; c++) {
            int x0 = c * S / COLS, x1 = (c + 1) * S / COLS;
            int road = 0, water = 0, tot = 0;
            for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) { tot++;
                if (Wt[y*S+x]) water++; else if (K[y*S+x]) road++; }
            if (water * 100 >= tot * 35) mask[r][c] = 2;
            else if (road >= 1) mask[r][c] = 1;
            else mask[r][c] = 0;
        }
    }
    char out[40][67];
    for (int r = 0; r < ROWS; r++) {
        for (int c = 0; c < COLS; c++) {
            char ch = ' ';
            if (mask[r][c] == 2) ch = '~';
            else if (mask[r][c] == 1) {
                int L = c > 0 && mask[r][c-1] == 1, Rr = c < COLS-1 && mask[r][c+1] == 1;
                int U = r > 0 && mask[r-1][c] == 1, D = r < ROWS-1 && mask[r+1][c] == 1;
                int UL = r > 0 && c > 0 && mask[r-1][c-1] == 1, UR = r > 0 && c < COLS-1 && mask[r-1][c+1] == 1;
                int DL = r < ROWS-1 && c > 0 && mask[r+1][c-1] == 1, DR = r < ROWS-1 && c < COLS-1 && mask[r+1][c+1] == 1;
                if ((L || Rr) && (U || D)) ch = '+';
                else if (L || Rr) ch = '-';
                else if (U || D) ch = '|';
                else if ((UL && DR) && !(UR || DL)) ch = '\\';
                else if ((UR && DL) && !(UL || DR)) ch = '/';
                else if (UL || UR || DL || DR) ch = (UL || DR) ? '\\' : '/';
                else ch = '.';
            }
            out[r][c] = ch;
        }
        out[r][COLS] = 0;
    }
    out[ROWS / 2][COLS / 2] = '@';
    FILE *f = fopen(argv[1], "w");
    if (!f) return 1;
    for (int r = 0; r < ROWS; r++) { int n = strlen(out[r]); while (n > 0 && out[r][n-1] == ' ') out[r][--n] = 0; fprintf(f, "%s\n", out[r]); }
    fprintf(f, "\nlegend: @ you   - | / \\ + roads   ~ water   o nearby places\n");
    fclose(f); free(img); free(Wt); free(K); return 0;
}
