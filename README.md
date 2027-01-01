# InvokeAI MCP Server

![InvokeAI MCP Server icon](assets/com.vitexsoftware.mcp-server-invokeai.svg)

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that integrates InvokeAI with Claude Code, enabling AI-powered image generation, transformation, and upscaling directly from your AI assistant.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Overview

This MCP server provides a seamless bridge between Claude Code and your local InvokeAI instance, enabling powerful image generation workflows without leaving your development environment. Perfect for creating logos, icons, illustrations, and other visual assets for your projects.

## Features

- **Text-to-Image Generation**: Create images from natural language descriptions
- **Image-to-Image Transformation**: Refine, modify, or stylize existing images
- **LoRA Support**: Apply fine-tuned LoRA models for specialized styles (logos, illustrations, etc.)
- **Full SDXL Support**: Automatic detection and proper configuration for SDXL models with dual CLIP encoders
- **VAE Override Support**: Use external VAE models to fix incompatible built-in VAEs or optimize for specific use cases
- **AI-Powered Upscaling**: Enhance images to higher resolutions (2x-4x) using state-of-the-art Spandrel models
- **Flexible Model Support**: Compatible with Stable Diffusion 1.5, SDXL, and custom fine-tuned models
- **Comprehensive Parameter Control**: Fine-tune generation with width, height, steps, CFG scale, schedulers, and seeds
- **Queue Management**: Monitor and track InvokeAI processing status
- **Image-to-Video**: Animate a start image with Wan 2.2, or with LTX-2.5 with sound and an optional last frame (`generate_video`, fetched with `get_generation_result`)
- **Results for remote clients**: Image previews, a 2×2 frame grid for videos, `invokeai://` resources and optional temporary download links, so a client outside InvokeAI's network still gets the result
- **Safe waiting and retries**: Short, bounded waits with progress notifications and `idempotency_key`, so a lost answer never queues a job twice

## Prerequisites

- **InvokeAI**: A running instance (v4.0+) accessible at `http://127.0.0.1:9090` (or custom URL).
  `generate_video` needs a release with the Wan 2.2 nodes and models, and `idempotency_key`
  needs the `enqueue_batch/receipt` API (detected at run time, see below).
- **Claude Code**: Anthropic's Claude CLI tool installed and configured
- **Python**: Version 3.10 or higher
- **Hardware**: GPU with sufficient VRAM for your chosen models (see [Model Requirements](#model-requirements))

## Installation

### Debian / mcprack

```bash
sudo apt install mcp-server-invokeai
# Optional catalog registration (mcprack >= 1.6.0):
sudo apt install mcprack-mcp-server-invokeai
mcprack server probe /usr/bin/mcp-server-invokeai --set-env INVOKEAI_READ_ONLY=true
```

The launcher, package and catalog entry are `mcp-server-invokeai`. The Python
package is `mcp_server_invokeai`. The old `invokeai-mcp-server` command
(a Debian compatibility symlink) and `invokeai_mcp_server` module still work.
Both commands support `--help` and `--version`; transport is always stdio.

The Debian smoke test uses a fresh random MCprack secret key and an in-memory
database. It invokes the Python CLI directly to avoid loading production
configuration from `/etc/mcprack/env`; no service reconfiguration is needed
for Jenkins or autopkgtest.

### Option 1: Install from PyPI

The easiest way to install the InvokeAI MCP server:

```bash
pip install mcp-server-invokeai
```

Then register with Claude Code (the same command on Linux, macOS, WSL and Windows):

```bash
claude mcp add --scope user invokeai python -m mcp_server_invokeai
```

### Option 2: Install via Smithery

Install using the Smithery CLI for automatic configuration:

```bash
npx @smithery/cli install invokeai --client claude
```

### Option 3: Install from Source

For development or customization:

```bash
# Clone the repository
git clone https://github.com/Vitexus/mcp-server-invokeai.git
cd mcp-server-invokeai

# Run the automated setup script
./setup.sh
```

**Or manually:**

```bash
# Clone the repository
git clone https://github.com/Vitexus/mcp-server-invokeai.git
cd mcp-server-invokeai

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e .
```

## Configuration

| Variable               | Default                               | Secret | Purpose                                                                                                            |
| ---------------------- | ------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------ |
| `INVOKEAI_BASE_URL`    | `http://127.0.0.1:9090`               | No     | HTTP(S) API URL; no credentials, query or fragment. Local/private addresses are intentional for InvokeAI.          |
| `INVOKEAI_EMAIL`       | —                                     | No     | Sign-in name for an InvokeAI in multi-user mode; set together with the password. Give each user their own account. |
| `INVOKEAI_PASSWORD`    | —                                     | Yes    | Password of that account (secret). The token is renewed automatically when it expires.                            |
| `INVOKEAI_ALLOW_INSECURE_AUTH` | `false`                       | No     | Allow sign-in over plain HTTP to a non-loopback InvokeAI. The password is then readable on the network.           |
| `INVOKEAI_READ_ONLY`   | `false`                               | No     | `true`, `1` or `yes` disables registration of all image-creating tools.                                            |
| `INVOKEAI_UPLOAD_ROOT` | Home and system temporary directories | No     | Allowed upload roots, separated by `:` on Unix or `;` on Windows. Symlinks are resolved before confinement checks. |
| `INVOKEAI_REQUEST_TIMEOUT` | `120`                             | No     | Seconds allowed for one InvokeAI API request (`0 <` value `<= 86400`).                                             |
| `INVOKEAI_GENERATION_TIMEOUT` | `240`                          | No     | Seconds to wait for a queued generation/upscale before reporting it as still running (see `get_generation_result`). |
| `INVOKEAI_MAX_WAIT_SECONDS` | `25`                          | No     | Longest time one tool call waits for a job; longer `wait_seconds` and `INVOKEAI_GENERATION_TIMEOUT` are shortened to it. |
| `INVOKEAI_MAX_INLINE_BYTES` | `524288`                      | No     | Largest file in bytes, before base64, sent inline or through `resources/read`; `0` switches both off. |
| `INVOKEAI_MAX_RESPONSE_BYTES` | `983040`                    | No     | Largest whole tool or `resources/read` response, at least `262144`. See "Size limits". |
| `INVOKEAI_URL_UPLOAD` | `true`                           | No     | Let `upload_image` download an image from a public http(s) `image_url`; `false`, `0` or `no` switches it off. Local and private addresses are always refused. |

No credential parameters are accepted or logged. Do not put credentials in the
API URL. For an InvokeAI in multi-user mode set `INVOKEAI_EMAIL` and
`INVOKEAI_PASSWORD`; otherwise it must run in single-user mode or behind an
independently authenticated local gateway. Environment proxy settings are not inherited by the API client.

### Waiting, progress and safe retries

Requests time out after `INVOKEAI_REQUEST_TIMEOUT` (default 120) seconds. A proxy or
client between you and this server may cut a silent request off much sooner, and the
server cannot know that limit, so **one tool call waits at most
`INVOKEAI_MAX_WAIT_SECONDS` (default 25)**. This applies to `get_generation_result`
(`wait_seconds` is shortened, not rejected) and to `generate_image`, `img2img` and
`upscale_image`. A job still running then is **not** an error: the tool returns its
`batch_id` and the caller repeats `get_generation_result`. Do not queue it again.
Raise the cap only if every proxy and client on the way allows it. The batch status
is polled once per 2 seconds.

If the client sends a `progressToken`, `notifications/progress` is sent at most once
per 5 seconds while waiting, with the elapsed time and, for a running job, the
denoising step InvokeAI reports. A proxy that does not forward notifications hides them.

The four generating tools accept an optional `idempotency_key` (up to 128 letters,
digits, `_`, `.`, `-`). A repeated call with the same key uploads and queues nothing:
`generate_video` returns the existing `batch_id` with its state, the image tools
return the image or the pending `batch_id`. The other arguments are not compared,
so use a new key for a new job, including a retry of a failed or canceled one. Keys
are scoped to the tool and the InvokeAI account. They are stored by InvokeAI in its
queue database (receipts, kept about 7 days), so they survive a restart of this
server.

**InvokeAI without the receipt API.** Keys need the `enqueue_batch/receipt` API.
On the first enqueue the server looks for it in InvokeAI's `/openapi.json` and
remembers the answer while it runs. Without it (or if the schema cannot be read,
which is logged and asked again next time) jobs are queued as usual, but a call
with `idempotency_key` is refused: the guarantee "never twice" could not be kept.

If InvokeAI answers HTTP 429 to a new job, it holds too many unacknowledged
receipts and accepts no new jobs until older ones are acknowledged.

### Upstream tracking

Fork of [coinstax/invokeai-mcp-server](https://github.com/coinstax/invokeai-mcp-server).
Last checked 2026-12-04: v1.0.1 plus main commit `2b76649` is already included;
no newer upstream commits/releases or published project security advisories.
The current FastMCP/MCP dependency floors are retained.
The upload, model and queue contracts and saved-image result format were also
cross-checked against the local InvokeAI source revision `40e09b6`. Queue item
discovery requests at most 50 recent IDs; an unidentifiable output fails rather
than returning another user's gallery image. This is a source-contract check,
not a live GPU generation test.

### For Source Installation Only

If you installed from source, register with Claude Code:

**Linux/WSL/macOS:**

```bash
claude mcp add --scope user invokeai \
  ~/mcp-server-invokeai/venv/bin/python -m mcp_server_invokeai
```

**Windows:**

```bash
claude mcp add --scope user invokeai ^
  C:\path\to\mcp-server-invokeai\venv\Scripts\python.exe -m mcp_server_invokeai
```

### Verify Installation

```bash
claude mcp list
```

Expected output:

```
invokeai: ... - ✓ Connected
```

After registration, restart Claude Code or start a new conversation to access the tools.

## Usage

### Available Tools

| Tool               | Annotation class | Read-only | Destructive | Idempotent | Open world |
| ------------------ | ---------------- | --------- | ----------- | ---------- | ---------- |
| `list_models`      | READ_ONLY        | Yes       | No          | Yes        | Yes        |
| `get_queue_status` | READ_ONLY        | Yes       | No          | Yes        | Yes        |
| `get_generation_result` | READ_ONLY   | Yes       | No          | Yes        | Yes        |
| `generate_video`   | CREATE           | No        | No          | No         | Yes        |
| `generate_image`   | CREATE           | No        | No          | No         | Yes        |
| `img2img`          | CREATE           | No        | No          | No         | Yes        |
| `upscale_image`    | CREATE           | No        | No          | No         | Yes        |
| `upload_image`     | CREATE           | No        | No          | No         | Yes        |

Image tools enqueue jobs and create new images; they never replace or delete
the source image. No destructive tools exist, so the companion need not force
read-only mode by default.

#### `upload_image`

Upload an image that is not on the server's disk, and get the `image_name` to pass as
`image_path` to `generate_video`, `img2img` or `upscale_image`. Give exactly one of:

- `data_base64`: the file (PNG, JPEG or WebP, at most 2 MiB) without a `data:` prefix.
  A model that writes the base64 itself pays for it in tokens, so send a small copy.
- `image_url`: a public `http://` or `https://` address of the image (at most 20 MiB),
  which the server downloads itself. Use it when the client cannot put a whole file
  into a tool call, as most chat apps cannot. The server connects only to public
  internet addresses: loopback, private (e.g. `10.x`, `192.168.x`), link-local and
  cloud metadata addresses are refused, also when a host name resolves to one or a
  redirect (at most 5, each checked) leads there. The request goes to the address that
  was checked, without proxies from the environment. `INVOKEAI_URL_UPLOAD=false`
  switches `image_url` off.

With the optional `sha256` a file damaged on the way is refused.

#### `generate_video`

Queue a short video that animates a start image and return its `batch_id` at once;
fetch the result with `get_generation_result`. Two models: Wan 2.2 A14B
image-to-video (silent, first frame only) and LTX-2.5 distilled (with sound,
optionally first and last frame).

**Parameters:**

- `image_path` (string, required): `image_name` of an image in InvokeAI, or a file on the server
- `prompt` (string, required): The movement to animate
- `model` (optional): `wan-2.2` or `ltx-2.5`; default `wan-2.2`, or `ltx-2.5` when `last_image_path` is given
- `last_image_path` (string, optional): Last frame, given like `image_path`; `ltx-2.5` only
- `width` / `height` (integer, optional, default 832 / 480): Video size, 256-1280 px, multiples of 16 (32 for `ltx-2.5`)
- `num_frames` (integer, optional, default 33): Wan `4n+1`, 5-81; LTX `8n+1`, 9-121
- `fps` (integer, optional): 8-30; default 16 for Wan, 24 for LTX
- `steps` (integer, optional, default 4): Wan only (its LoRAs are made for 4); LTX always runs 8
- `seed` (integer, optional): Random seed for reproducibility
- `idempotency_key` (string, optional): See [Waiting, progress and safe retries](#waiting-progress-and-safe-retries)
- `include_media` (optional): Used only when a repeated `idempotency_key` finds the video finished; see [Getting the results to the client](#getting-the-results-to-the-client)

Small one-sided motion is unreliable: in two tests on 2026-12-27 a prompted
wink with one eye came out as both eyes narrowing.

InvokeAI needs the Wan 2.2 I2V high and low noise models, both step-distilled
LoRAs, the Wan VAE and the UMT5 encoder. The returned video URL requires an
InvokeAI sign-in.

For LTX-2.5 it needs the distilled transformer, the components folder (VAEs,
vocoder, connectors) and the Gemma-4 12B encoder. Measured on a 16 GB
RX 6800 XT with GGUF Q4 models: 576x576, 49 frames, first and last frame, about
4.5 minutes. Larger and longer videos have not been measured. First and last
frames that differ a lot tend to give a jump cut instead of a smooth motion.

#### `generate_image`

Generate images from text prompts with optional LoRA support.

**Parameters:**

- `prompt` (string, required): Description of the image to generate
- `negative_prompt` (string, optional): Elements to avoid in the generation
- `width` (integer, optional, default: 512): Image width (64-2048px)
- `height` (integer, optional, default: 512): Image height (64-2048px)
- `steps` (integer, optional, default: 30): Denoising steps (1-150)
- `cfg_scale` (float, optional, default: 7.5): Guidance scale (1.0-20.0)
- `scheduler` (string, optional, default: "euler"): Sampling scheduler
- `seed` (integer, optional): Random seed for reproducibility
- `model_key` (string, optional): Specific model identifier
- `lora_key` (string, optional): LoRA model identifier for fine-tuned style control
- `lora_weight` (float, optional, default: 1.0): LoRA strength (0.0-2.0)
- `vae_key` (string, optional): VAE model identifier to override model's built-in VAE
- `idempotency_key` (string, optional): Retry key, see [Waiting, progress and safe retries](#waiting-progress-and-safe-retries)
- `controlnets` (list, optional, max 3): see [ControlNet](#controlnet)
- `ip_adapters` (list, optional, max 3): see [IP-Adapter](#ip-adapter-reference-picture)

**Example:**

```
Generate a minimalist tech logo with blue and white colors, geometric shapes, flat design
```

**Example with LoRA:**

```
Generate a professional logo using the logomkrdsxl LoRA with prompt: "tech startup logo, modern, clean"
```

#### `img2img`

Transform existing images using text guidance with optional LoRA support.

**Parameters:**

- `image_path` (string, required): Path to source image or `image_name` from previous generation
- `prompt` (string, required): Description of desired transformation
- `negative_prompt` (string, optional): Elements to avoid
- `strength` (float, optional, default: 0.75): Transformation strength (0.0-1.0)
- `steps` (integer, optional, default: 30): Denoising steps (1-150)
- `cfg_scale` (float, optional, default: 7.5): Guidance scale (1.0-20.0)
- `scheduler` (string, optional, default: "euler"): Sampling scheduler
- `seed` (integer, optional): Random seed for reproducibility
- `model_key` (string, optional): Specific model identifier
- `lora_key` (string, optional): LoRA model identifier for fine-tuned style control
- `lora_weight` (float, optional, default: 1.0): LoRA strength (0.0-2.0)
- `vae_key` (string, optional): VAE model identifier to override model's built-in VAE
- `idempotency_key` (string, optional): Retry key, see [Waiting, progress and safe retries](#waiting-progress-and-safe-retries)
- `controlnets` (list, optional, max 3): see [ControlNet](#controlnet)
- `ip_adapters` (list, optional, max 3): see [IP-Adapter](#ip-adapter-reference-picture)

**Example:**

```
Refine this logo with strength 0.6: /path/to/sketch.png
Prompt: professional polished logo, clean lines, modern aesthetic
```

**Example with LoRA:**

```
Transform logo.png with logomkrdsxl LoRA at strength 0.6 to make it more professional
```

#### ControlNet

`generate_image` and `img2img` take up to three ControlNets in `controlnets`. They
make the result follow the layout, edges or pose of a picture, for example to keep
a scene consistent between video keyframes (depth of one keyframe drives the next)
or to turn a sketch into an image (canny). The preprocessing runs inside InvokeAI,
in the same job.

Example `generate_image` call (find the keys with `list_models` and
`model_type: "controlnet"`):

```json
{
  "prompt": "the same kitchen in the evening, warm light",
  "model_key": "<SDXL main model key>",
  "width": 1024,
  "height": 576,
  "controlnets": [
    {
      "model_key": "<SDXL depth ControlNet key>",
      "image": "<image_name of the first keyframe>",
      "preprocess": "depth",
      "weight": 0.7,
      "end": 0.8
    }
  ]
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `model_key` | required | Installed ControlNet of the same base as the main model |
| `image` | required | InvokeAI `image_name` or a file on the server (same `INVOKEAI_UPLOAD_ROOT` rules and limits as `img2img`) |
| `preprocess` | `none` | See the table below |
| `weight` | 1.0 | Strength, 0–2 |
| `begin`, `end` | 0, 1 | Part of the denoising steps the control is active in; `begin` < `end` |
| `control_mode` | `balanced` | `balanced`, `more_prompt` or `more_control` |

| `preprocess` | InvokeAI node | Use it for |
| --- | --- | --- |
| `none` | – | The picture already is a control image |
| `depth` | `depth_anything_depth_estimation` | Spatial layout of a scene |
| `canny` | `canny_edge_detection` | Sharp edges, sketches, technical shapes |
| `openpose` | `dw_openpose_detection` | Body pose; only for people and human-like figures |
| `hed`, `pidi` | `hed_edge_detection`, `pidi_edge_detection` | Soft edges, scribbles |
| `lineart`, `lineart_anime` | `lineart_edge_detection`, `lineart_anime_edge_detection` | Line drawings |
| `mlsd` | `mlsd_detection` | Straight lines: architecture, interiors |
| `normal` | `normal_map` | Surface orientation |
| `shuffle` | `content_shuffle` | Colours and content, not composition |
| `face` | `mediapipe_face_detection` | Face pose |
| `color` | `color_map` | Colour layout |

The output keeps the requested size (`img2img`: the size of the source image). A
control picture with other proportions is center-cropped (`crop_resize`), not
stretched.

Limits:

- The ControlNet must have the same base as the main model (`sd-1`, `sd-2` or
  `sdxl`); FLUX and other bases are refused. The ControlNet must also be trained
  for the chosen preprocessing, which the server cannot check.
- `xinsir/controlnet-union-sdxl-1.0` is not properly supported by InvokeAI 7.0.1:
  its `controlnet` node cannot select the control type and does not use the extra
  weights of the union model. Install separate depth, canny and tile models instead.
- The first use of a preprocessor may make InvokeAI download its model.
- The response text names every ControlNet used (name, key, base). Control images
  are not returned.

#### IP-Adapter (reference picture)

`generate_image` and `img2img` take up to three reference pictures in `ip_adapters`.
The result then resembles their content; a `face` adapter keeps the likeness of a
face. It can be combined with `controlnets`.

```json
{
  "prompt": "portrait photo of a woman in a garden",
  "model_key": "<SDXL main model key>",
  "width": 1024,
  "height": 1024,
  "ip_adapters": [
    {
      "model_key": "<ip-adapter-plus-face_sdxl_vit-h key>",
      "image": "<image_name of the reference face>",
      "weight": 0.6
    }
  ]
}
```

| Field | Default | Meaning |
| --- | --- | --- |
| `model_key` | required | Installed IP-Adapter (`list_models` with `model_type: "ip_adapter"`) of the same base as the main model |
| `image` | required | InvokeAI `image_name` or a file on the server (same rules as for ControlNet) |
| `weight` | 1.0 | Strength, 0–2; for faces about 0.5–0.8 leaves the prompt some room |
| `begin`, `end` | 0, 1 | Part of the denoising steps the reference is active in; `begin` < `end` |

Limits:

- `sd-1` and `sdxl` only, and only adapters that use the **ViT-H** image encoder
  (`..._vit-h` for SDXL). The SDXL `ip-adapter_sdxl` trained with ViT-bigG does not work.
- InvokeAI looks the encoder up by the name `IP Adapter SD1.5 Image Encoder`; if no
  model has that name, it downloads one during the first generation.
- The encoder sees a square crop from the center of the picture, so crop a face
  picture around the face.

#### `upscale_image`

Enhance image resolution using AI upscaling.

**Parameters:**

- `image_path` (string, required): Path to image or `image_name` from previous generation
- `model_key` (string, optional): Specific upscaling model (auto-selects if omitted)
- `idempotency_key` (string, optional): Retry key, see [Waiting, progress and safe retries](#waiting-progress-and-safe-retries)

**Example:**

```
Upscale this image to high resolution: generated_logo.png
```

#### `list_models`

List available models in your InvokeAI instance.

**Parameters:**

- `model_type` (string, optional, default: "main"): Model type (main, vae, lora, controlnet, ip_adapter, embedding, spandrel_image_to_image)

**Example:**

```
List all available SDXL models
```

#### `get_queue_status`

Check InvokeAI processing queue status.

**Parameters:**

- `queue_id` (string, optional, default: "default"): Queue identifier

#### `get_generation_result`

Wait for and fetch the result of `generate_video`, or of an image generation
reported as still running. While it is pending, call again.

**Parameters:**

- `batch_id` (string, required): Batch ID returned by the generation
- `wait_seconds` (integer, optional): Seconds to wait, `0` only checks; at most `INVOKEAI_MAX_WAIT_SECONDS` (25)
- `include_media` (`preview` | `inline` | `none`, default `preview`): see below

## Getting the results to the client

The URLs in tool answers point into InvokeAI's own network and need an InvokeAI
sign-in; a remote or cloud client cannot open them. The server therefore
downloads files itself, with its own sign-in, and passes them over MCP.
Credentials and tokens never appear in answers, URLs or logs.

`include_media` (`get_generation_result`, and `generate_video` when a repeated
`idempotency_key` finds the video finished):

| Value | A finished video returns |
| ----- | ------------------------ |
| `preview` (default) | text, a preview picture (JPEG, at most 768 px) and a `resource_link` |
| `inline` | the same plus the whole MP4 as an embedded resource, if it fits the limits; the picture is left out when only the video fits |
| `none` | text only |

For an image, `preview` and `inline` both return the usual downscaled image and
a `resource_link`; `none` returns text only. `generate_image`, `img2img` and
`upscale_image` always return the image and the link.

While a job is still running, `get_generation_result` with `preview` or `inline`
may add an intermediate frame, see
[Progress of a running job](#progress-of-a-running-job).

**Video preview.** With `ffmpeg` installed (Debian: `Recommends`) it is a 2×2
grid of frames from the start to the end of the video, so movement is visible.
Without it the server falls back to InvokeAI's thumbnail, a single frame, and
says so. If neither works, the answer says why and the call still succeeds.

**Resources.** `invokeai://videos/{video_name}` and
`invokeai://images/{image_name}` (resource templates) return the full file
through `resources/read`, without generating anything again.

**Size limits.** What decides is the MCP client, not the server in between: the
`python3-mcp` client, which mcprack's aggregated endpoint uses too, accepts at
most **1 MiB in one server-sent event** (`max_sse_event_size`). A larger answer
is not truncated; the call fails with "SSE stream ended without a response".
mcprack's `PROXY_MAX_RESPONSE_BYTES` (16 MiB) does not change that.

So each tool or `resources/read` response has one budget,
`INVOKEAI_MAX_RESPONSE_BYTES` (960 KiB, leaving room for the JSON-RPC
envelope), counting text, preview and file after base64. A file must also fit
`INVOKEAI_MAX_INLINE_BYTES` (512 KiB before base64); the smaller limit applies.

- `inline`: video with preview; if that is too large, the video without the
  preview; if the video alone is too large, the preview, the `resource_link`
  and a message with the size, the limit and the variable to change.
- `resources/read`: a video over the limit is an error with its size and the
  limit. An image over the limit comes as a downscaled PNG copy under the same
  URI (`_meta`: `downscaled`, `originalBytes`), or an error if that is not possible.

Raise the two variables only if **every** client on the way has a larger
`max_sse_event_size`. Use `inline` only when needed: a client may put the base64
text into the model's context.

**mcprack.** Resources work through the address of the single server and
through the aggregated endpoint. The aggregate namespaces resource URIs
(`invokeai://invokeai_/videos/<name>` instead of `invokeai://videos/<name>`)
and rewrites the `resource_link` in tool answers the same way, so read the
URI exactly as the answer gives it; do not build it from the template.
Checked on 2026-12-27: a 224 KB video read through the aggregate.

### Progress of a running job

When the wait ends before the result, the answer says how long the job has been
running and the percentage of InvokeAI's **current step** (not of the whole job).
For videos it adds a rough time left, taken from up to five videos finished
earlier on the same InvokeAI and scaled by size, length and steps. Without any
such video, or when the job already takes longer, it says the time is unknown.

`get_generation_result` also attaches InvokeAI's latest **preview of the current
step** as a picture, unless `include_media` is `none`. It is an unfinished
intermediate frame, not the result: rough and noisy in the first steps, and for
a Wan video a single frame from its middle. InvokeAI usually makes it at 1/8 of
the result's size; the server enlarges it to 512 px. There is none before the
first step is done, after denoising (decoding, encoding the MP4), or when the
preview cannot be read; the answer is then text only. The other tools answer
with text only while a job is running.

### Download links

An embedded file is limited to about half a megabyte and not every client can
save it. The operator can have a finished video also copied to
`<dir>/<random code>/<video name>`; the answer of
`generate_video` / `get_generation_result` then contains
`<url>/<random code>/<video name>`: the original file, downloadable in a browser
from anywhere.

It is switched on by `/etc/mcp-server-invokeai/share.json`, deliberately not by
environment variables, so that users of a multi-user gateway cannot enable it.
Only videos from the listed InvokeAI addresses are published:

```json
{
  "directory": "/var/lib/invokeai-share",
  "url": "https://mcp.example.com/invokeai-files",
  "invokeai_urls": ["http://invokeai.example.lan:9090"],
  "ttl_hours": 24,
  "max_bytes": 536870912
}
```

**Anyone who has the link can download the file, without signing in,** until it
expires (`ttl_hours`, 24). While sharing is enabled, a link is made for every
finished video a caller asks about; there is no per-call opt-out yet. The link
goes into the tool answer and so into the model's context and any saved chat
history. The server removes expired copies when
it next creates a link; run a timer too if they must disappear on time.

Only MP4 files are published, a link is reused only for the same InvokeAI URL and
account, and all copies together may take at most 2 GiB. Let the web server serve
`*.mp4` only.

The server does not serve HTTP itself. The files are world-readable so that the
web server can read them; restrict the directory above them, for example:

```bash
install -d -o mcprack -g www-data -m 0710 /var/lib/invokeai-share
```

```apache
ProxyPass /invokeai-files/ !   # before any "ProxyPass /"
Alias /invokeai-files/ /var/lib/invokeai-share/
<Directory /var/lib/invokeai-share>
    Options None
    AllowOverride None
    Require all denied
    <FilesMatch "\.mp4$">
        Require all granted
    </FilesMatch>
    Header set Content-Disposition attachment
    Header set X-Content-Type-Options nosniff
</Directory>
```

`Header` needs `mod_headers` (`a2enmod headers`).

Under systemd with `ProtectSystem=strict` add the directory to `ReadWritePaths=`.

## Output compatibility

A published output schema is never removed or narrowed. Clients keep `tools/list`
for the whole connection and the mcprack relay sends no `list_changed`, so after an
upgrade they still validate answers against the old schema. A tool that once had
a schema and answers without matching `structuredContent` fails in the client,
even though the job was queued — and an agent then queues it again.

`generate_video`, `generate_image`, `img2img`, `upscale_image`, `upload_image`, `get_queue_status`
and `list_models` therefore always answer with `structuredContent`
`{"result": "<the text of the answer>"}` next to the content blocks. Media are only
in the content blocks. `get_generation_result` never had a schema and has none.
New fields may only be optional. `tests/data/published_output_schemas.json` holds
what releases published; add to it, never change an entry.

## Usage reporting

A tool result that concerns a generation carries
`_meta["com.vitexsoftware/usage"]`: `job` (batch ID), `queued` (this caller
queued it), `state` (`pending` or `done`), `kind` (`image` or `video`) and, once
done, `seconds` (run time of the InvokeAI queue item). A gateway such as mcprack
uses it to bill generation by GPU time.

## Model Requirements

### VRAM Requirements

| Model Type           | Minimum VRAM | Recommended VRAM | Notes                                 |
| -------------------- | ------------ | ---------------- | ------------------------------------- |
| SD 1.5               | 4GB          | 6-8GB            | Faster generation, good for iteration |
| SDXL                 | 8GB          | 12GB+            | Higher quality, slower generation     |
| Upscaling (Spandrel) | 4GB          | 6GB+             | Depends on source image resolution    |

### Recommended Models

#### Base Models

**Stable Diffusion XL (SDXL)**

- Superior quality for detailed graphics and illustrations
- Better text rendering capabilities
- Ideal for final production assets
- Download from: [Stability AI on HuggingFace](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0)

**Stable Diffusion 1.5**

- Faster generation for rapid prototyping
- Lower VRAM requirements
- Recommended: [Dreamshaper](https://civitai.com/models/4384/dreamshaper), [Realistic Vision](https://civitai.com/models/4201/realistic-vision)

#### Specialized Models (LoRAs)

- **Vector Illustration LoRA** - Clean vector-style graphics
- **Logo Maker 9000 SDXL** - Purpose-built for logo generation
- **Flat Design LoRAs** - Modern UI/UX style illustrations

Model repositories:

- [Civitai](https://civitai.com/) - Community models and LoRAs
- [HuggingFace](https://huggingface.co/) - Official Stability AI models

> **Note:** FLUX models use a different architecture and may have limited compatibility with InvokeAI's workflow system. For best results, use SD 1.5 or SDXL-based models.

## Workflow Examples

### Logo Design Pipeline

```
1. Generate initial concept with LoRA (512x512, 25 steps, logomkrdsxl LoRA)
2. Refine with img2img + LoRA (strength 0.6-0.7)
3. Upscale to high resolution (4x)
4. Export final asset
```

### LoRA Workflow

```
1. List available LoRAs: list_models(model_type="lora")
2. Generate with LoRA: generate_image(prompt="...", lora_key="...", lora_weight=1.0)
3. Experiment with weights: Try 0.5 (subtle), 1.0 (standard), 1.5 (strong)
4. Combine with img2img for iterative refinement
```

### Rapid Prototyping

```
1. Generate variations (SD 1.5 for speed)
2. Select best candidate
3. Upscale to production resolution
4. Apply final refinements with img2img
```

## Architecture

The server implements a graph-based workflow system that interfaces with InvokeAI's node architecture:

1. **Model Loading** - Initializes selected SD model and VAE
2. **Prompt Encoding** - Processes positive and negative prompts via CLIP
3. **Latent Generation** - Creates noise tensors with specified dimensions
4. **Denoising** - Iteratively refines latents using the diffusion process
5. **Decoding** - Converts latents to pixel space via VAE
6. **Output** - Saves final image to InvokeAI's storage

All workflows are automatically constructed and managed by the server based on the requested operation.

## Troubleshooting

### Server Not Connecting

**Symptoms:** MCP server doesn't appear in Claude Code tools list

**Solutions:**

1. Verify InvokeAI is running: `curl http://127.0.0.1:9090/api/v1/app/version`
2. Check server registration: `claude mcp list`
3. Restart Claude Code or start a new conversation
4. Check Python dependencies: `pip install -r requirements.txt`

### Common Issues

| Issue               | Cause                 | Solution                                                                  |
| ------------------- | --------------------- | ------------------------------------------------------------------------- |
| Connection refused  | InvokeAI not running  | Start InvokeAI service                                                    |
| No models available | Models not installed  | Install models via InvokeAI Model Manager                                 |
| Import errors       | Missing dependencies  | Run `pip install -r requirements.txt`                                     |
| Generation fails    | Insufficient VRAM     | Reduce image size or use SD 1.5                                           |
| Upscaling fails     | No Spandrel models    | Install upscaling models in InvokeAI                                      |
| SDXL + LoRA issues  | Model incompatibility | Ensure LoRA base type matches SDXL model                                  |
| Black images (SDXL) | Corrupt/missing VAE   | Use VAE override: `vae_key: "sdxl.vae"` or `vae_key: "sdxl-vae-fp16-fix"` |
| "SSE stream ended without a response" | Answer over the client's 1 MiB event limit, or a proxy cut a long wait | Keep `INVOKEAI_MAX_RESPONSE_BYTES` / `INVOKEAI_MAX_WAIT_SECONDS` at their defaults, see "Size limits" |
| "has an output schema but did not return structured content" | Client still holds `tools/list` of an older release | Reconnect the client; check the queue before queuing again (see "Output compatibility") |
| Batch canceled, no output | InvokeAI restarted, e.g. out of memory during a video | Run one video at a time; queue again only with a new `idempotency_key` |

### Uninstalling

**If installed via PyPI:**

```bash
pip uninstall mcp-server-invokeai
claude mcp remove invokeai
```

**If installed via Smithery:**

```bash
smithery uninstall invokeai --client claude
```

**If installed from source:**

```bash
claude mcp remove invokeai
```

## Development

### Testing

Test the server directly:

```bash
python3 -m mcp_server_invokeai
```

The server will start in stdio mode, waiting for MCP protocol messages.

Validate without a live InvokeAI backend:

```bash
python3 -m pytest tests/ -q
PYTHONPATH=/usr/lib/mcprack python3 -m mcprack.manifest validate server.json
PYTHONPATH=/usr/lib/mcprack python3 -m mcprack.manifest sync --check --env INVOKEAI_READ_ONLY=false server.json -- python3 -m mcp_server_invokeai
dpkg-buildpackage -us -uc -b
```

### Project Structure

```
mcp-server-invokeai/
├── mcp_server_invokeai/      # Server implementation and CLI
│   ├── server.py              # Tools, resources, InvokeAI client
│   ├── media.py               # Video frame grid (ffmpeg)
│   ├── estimate.py            # Time estimate of a running video job
│   └── share.py               # Temporary download links
├── tests/                     # pytest suite, frozen output schemas in tests/data/
├── debian/                    # Debian packaging and DEP-8 smoke test
├── invokeai_mcp_server.py    # Compatibility module
├── server.json              # Canonical registry/catalog metadata
├── requirements.txt           # Python dependencies
├── setup.sh                   # Automated setup script
├── README.md                  # Documentation
└── LICENSE                    # MIT License
```

## Contributing

Contributions are welcome! Please feel free to submit issues, feature requests, or pull requests.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Built on the [Model Context Protocol](https://modelcontextprotocol.io)
- Powered by [InvokeAI](https://github.com/invoke-ai/InvokeAI)
- Integrated with [Claude Code](https://claude.ai/claude-code)

## Links

- **Repository**: https://github.com/Vitexus/mcp-server-invokeai
- **InvokeAI**: https://github.com/invoke-ai/InvokeAI
- **Model Context Protocol**: https://modelcontextprotocol.io
- **Issues**: https://github.com/Vitexus/mcp-server-invokeai/issues
