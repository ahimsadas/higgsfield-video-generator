# Higgsfield Video Generator

Generate multishot videos using the Higgsfield API with Kling 3.0.

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Add your credentials to `.env`:

```
HF_API_KEY=your-api-key
HF_API_SECRET=your-api-secret
```

## Usage

### Generate a video

```bash
python generate.py --config config.kling.example.jsonc
```

### Dry run (validate config without spending credits)

```bash
python generate.py --config config.kling.example.jsonc --dry-run
```

### Save to a specific output directory

```bash
python generate.py --config config.kling.example.jsonc --output ./my-videos
```

### Check status of a request

```bash
python generate.py --status <REQUEST_ID>
```

### Cancel a queued request

```bash
python generate.py --cancel <REQUEST_ID>
```

### Download a completed video by request ID

```bash
python generate.py --download <REQUEST_ID>
python generate.py --download <REQUEST_ID> --output ./my-videos
```

## Registry

All requests are automatically tracked in a local registry (`.registry.json`). Each entry records the request ID, model, prompt, status, timing stats, file path, and more.

### List all requests

```bash
python generate.py --list
```

Example output:

```
REQUEST ID  STATUS       SUBMITTED            DURATION    GEN TIME    SIZE        FILE
----------------------------------------------------------------------------------------------
abc123def   Completed    2026-02-09T14:30:00  10s         2m 34s      12.4 MB     video_20260209_143300.mp4
xyz789ghi   Failed       2026-02-09T15:00:00  5s          -           -           -

2 request(s) total
```

### Show detailed info for a request

```bash
python generate.py --info <REQUEST_ID>
```

### Delete a request and its video file

```bash
python generate.py --delete <REQUEST_ID>
```

### Delete all requests and video files

```bash
python generate.py --purge
```

## Stats

After each successful generation, timing and file stats are printed:

```
--- Stats ---
  Generation time: 2m 34s
  Download time:   3s
  Total time:      2m 37s
  File size:       12.4 MB
```

These stats are also saved in the registry and can be viewed later with `--info`.

## Config

Copy `config.kling.example.jsonc` and edit it. The config file supports `//` comments.

### Model IDs

| Model ID | Resolution |
|---|---|
| `kling-video/v3.0/pro/text-to-video` | 1080p |
| `kling-video/v3.0/std/text-to-video` | 720p |

Resolution is controlled by the model tier (`pro` = 1080p, `std` = 720p). There is no separate resolution parameter.

### Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `model_id` | string | yes | Kling model ID (see above) |
| `aspect_ratio` | string | no | `"16:9"`, `"9:16"`, or `"1:1"` (default: `"16:9"`) |
| `duration` | int or null | no | Total length in seconds (3-15). Set to `null` to auto-calculate from shot durations. |
| `cfg_scale` | number | no | Prompt adherence, 0-1 (default: ~0.5) |
| `prompt` | string | no | Global prompt for style/context |
| `multi_shots` | boolean | no | Enable multishot mode |
| `shots` | array | no | Per-shot prompts when `multi_shots` is true |

### Multishot

Set `"multi_shots": true` and provide a `"shots"` array with 2-6 shots. Each shot has a `"prompt"` and `"duration"` (integer seconds). Shot durations must sum to 3-15 seconds.

```jsonc
{
    "model_id": "kling-video/v3.0/pro/text-to-video",
    "aspect_ratio": "16:9",
    "duration": null,
    "prompt": "Cinematic, warm lighting",
    "multi_shots": true,
    "shots": [
        {"prompt": "A sunrise over mountains", "duration": 3},
        {"prompt": "Camera pans to a river", "duration": 3},
        {"prompt": "A bird soars overhead", "duration": 4}
    ]
}
```
