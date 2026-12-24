// VELA resident T2 runner: loads model once, serves ASK requests on stdin/stdout
#include "llama.h"
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
#include <clocale>

static void batch_set_tokens(llama_batch_ext * batch, const llama_token * tokens, int32_t n_tokens, llama_pos pos_0) {
    llama_batch_ext_clear(batch);
    for (int32_t i = 0; i < n_tokens; ++i) {
        const int32_t idx = llama_batch_ext_add_token(batch, 0, tokens[i]);
        const llama_pos pos = pos_0 + i;
        llama_batch_ext_set_pos(batch, idx, &pos);
    }
    llama_batch_ext_set_output_logits(batch, n_tokens - 1, true);
}

int main(int argc, char ** argv) {
    std::setlocale(LC_NUMERIC, "C");
    std::string model_path;
    int threads = 8, n_ctx = 1024;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "-m") && i + 1 < argc) model_path = argv[++i];
        else if (!strcmp(argv[i], "-t") && i + 1 < argc) threads = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-c") && i + 1 < argc) n_ctx = atoi(argv[++i]);
    }
    if (model_path.empty()) { fprintf(stderr, "usage: llama-served -m model.gguf [-t threads] [-c ctx]\n"); return 2; }

    llama_backend_init();
    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    llama_model * model = llama_model_load_from_file(model_path.c_str(), mp);
    if (!model) { fprintf(stderr, "llama-served: failed to load model\n"); return 1; }
    const llama_vocab * vocab = llama_model_get_vocab(model);
    const char * tmpl = llama_model_chat_template(model, nullptr);
    fprintf(stderr, "llama-served: ready\n"); fflush(stderr);
    printf("READY\n"); fflush(stdout);

    char * line = nullptr; size_t cap = 0;
    while (getline(&line, &cap, stdin) > 0) {
        std::string req(line);
        while (!req.empty() && (req.back() == '\n' || req.back() == '\r')) req.pop_back();
        if (req == "QUIT") break;
        if (req.rfind("ASK\t", 0) != 0) { printf("ERR\tbad request\n"); fflush(stdout); continue; }
        size_t t1 = req.find('\t', 4);
        int n_predict = 64;
        std::string prompt;
        if (t1 == std::string::npos) { prompt = req.substr(4); }
        else { n_predict = atoi(req.substr(4, t1 - 4).c_str()); prompt = req.substr(t1 + 1); }

        llama_context_params cp = llama_context_default_params();
        cp.n_ctx = n_ctx; cp.n_batch = 512; cp.n_threads = threads; cp.n_threads_batch = threads; cp.no_perf = true;
        llama_context * ctx = llama_init_from_model(model, cp);
        if (!ctx) { printf("ERR\tctx\n"); fflush(stdout); continue; }

        std::string full = prompt;
        if (tmpl) {
            llama_chat_message msgs[1] = {{"user", prompt.c_str()}};
            int32_t need = llama_chat_apply_template(tmpl, msgs, 1, true, nullptr, 0);
            if (need > 0) { full.assign(need, '\0'); llama_chat_apply_template(tmpl, msgs, 1, true, full.data(), need); }
        }
        std::vector<llama_token> toks(full.size() + 8);
        int n = llama_tokenize(vocab, full.c_str(), (int32_t)full.size(), toks.data(), (int32_t)toks.size(), true, true);
        if (n < 0) { toks.resize(-n); n = llama_tokenize(vocab, full.c_str(), (int32_t)full.size(), toks.data(), (int32_t)toks.size(), true, true); }
        toks.resize(n);
        if (n >= n_ctx - 8) { toks.resize(n_ctx - 16); n = toks.size(); }

        llama_sampler_chain_params sp = llama_sampler_chain_default_params();
        sp.no_perf = true;
        llama_sampler * smpl = llama_sampler_chain_init(sp);
        llama_sampler_chain_add(smpl, llama_sampler_init_greedy());
        llama_batch_ext * batch = llama_batch_ext_init(ctx);
        batch_set_tokens(batch, toks.data(), (int32_t)toks.size(), 0);
        int n_tokens = (int32_t)toks.size(), n_pos = 0, n_decode = 0;
        std::string out;
        for (; n_pos + n_tokens < n_ctx - 1 && n_decode < n_predict; ) {
            if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) break;
            n_pos += n_tokens;
            llama_token id = llama_sampler_sample(smpl, ctx, -1);
            if (llama_vocab_is_eog(vocab, id)) break;
            char buf[256];
            int k = llama_token_to_piece(vocab, id, buf, sizeof(buf), 0, true);
            if (k > 0) out.append(buf, k);
            batch_set_tokens(batch, &id, 1, n_pos);
            n_tokens = 1; n_decode++;
        }
        // one-line response: escape newlines as \n literal
        std::string esc;
        for (char c : out) { if (c == '\n') esc += "\\n"; else if (c == '\r') {} else esc += c; }
        printf("OK\t%d\t%s\n", n_decode, esc.c_str()); fflush(stdout);
        llama_batch_ext_free(batch);
        llama_sampler_free(smpl);
        llama_free(ctx);
    }
    free(line);
    llama_model_free(model);
    return 0;
}
