// vela-words <model> [languages]: turns short pieces of sound into text, one line for each, for as long as it is fed.
// The text is in the language spoken when that is English or one of the languages given (es,fr), otherwise translated to English: this model writes well but translates badly.
// in: number of samples (4 bytes), then the samples (16 kHz, 16 bit). out: language, a tab, the text (empty when it was not clearly speech).
// Nothing is written anywhere. It keeps to the six slow cores at the lowest priority, so the phone stays as quick as without it.
#include "whisper.h"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <sched.h>
#include <string>
#include <sys/resource.h>
#include <vector>
int main(int argc, char **argv) {
    if (argc < 2) return 2;
    cpu_set_t slow; CPU_ZERO(&slow); for (int i = 0; i < 6; i++) CPU_SET(i, &slow); sched_setaffinity(0, sizeof slow, &slow); setpriority(PRIO_PROCESS, 0, 19);
    whisper_log_set([](enum ggml_log_level, const char *, void *) {}, nullptr); auto cp = whisper_context_default_params(); cp.use_gpu = false;
    whisper_context *c = whisper_init_from_file_with_params(argv[1], cp); if (!c) return 1; bool many = whisper_is_multilingual(c); uint32_t n; std::string own = std::string(",en,") + (argc > 2 ? argv[2] : "") + ",";
    while (fread(&n, 4, 1, stdin) == 1 && n > 0 && n <= 16000 * 30) {
        std::vector<int16_t> s(n); if (fread(s.data(), 2, n, stdin) != n) break; std::vector<float> f(std::max(n, 17600u)); for (uint32_t i = 0; i < n; i++) f[i] = s[i] / 32768.0f; std::fill(s.begin(), s.end(), 0);
        auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY); p.n_threads = 4; p.language = many ? "auto" : "en"; p.translate = false; p.no_context = true; p.single_segment = true; p.no_timestamps = true; p.suppress_blank = true; p.suppress_nst = true; p.temperature_inc = 0; p.max_tokens = 60; p.print_progress = p.print_realtime = p.print_timestamps = p.print_special = false;
        p.audio_ctx = std::min(1500u, n / 320 + 128); // half the work for half the sound
        int bad = whisper_full(c, p, f.data(), (int)f.size()); const char *lang = many && !bad ? whisper_lang_str(whisper_full_lang_id(c)) : "en"; if (!bad && many && own.find(std::string(",") + lang + ",") == std::string::npos) { p.language = lang; p.translate = true; bad = whisper_full(c, p, f.data(), (int)f.size()); }
        std::string t; if (!bad) for (int i = 0; i < whisper_full_n_segments(c); i++) {
            double sure = 0; int k = whisper_full_n_tokens(c, i), m = 0; for (int j = 0; j < k; j++) if (whisper_full_get_token_id(c, i, j) < whisper_token_eot(c)) { sure += whisper_full_get_token_p(c, i, j); m++; }
            if (m > 0 && sure / m > 0.45 && whisper_full_get_segment_no_speech_prob(c, i) < 0.6) t += whisper_full_get_segment_text(c, i); }
        for (char &x : t) if ((unsigned char)x < 32) x = ' '; printf("%s\t%s\n", lang, t.c_str()); fflush(stdout); std::fill(t.begin(), t.end(), 0); std::fill(f.begin(), f.end(), 0);
    }
    whisper_free(c);
}
