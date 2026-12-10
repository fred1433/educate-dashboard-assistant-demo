"""Calculated (not measured) GPU memory budget for a 16 GiB GPU: weights + KV cache for N concurrent sequences.

Inputs are the published config.json of each model (saved in results/model_cards/) and the size of the
4-bit AWQ safetensors files on Hugging Face. Scenario: 20 sequences held at once, 4,096 tokens each, fp16 KV cache.
Not modelled: CUDA context, activations, CUDA graphs, fragmentation. A configured memory budget of 90%
(vLLM's gpu_memory_utilization=0.9, set explicitly) is shown as a line. Nothing here was run on a GPU.
Quality was measured with MLX 4-bit weights on a Mac; this budget uses the AWQ 4-bit files a vLLM server would load.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIB = 1024 ** 3
USERS, CTX = 20, 4096

MODELS = [
    {"name": "Qwen2.5-Coder-7B-Instruct", "config": "Qwen_Qwen2.5-Coder-7B-Instruct.config.json",
     "weights_repo": "Qwen/Qwen2.5-Coder-7B-Instruct-AWQ", "weights_bytes": 5570829760, "weights_note": "official AWQ 4-bit"},
    {"name": "Qwen3.5-4B", "config": "Qwen_Qwen3.5-4B.config.json",
     "weights_repo": "cyankiwi/Qwen3.5-4B-AWQ-4bit", "weights_bytes": 4040461440, "weights_note": "community AWQ 4-bit, includes the vision encoder"},
    {"name": "Qwen3-8B", "config": "Qwen_Qwen3-8B.config.json",
     "weights_repo": "Qwen/Qwen3-8B-AWQ", "weights_bytes": 6098581864, "weights_note": "official AWQ 4-bit (reference point, not benched)"},
]


def budget(m):
    c = json.load(open(ROOT / "results/model_cards" / m["config"]))
    t = c.get("text_config", c)
    head_dim = t.get("head_dim") or t["hidden_size"] // t["num_attention_heads"]
    types = t.get("layer_types") or ["full_attention"] * t["num_hidden_layers"]
    full = types.count("full_attention")
    linear = len(types) - full
    kv_per_token = 2 * full * t["num_key_value_heads"] * head_dim * 2  # K and V, fp16
    kv = kv_per_token * USERS * CTX
    state = 0
    if linear:
        ssm_bytes = 4 if t.get("mamba_ssm_dtype", "float32") == "float32" else 2
        rec = linear * t["linear_num_value_heads"] * t["linear_key_head_dim"] * t["linear_value_head_dim"] * ssm_bytes
        conv_dim = 2 * t["linear_num_key_heads"] * t["linear_key_head_dim"] + t["linear_num_value_heads"] * t["linear_value_head_dim"]
        conv = linear * conv_dim * (t["linear_conv_kernel_dim"] - 1) * 2
        state = (rec + conv) * USERS
    total = m["weights_bytes"] + kv + state
    return {**m, "full_attention_layers": full, "linear_attention_layers": linear, "kv_heads": t["num_key_value_heads"],
            "head_dim": head_dim, "kv_bytes_per_token": kv_per_token, "weights_gib": round(m["weights_bytes"] / GIB, 2),
            "kv_cache_gib": round(kv / GIB, 2), "linear_state_gib": round(state / GIB, 2), "total_gib": round(total / GIB, 2),
            "fits_16gib": total < 16 * GIB, "under_configured_0.9": total < 0.9 * 16 * GIB}


def main():
    out = {"scenario": f"{USERS} sequences x {CTX} tokens, fp16 KV cache, 16 GiB card",
           "status": "calculated from config.json, not measured", "models": [budget(m) for m in MODELS]}
    json.dump(out, open(ROOT / "results/memory_budget.json", "w"), indent=1)
    for m in out["models"]:
        print(f"{m['name']:28} weights {m['weights_gib']:5.2f}  KV {m['kv_cache_gib']:5.2f}  state {m['linear_state_gib']:4.2f}  total {m['total_gib']:5.2f} GiB  under 14.4 GiB: {m['under_configured_0.9']}")


if __name__ == "__main__":
    main()
