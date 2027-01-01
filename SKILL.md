---
name: invokeai-image-generation
description: Generate, transform and upscale images through a local InvokeAI instance using the mcp-server-invokeai MCP server. Use when a user asks to create an image from a prompt, restyle an existing image (img2img), upscale an image, or check available models and the InvokeAI queue.
---

# InvokeAI Image Generation

Uses the tools of `mcp-server-invokeai` (InvokeAI REST API, default `http://127.0.0.1:9090`).

## Workflow

1. `list_models` (`model_type`: main, vae, lora, controlnet, ip_adapter, embedding, spandrel_image_to_image) to find a `model_key` when the user wants a specific model; omit it to use the default.
2. `generate_image` for text-to-image; `img2img` to transform an existing image; `upscale_image` to enlarge one.
3. Results return an `image_name` that can be passed as `image_path` to `img2img`/`upscale_image` to chain steps.
- To follow the layout, edges or pose of a picture, pass `controlnets` to `generate_image`/`img2img`: `preprocess` `depth` keeps a scene (e.g. between video keyframes), `canny` follows a sketch, `openpose` copies a person's pose. The ControlNet must match the main model's base and the preprocessing.
- To keep the likeness of a face (or the content of a reference picture), pass `ip_adapters` to `generate_image`/`img2img` with an adapter from `list_models` (`ip_adapter`) of the main model's base; start with `weight` 0.6 and crop the face picture around the face.
- `generate_video` animates a start image (`last_image_path` adds the last frame and uses LTX-2.5); it only queues the job (many minutes), so collect it later with `get_generation_result` and never queue it twice.
- `upload_image` returns an `image_name` for a file that is not on the server's disk: give `image_url` (a public http(s) link the server downloads itself, up to 20 MiB) or, for a small image, `data_base64` with `sha256`.
4. If a generation answers that it is still running, call `get_generation_result` with the returned `batch_id` (repeat while pending); do not start a new generation. A finished video shows a preview; do not ask for `include_media="inline"` unless the whole file is needed, and read the `invokeai://` resource to get the file.
5. `get_queue_status` if a job seems stuck.

## Notes

- Generation can take minutes; start with small sizes/steps (512px, 20-30 steps) when iterating.
- Local file paths must be inside `$HOME`, the temp dir or `INVOKEAI_UPLOAD_ROOT`, and be png/jpg/webp.
- With `INVOKEAI_READ_ONLY=true` only `list_models`, `get_queue_status` and `get_generation_result` exist.
- Image tools are CREATE operations: each call enqueues a job and saves a new image,
  without replacing the original. Listing/status tools are READ_ONLY.
- Use `mcp-server-invokeai` or `python -m mcp_server_invokeai` over stdio.
- If output is truncated, narrow the request. Do not retry generation blindly:
  a timeout or missing output can still leave a job/image in InvokeAI.
  Slow GPU: long jobs are reported as pending and fetched with `get_generation_result`; one call waits at most `INVOKEAI_MAX_WAIT_SECONDS` (25 s), so repeat `get_generation_result`. Pass an `idempotency_key` to make a retry safe (refused if InvokeAI lacks the receipt API; then call without it and do not repeat blindly).
