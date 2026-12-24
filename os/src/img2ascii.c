#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_STATIC
#include "stb_image.h"
#include <stdio.h>
#include <stdlib.h>
static const char *CH = " .:-=+*#%@";
int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: img2ascii <image> [cols]\n"); return 2; }
    int cols = argc > 2 ? atoi(argv[2]) : 66;
    if (cols < 16) cols = 16; if (cols > 140) cols = 140;
    int w, h, n; unsigned char *d = stbi_load(argv[1], &w, &h, &n, 0);
    if (!d) { fprintf(stderr, "decode failed: %s\n", stbi_failure_reason()); return 1; }
    int rows = (int)((double)h * cols / w * 0.5); if (rows < 4) rows = 4; if (rows > 80) rows = 80;
    double minl = 255, maxl = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        unsigned char *p = d + (y * w + x) * n;
        double l = n >= 3 ? 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] : p[0];
        if (l < minl) minl = l; if (l > maxl) maxl = l;
    }
    if (maxl - minl < 8) { maxl = minl + 1; }
    for (int r = 0; r < rows; r++) {
        char line[160]; int c = 0;
        for (int x = 0; x < cols; x++) {
            int x0 = x * w / cols, x1 = (x + 1) * w / cols; if (x1 <= x0) x1 = x0 + 1;
            int y0 = r * h / rows, y1 = (r + 1) * h / rows; if (y1 <= y0) y1 = y0 + 1;
            double sum = 0; int cnt = 0;
            for (int yy = y0; yy < y1 && yy < h; yy++) for (int xx = x0; xx < x1 && xx < w; xx++) {
                unsigned char *p = d + (yy * w + xx) * n;
                double l = n >= 3 ? 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] : p[0];
                sum += l; cnt++;
            }
            double l = cnt ? sum / cnt : 0;
            double norm = (l - minl) / (maxl - minl); if (norm < 0) norm = 0; if (norm > 1) norm = 1;
            line[c++] = CH[(int)(norm * 9.999)];
        }
        while (c > 0 && line[c - 1] == ' ') c--;
        line[c] = 0; puts(line);
    }
    stbi_image_free(d); return 0;
}
