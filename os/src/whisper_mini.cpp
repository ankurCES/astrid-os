// VELA T1 STT: static musl whisper runner (16 kHz mono PCM16 WAV -> text)
#include "whisper.h"
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
#include <clocale>

int main(int argc, char ** argv) {
    std::setlocale(LC_NUMERIC, "C");
    std::string model_path, wav_path;
    int threads = 4;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "-m") && i + 1 < argc) model_path = argv[++i];
        else if (!strcmp(argv[i], "-f") && i + 1 < argc) wav_path = argv[++i];
        else if (!strcmp(argv[i], "-t") && i + 1 < argc) threads = atoi(argv[++i]);
    }
    if (model_path.empty() || wav_path.empty()) { fprintf(stderr, "usage: whisper-mini -m model -f file.wav [-t threads]\n"); return 2; }
    FILE * f = fopen(wav_path.c_str(), "rb");
    if (!f) { fprintf(stderr, "whisper-mini: cannot open wav\n"); return 1; }
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    std::vector<unsigned char> buf(sz); if (fread(buf.data(), 1, sz, f) != (size_t)sz) { fclose(f); return 1; } fclose(f);
    size_t off = 12; size_t data_off = 44; size_t data_len = sz > 44 ? sz - 44 : 0;
    while (off + 8 <= (size_t)sz) {
        if (!memcmp(&buf[off], "data", 4)) { data_off = off + 8; data_len = sz - data_off; break; }
        unsigned int clen = buf[off+4] | (buf[off+5]<<8) | (buf[off+6]<<16) | ((unsigned)buf[off+7]<<24);
        off += 8 + clen + (clen & 1);
    }
    size_t n = data_len / 2;
    std::vector<float> pcm(n);
    const short * s = (const short *)(buf.data() + data_off);
    for (size_t i = 0; i < n; ++i) pcm[i] = s[i] / 32768.0f;

    whisper_context_params cp = whisper_context_default_params();
    whisper_context * ctx = whisper_init_from_file_with_params(model_path.c_str(), cp);
    if (!ctx) { fprintf(stderr, "whisper-mini: failed to load model\n"); return 1; }
    whisper_full_params wp = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    wp.n_threads = threads; wp.no_context = true; wp.single_segment = true;
    wp.print_special = false; wp.print_progress = false; wp.print_realtime = false; wp.print_timestamps = false;
    wp.no_timestamps = true; wp.suppress_blank = true; wp.suppress_nst = true; wp.n_max_text_ctx = 64;
    wp.language = "en"; wp.translate = false;
    const auto t0 = ggml_time_us();
    int rc = whisper_full(ctx, wp, pcm.data(), (int)pcm.size());
    const auto t1 = ggml_time_us();
    if (rc != 0) { fprintf(stderr, "whisper-mini: whisper_full failed %d\n", rc); whisper_free(ctx); return 1; }
    int ns = whisper_full_n_segments(ctx);
    for (int i = 0; i < ns; ++i) { const char * txt = whisper_full_get_segment_text(ctx, i); if (txt) printf("%s", txt); }
    printf("\n");
    fprintf(stderr, "[whisper-mini] %.2fs for %.2fs audio\n", (t1 - t0) / 1e6, (double)n / 16000.0);
    whisper_free(ctx);
    return 0;
}
