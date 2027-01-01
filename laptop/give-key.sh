#!/bin/bash
# Gives the assistant on a laptop with Astrid OS the key of a provider, from a file with lines like NAME=key, and asks her something with it. The key is not shown, and is in no command line
#   laptop/give-key.sh openrouter .env OPENROUTER_KEY you@astrid
set -euo pipefail; P=${1:?Which provider? For example openrouter} F=${2:?Which file} N=${3:?Which name in it}; SSH=${SSH:-ssh ${4:?Which computer? For example you@astrid}}
[[ $P =~ ^[a-z0-9_]+$ ]] || { echo 'A provider has a name like openrouter'; exit 1; }
k=$(sed -nE "s/^[[:space:]]*(export[[:space:]]+)?$N[[:space:]]*=[[:space:]]*[\"']?([^\"'[:space:]]+).*/\2/p" "$F" | tail -1); [ -n "$k" ] || { echo "There is no $N in $F"; exit 1; }
printf '%s\n' "$k" | $SSH 'python3 -I -c "
import json, os, subprocess, sys
key, who = sys.stdin.readline().strip(), sys.argv[1]
def give(k):
    p = subprocess.Popen([\"/usr/lib/astrid/pipe\"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for l in p.stdout:
        r = json.loads(l)
        if r.get(\"up\"): p.stdin.write(json.dumps({\"id\": 1, \"method\": \"SetProviderKey\", \"args\": [who, k]}) + \"\n\"); p.stdin.flush()
        elif r.get(\"id\") == 1: p.kill(); return r.get(\"result\") is True
if not give(key): sys.exit(\"The key could not be saved\")
print(\"The key is saved. Asking her something...\", flush=True)
r = subprocess.run([\"astrid\", \"run\", \"Say in one short sentence that you are ready, and which model you are.\"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90, env={**os.environ, \"FREYA_SKIP_KEYCHAIN\": \"1\"})
print((r.stdout + r.stderr).replace(key, \"(key)\").strip()[-900:])
if r.returncode: give(\"\"); sys.exit(\"That did not work, so the key was taken out again\")
" '"$P"
