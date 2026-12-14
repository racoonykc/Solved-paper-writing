# Speculative Latent Decoding for Low-Latency Edge Transformers

## Core Idea
Large transformer models suffer from memory-bandwidth bottlenecks during autoregressive decoding on edge GPUs. We propose **SpecLatent** (**Spec**ulative **Latent** Verification), which drafts candidate tokens inside a compressed low-rank latent state and verifies blocks in parallel without materializing full KV caches for rejected branches.

## Key Experimental Numbers
- Benchmark suites: GSM8K, HumanEval, MT-Bench on Llama-3-8B and Qwen2.5-7B (INT4 / FP16).
- Speedup: 2.34x wall-clock token throughput on RTX 4090 and 2.18x on Jetson Orin AGX with 0.0% accuracy degradation (lossless rejection sampling).
- Memory overhead: +3.1% peak VRAM compared to +18.4% for standard draft-model speculative decoding.
- Ablation: removing latent KV sharing drops speedup from 2.34x to 1.61x; disabling adaptive draft horizon drops acceptance rate from 78.4% to 61.2%.
- Failure boundary: on high-entropy creative writing (temperature > 1.2), average accepted draft length drops from 4.6 tokens to 1.8 tokens, reducing net speedup to 1.19x.
