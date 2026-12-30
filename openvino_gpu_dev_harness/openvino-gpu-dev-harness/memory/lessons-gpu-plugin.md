# OpenVINO GPU plugin code

### L-GPU-01 Trace the implementation that is actually selected before designing
tags: FC, oneDNN, MLP, int4, impl-selection
Fact: Example (source fact at the time of writing; re-verify on the current branch): in LLM MLP blocks, gate/up/down are all compressed FullyConnected (u4 weights, grouped f16 scale, u8 zero-point); on XMX-capable (immad) GPUs they dispatch to oneDNN `jit:gemm`, there is no fused gate_up, and dynamic_quantize is skipped when M=1.
Action: Before designing, confirm from source and an execution trace which impl (oneDNN vs OCL/ocl_v2) and which fusions are really used for the target model and device; do not assume a fused or custom path exists.
Source: distilled from earlier harness runs (source fact)

### L-GPU-02 Hook points for a new ocl_v2 FC implementation
tags: ocl_v2, impl_manager, registry
Action: Implement `support_shapes`/`validate_impl`/`get_preferred_impl_type`. oneDNN comes before OCL in the registration order, so the new impl must be handled explicitly in the selection logic to be chosen. Restrict it to the intended device ids, shapes and M==1 as designed; with dynamic-shape models M is only known at runtime, so a shape-agnostic path is needed; keep an env switch and a fallback. Scope: a new impl that must win over oneDNN for specific shapes; for ordering among OCL/ocl_v2 impls of the same primitive see L-GPU-10.
Source: distilled from earlier harness runs (implementation reports)

### L-GPU-03 Feature switches and the model cache
tags: env-switch, model-cache
Symptom: An env switch read when the model cache is exported is not re-evaluated at import: if the switch was OFF at export and the env is not set at import, it stays OFF (and vice versa the exported choice sticks).
Action: Document this behavior in the docs and the report; for release-internal switches use env variables and state how they interact with the model cache.
Source: distilled from earlier harness runs

### L-GPU-04 Write the applicability limits down
tags: scope, limitation
Action: When a new path only applies to specific devices (device id), shapes, dynamic-shape models only or M==1, write these limits into the "Known limitations" section; note explicitly which model types (e.g. static-shape models) will not hit the path.
Source: distilled from earlier harness runs

### L-GPU-05 OpenCL in_order streams: cross-queue (bcs/ccs) sync and delayed flush pitfalls
tags: ocl_stream, bcs, ccs, event, sync, async-copy
Symptom: The default in_order compute stream uses SyncMethods::none: ocl_stream::enqueue_kernel ignores deps events and returns an empty event when is_output=false, and the network only flushes automatically every 16 primitives, so cross-queue DMA and compute got out of sync or the main thread waited idly.
Action: Synchronize a bcs copy stream with the ccs compute stream explicitly with `stream.enqueue_barrier(wait_events)`; in the final stage that consumes a slot pass `needs_completion_event=true` to obtain a real read-done event; call `stream.flush()` right after each asynchronous primitive. Before network destruction, flush the main stream, then join background threads and finish the copy stream.
Source: distilled from earlier harness runs (design and implementation reports)

### L-GPU-06 Compile-time reorder copies of FC decompression scale/zero-point
tags: memory, compile, prepare_quantization, propagate_constants, scale, zp
Symptom: prepare_quantization inserts bfyx→fbyx/byfx reorders for grouped scale/zero-point constants (transpose_b_scale/zp), and propagate_constants executes them in a one-off internal network; the new copies coexist with the originals held by the topology until cleanup_build, and after release they may stay in the driver cache, becoming a resident footprint for the whole process.
Action: When analyzing compile-time transients from constant transformations, first look at the Parameter statistics in the net_id:0 memory pool dump. One fix pattern for usm_device constants owned by a single FC: read back into a usm_host staging buffer, reorder on the host (e.g. `ov::reference::reshape`), allocate a new usm_device buffer, `attach_memory(new, false)` on the same data node, sync the topology's prim→mem mapping, release the old buffer immediately, and keep the weightless-cache apply_reorder record. Validate with both memory scopes (L-PERF-10), bit-exact logits and a performance A/B.
Source: distilled from earlier harness runs (measured)

### L-GPU-07 memory_pool dynamic slots are non-monotonic; runtime-skippable ops
tags: memory_pool, shape_predictor, preallocation, DynamicQuantize, reclaim
Symptom: In the non-padded pool the slot size is decided by the first requester; later requesters must satisfy 0.5*slot < req ≤ slot with no dependency conflict. Shrinking the request of one output can push it out of a shared slot into a new one, so the total grows (a counterexample of shrinking then re-growing a request added a whole extra slot). Runtime-skippable ops such as DynamicQuantize are skipped during decode and do not update ShapePredictor history, so they end up in a different prediction mode than the FC sharing their slot. Release points are scattered across many ops' update_output_memory.
Action: Any optimization of the form "shrink part of the output preallocation / reclaim and later re-request at the old size" must prove at the pool level that it does not split slots, otherwise it is NO-GO. Simulate at least 3 rounds of requests; grep release_memory first to list all release points; build counterexamples with lengths that are multiples of 8 to avoid FC fake alignment. Reclaim of large buffers followed by a 1.1x re-preallocation can be strongly amplified in fdinfo; verify with OV_GPU_OUTPUT_RECLAIM_MIN_SIZE. OV_GPU_SHAPE_PREDICTOR_SETTINGS cannot be set through env. The right direction for a fix is a pool-level (required, preferred) soft preallocation.
Source: distilled from earlier harness runs (design reviews)

### L-GPU-08 Non-blocking USM free and the risk of releasing old KV buffers early on growth
tags: kv_cache, read_value, usm, event, marker, SDPA, UAF
Symptom: The plugin frees USM with a host-side, non-blocking clMemFreeINTEL (when the last memory::ptr is destroyed); in an in-order queue the kernel out_event is an empty event whose is_set is always true; during multi-round SDPA KV growth the old KV (held only by read_value _outputs until the next inference) coexists in full with the new KV; release_variable clears all ports (for compressed KV including scale/zp).
Action: Releasing a buffer early while an enqueued kernel still reads it requires `enqueue_marker` to get a real event, a flush, and a wait; never rely on the kernel event or reset right after enqueue. Polling for completion does not help the peak (the host runs ahead). Small freed blocks go into the driver cache and cannot be reused by a large block in the same round, so the device-level gain is uncertain. Before starting such work, run a zero-code ballast pressure pre-check (proceed only if the difference in tolerable occupancy is meaningful); if both attempts fail, revert completely and leave no dead code.
Source: distilled from earlier harness runs (design reviews and measured)

### L-GPU-09 PA models with 4-bit weights already use a u4 KV cache by default
tags: kv_cache, u4, PA, baseline, execution_config
Symptom: Research and industry comparisons defaulted to an f16 KV cache as the baseline; in practice, PA (paged attention) models with 4-bit weights automatically select a u4 KV cache (key BY_CHANNEL with token groups, value BY_TOKEN), and u8 is actually slower and uses more memory.
Action: For KV-compression work use the u4 default as the main A/B baseline and report f16/u8 separately. Confirm the actual KV precision at the start via the execution_config.kv_cache_* unit tests, the count of u4 Consts in the IR, or the memory difference (0.5 B × layers × KV heads × head dim × 2 × tokens). The llm_bench verbose log does not print the KV precision and cannot be used as evidence.
Source: distilled from earlier harness runs (source fact + measured)

### L-GPU-10 Unit tests that force an impl skip validate_impl; register new ocl_v2 impls after existing ones
tags: registry, impl_manager, ocl_v2, tests, forced_impl
Symptom: When a new impl was registered before the existing default impl (e.g. before PagedAttentionOpt), existing unit tests that force the OCL impl skipped validation and took the first registered entry, causing regression failures.
Action: Register the new impl after the existing default impl and let the existing impl's validate_impl reject the new layout to route correctly; add guards in the new impl's constructor; judge regressions by diffing the set of passing tests against the baseline (e.g. with `comm`). Scope: ordering among OCL/ocl_v2 impls of one primitive; to make a new impl win over oneDNN for specific shapes see L-GPU-02.
Source: distilled from earlier harness runs (implementation reports)
