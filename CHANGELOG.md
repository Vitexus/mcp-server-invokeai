# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- `invokeai-video` skill: measured render times, waiting guidance, start-frame model
  choice and publishing a video to Mastodon.

### Added
- `generate_video`: LTX-2.5 (`model="ltx-2.5"`) with sound and an optional last frame
  (`last_image_path`, which selects the model by itself). `fps` now defaults by model
  (16 for Wan 2.2, 24 for LTX-2.5).
- `ip_adapters` in `generate_image` and `img2img` (up to 3 reference pictures, e.g. a
  face) and `ip_adapter` in `list_models`.
- `get_generation_result` adds the latest intermediate frame to the answer about a
  running job, when InvokeAI has a preview of it (not with `include_media="none"`).
- `upload_image`: send an image (base64, optional `sha256`) from the client and get its
  `image_name` for `generate_video`, `img2img` and `upscale_image`.
- `upload_image` `image_url`: the server downloads an image (up to 20 MiB) from a public
  http(s) address itself, for clients that cannot put a whole file into a tool call.
  Only public addresses are fetched (also after DNS and redirects); `INVOKEAI_URL_UPLOAD`
  switches it off.
- A still-running job reports the current step's percentage, the running time and,
  for videos, a rough time left based on finished ones.
- Optional temporary download links for finished videos switched on by the operator in
  `/etc/mcp-server-invokeai/share.json`.
  Only MP4 files are published, links are reused per account, 2 GiB in total.
- Finished videos come with a preview picture (frames via `ffmpeg`, otherwise
  InvokeAI's thumbnail) and a `resource_link`.
- `include_media` (`preview`, `inline`, `none`) on `get_generation_result` and
  `generate_video`; `INVOKEAI_MAX_INLINE_BYTES` (default 512 KiB).
- `INVOKEAI_MAX_RESPONSE_BYTES` (default 960 KiB): one budget for a whole tool or
  `resources/read` response, below the client's 1 MiB limit per SSE event.
- Resources `invokeai://videos/{video_name}` and `invokeai://images/{image_name}`;
  image results link to them.
- `INVOKEAI_MAX_WAIT_SECONDS` (default 25) limits how long one call waits, so no
  proxy or client on the way cuts it off; `wait_seconds` is shortened to it.
- MCP progress notifications while waiting, when the client sends a `progressToken`.
- `idempotency_key` on `generate_video`, `generate_image`, `img2img` and
  `upscale_image`: a repeated call never queues a second job.
- Every answer about a batch names its `batch_id` and says whether to queue it
  again; an unknown `batch_id` is reported instead of staying "running".

### Fixed
- Clients holding the tool list of an older release no longer fail with "has an
  output schema but did not return structured content" (the job was queued, the
  `batch_id` was lost): `generate_video`, `generate_image`, `img2img` and
  `upscale_image` publish the `{"result": string}` output schema again and always
  return matching `structuredContent`.
- Inline video and resources no longer exceed the client's 1 MiB SSE event limit
  ("SSE stream ended without a response"); large image resources are downscaled.
- InvokeAI without the enqueue receipt API: no `idempotency_key` is sent, and a
  caller's key is refused instead of silently guaranteeing nothing (or every job
  failing with HTTP 422). HTTP 429 from enqueue is explained.
- Errors now say why: a missing model, InvokeAI's `detail` on a failed request
  and the queue item's error on a failed generation, instead of the generic
  "Error calling tool".
- Large images no longer break the client's 1 MiB event limit: the inline
  image is a JPEG preview (longest side 1024 px), the URL still serves the
  full original. Upscaled results up to 100 MiB are accepted.
- `upscale_image` uses 256 px tiles; the 512 px default ran out of GPU memory.
- A refused connection is no longer reported as a timeout; busy, stopped and
  broken connections have separate messages, and polling rides out short outages.
- A canceled batch (also after an InvokeAI restart) is reported as canceled
  instead of staying "still running".

### Added
- `INVOKEAI_EMAIL` and `INVOKEAI_PASSWORD` sign in to a multi-user InvokeAI;
  the token is renewed when it expires. Over plain HTTP to a non-loopback host
  this needs `INVOKEAI_ALLOW_INSECURE_AUTH=true`.
- `generate_video` tool (Wan 2.2 image-to-video): queues the job and returns its
  `batch_id`; `get_generation_result` then returns the video URL (opening it
  requires an InvokeAI sign-in).
- `get_generation_result` tool; generations still running when
  `INVOKEAI_GENERATION_TIMEOUT` (default now 240 s) expires return their
  `batch_id` as a non-error result instead of failing, so slow jobs no longer
  end in a gateway `HTTP 502` while the image is created anyway.
- `INVOKEAI_REQUEST_TIMEOUT` and `INVOKEAI_GENERATION_TIMEOUT` environment
  variables make the API request (120 s) and generation wait (300 s) timeouts
  configurable for slow GPUs.

### Fixed
- Isolate the Debian smoke probe with a random MCprack secret key and an
  in-memory database, without loading or changing production configuration.

## [1.0.2] - 2026-12-04

### Changed
- Align distribution/module/CLI names with `mcp-server-invokeai`; retain the
  `invokeai-mcp-server` command and `invokeai_mcp_server` module for existing clients.
- Add the canonical registry `server.json`, permanent UUID, introspected tools,
  environment metadata and manifest validation.
- Bound API responses to 2 MiB and tool output to 16000 characters with a
  truncation notice; validate prompts, identifiers, seeds and upload paths.
- Sanitize API errors and exclude prompts, paths and raw backend failures from logs.
- Add Debian unit/manifest checks and a release Jenkins pipeline.
- Add a combined InvokeAI/MCP SVG icon for AppStream, the icon theme and registry.
- Cross-check API/result contracts against local InvokeAI revision `40e09b6`,
  request bounded queue IDs and send WebP uploads with the correct MIME type.

### Fixed
- Resolve generated images from their own batch, never another user's latest image.
- Preserve the corrected InvokeAI upload endpoint and SDXL default-model fallback.

### Upstream
- Checked 2026-12-04: upstream v1.0.1 plus main commit `2b76649` is already
  included. No newer commits/releases or published upstream security advisories.

## [1.0.1] - 2025-10-12

### Added
- **VAE Override Support**: Added ability to override model's built-in VAE with external VAE models
  - New `vae_key` parameter in both `generate_image` and `img2img` tools
  - Automatic VAE loader node insertion when `vae_key` is specified
  - Supports fixing models with corrupt/missing VAEs (e.g., sd_xl_base_1.0)
  - Enables optimization with specialized VAEs (e.g., sdxl-vae-fp16-fix for FP16 compatibility)
  - VAE routing dynamically switches between `vae_loader` and `model_loader` based on override
- **LoRA Support**: Added support for LoRA (Low-Rank Adaptation) models in both text-to-image and image-to-image generation
  - New `lora_key` parameter to specify LoRA model identifier
  - New `lora_weight` parameter (0.0-2.0) to control LoRA strength
  - Automatic LoRA loader node insertion in graph workflows
  - Updated README with LoRA usage examples and workflow
  - Tested with logomkrdsxl LoRA for logo generation
- **Full SDXL Support**: Automatic SDXL model detection and proper graph construction
  - Automatic detection of SDXL models based on `model_info["base"] == "sdxl"`
  - Use `sdxl_model_loader` node type for SDXL models instead of `main_model_loader`
  - Use `sdxl_compel_prompt` node type for SDXL prompts with style field support
  - Dual CLIP encoder support (clip and clip2) for SDXL models
  - Proper clip2 routing: directly from model_loader (bypasses LoRA loader which doesn't support clip2)

### Changed
- Refactored graph building in `create_text2img_graph()` to use dynamic node/edge construction
- Refactored graph building in `create_img2img_graph()` to use dynamic node/edge construction
- Updated tool schemas for `generate_image` and `img2img` to include LoRA and VAE parameters
- VAE routing now uses `vae_source` variable for flexible source selection

### Fixed
- **Black Images with SDXL Models**: Resolved black image output from models with corrupt/missing VAEs
  - Root cause: sd_xl_base_1.0 and similar models have corrupt or incompatible built-in VAEs
  - Solution: Implemented VAE override feature to use external VAE models (sdxl.vae, sdxl-vae-fp16-fix)
  - Verified with successful test generation (1.6MB proper image vs 17-20KB black images)
- **SDXL Model Compatibility**: Fixed SDXL models failing with `main_model_loader` and `compel` nodes
- **SDXL + LoRA clip2 Routing**: Fixed incorrect attempt to route clip2 through lora_loader
  - Root cause: lora_loader node doesn't have clip2 input/output fields in InvokeAI architecture
  - Solution: Route clip2 directly from model_loader to prompt nodes, bypassing lora_loader
  - UNet and clip still route through lora_loader for proper LoRA application
- **Early Failure Detection**: Added immediate error detection in `wait_for_completion()` to prevent timeout waits
- **Model Info Validation**: Added isinstance() type checking before validation to prevent TypeError
- **Error Handling**: Improved exception handling in `get_model_info()` with proper logging

## [1.0.0] - 2025-01-XX

### Added
- Initial release of InvokeAI MCP Server
- Text-to-image generation via `generate_image` tool
- Image-to-image transformation via `img2img` tool
- AI-powered upscaling via `upscale_image` tool
- Model listing via `list_models` tool
- Queue status monitoring via `get_queue_status` tool
- Support for Stable Diffusion 1.5 and SDXL models
- Comprehensive parameter control (width, height, steps, CFG scale, schedulers, seeds)
- Graph-based workflow system
- MIT License
