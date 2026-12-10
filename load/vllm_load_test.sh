#!/usr/bin/env bash
# Load test for a single 16 GB NVIDIA GPU. NOT RUN by us: no such card was available. Run it on the target.
# Needs: Linux, CUDA, `pip install vllm` (tested commands follow the vLLM CLI: `vllm serve`, `vllm bench serve`).
# What it records: throughput, time to first token, inter-token latency, errors, at 1, 5, 10 and 20 concurrent requests.
# Peak GPU memory is sampled with nvidia-smi into gpu_mem.csv while the bench runs.
set -euo pipefail
MODEL="${MODEL:-Qwen/Qwen2.5-Coder-7B-Instruct-AWQ}"
PORT="${PORT:-8000}"
OUT="${OUT:-load_results}"
mkdir -p "$OUT"

vllm serve "$MODEL" --port "$PORT" --max-model-len 4096 --max-num-seqs 20 \
  --gpu-memory-utilization 0.90 --enable-prefix-caching > "$OUT/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true; kill $SMI 2>/dev/null || true' EXIT
until curl -sf "http://localhost:$PORT/v1/models" > /dev/null; do sleep 2; done

nvidia-smi --query-gpu=timestamp,memory.used,memory.total --format=csv -l 1 > "$OUT/gpu_mem.csv" &
SMI=$!

# Inputs close to the bench: a ~1,900-token shared system prompt (schema + definitions) and short outputs.
for C in 1 5 10 20; do
  vllm bench serve --model "$MODEL" --port "$PORT" \
    --dataset-name random --random-input-len 2000 --random-output-len 120 \
    --num-prompts $((C * 10)) --max-concurrency "$C" \
    --save-result --result-dir "$OUT" --result-filename "concurrency_${C}.json"
done
echo "Results in $OUT/ (one JSON per concurrency level, gpu_mem.csv for peak memory)."
