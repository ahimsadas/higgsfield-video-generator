#!/usr/bin/env python3
"""Higgsfield Video Generator — Kling 3.0 Multishot"""

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


# ---------------------------------------------------------------------------
# Kling 3.0 constraints (verified against API)
# ---------------------------------------------------------------------------
MIN_SHOTS = 2
MAX_SHOTS = 6
MIN_DURATION = 3
MAX_DURATION = 15
VALID_ASPECT_RATIOS = {"16:9", "9:16", "1:1"}


# ---------------------------------------------------------------------------
# Config loading (supports // line comments in JSONC)
# ---------------------------------------------------------------------------
def load_config(path):
    p = Path(path)
    if not p.exists():
        print(f"FAIL: Config file not found: {path}")
        sys.exit(1)

    raw = p.read_text()
    lines = [ln for ln in raw.splitlines() if not ln.lstrip().startswith("//")]
    cleaned = "\n".join(lines)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        print(f"FAIL: Invalid JSON in config: {e}")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_config(config):
    errors = []

    # model_id
    model_id = config.get("model_id")
    if not model_id:
        errors.append("Missing 'model_id'")
        return errors
    if "kling" not in model_id.lower():
        errors.append(f"Unsupported model: '{model_id}'. Only Kling models are supported.")
        return errors

    # aspect_ratio
    ar = config.get("aspect_ratio", "16:9")
    if ar not in VALID_ASPECT_RATIOS:
        errors.append(f"Invalid aspect_ratio '{ar}'. Options: {sorted(VALID_ASPECT_RATIOS)}")

    # duration (integer 3-15, or null to auto-calculate from shots)
    dur_top = config.get("duration")
    if dur_top is not None:
        if not isinstance(dur_top, int):
            errors.append(f"'duration' must be an integer or null, got {type(dur_top).__name__}")
        elif dur_top < MIN_DURATION or dur_top > MAX_DURATION:
            errors.append(f"'duration' must be {MIN_DURATION}-{MAX_DURATION}, got {dur_top}")

    # cfg_scale (optional, 0-1)
    if "cfg_scale" in config:
        cfg = config["cfg_scale"]
        if not isinstance(cfg, (int, float)):
            errors.append(f"'cfg_scale' must be a number, got {type(cfg).__name__}")
        elif cfg < 0 or cfg > 1:
            errors.append(f"'cfg_scale' must be 0-1, got {cfg}")

    # shots
    shots = config.get("shots", [])
    if not isinstance(shots, list):
        errors.append("'shots' must be an array")
    elif config.get("multi_shots", False):
        if len(shots) < MIN_SHOTS or len(shots) > MAX_SHOTS:
            errors.append(f"multi_shots requires {MIN_SHOTS}-{MAX_SHOTS} shots, got {len(shots)}")
        total_dur = 0
        for i, shot in enumerate(shots):
            if not str(shot.get("prompt", "")).strip():
                errors.append(f"Shot {i+1}: missing or empty 'prompt'")
            dur = shot.get("duration")
            if dur is None:
                errors.append(f"Shot {i+1}: missing 'duration'")
            elif not isinstance(dur, int):
                errors.append(f"Shot {i+1}: duration must be an integer, got {type(dur).__name__}")
            else:
                total_dur += dur
        if total_dur > MAX_DURATION:
            errors.append(f"Total shot duration must be <= {MAX_DURATION}s, got {total_dur}s")
        elif total_dur < MIN_DURATION:
            errors.append(f"Total shot duration must be >= {MIN_DURATION}s, got {total_dur}s")
        # Auto-fill or check match
        if dur_top is None and total_dur > 0:
            config["duration"] = total_dur
        elif isinstance(dur_top, int) and total_dur > 0 and total_dur != dur_top:
            errors.append(f"Shot durations ({total_dur}s) must equal top-level duration ({dur_top}s)")
    elif dur_top is None:
        errors.append("'duration' is required (integer 3-15) when multi_shots is off")

    return errors


# ---------------------------------------------------------------------------
# Build API arguments (verified parameter names)
# ---------------------------------------------------------------------------
def build_arguments(config):
    args = {}

    prompt = config.get("prompt", "")
    if prompt:
        args["prompt"] = prompt

    args["aspect_ratio"] = config.get("aspect_ratio", "16:9")
    args["duration"] = config["duration"]

    if "cfg_scale" in config:
        args["cfg_scale"] = config["cfg_scale"]

    # Multishot: requires both the boolean toggle AND the prompt array
    shots = config.get("shots", [])
    if shots and config.get("multi_shots", False):
        args["multi_shots"] = True
        args["multi_prompt"] = [
            {"prompt": s["prompt"], "duration": s["duration"]}
            for s in shots
        ]

    return args


# ---------------------------------------------------------------------------
# Download result
# ---------------------------------------------------------------------------
def download_video(url, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(output_dir, f"video_{ts}.mp4")
    print(f"  Saving to {filepath} ...")
    try:
        urllib.request.urlretrieve(url, filepath)
    except Exception as e:
        print(f"FAIL: Download failed: {e}")
        sys.exit(1)
    print(f"  Saved: {filepath}")
    return filepath


def extract_video_url(result):
    if not isinstance(result, dict):
        return None
    for key in ("output", "video", "result", "data"):
        nested = result.get(key)
        if isinstance(nested, dict):
            url = nested.get("video_url") or nested.get("url")
            if url:
                return url
    return result.get("video_url") or result.get("url")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Generate multishot videos via Higgsfield (Kling 3.0)"
    )
    parser.add_argument("--config", help="Path to JSON/JSONC config file (required for generation)")
    parser.add_argument("--output", default="./output", help="Output directory (default: ./output)")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Validate config and show API arguments without submitting (saves credits)"
    )
    parser.add_argument("--status", metavar="REQUEST_ID", help="Check status of a request")
    parser.add_argument("--download", metavar="REQUEST_ID", help="Download result of a completed request")
    parser.add_argument("--cancel", metavar="REQUEST_ID", help="Cancel a queued request")
    args = parser.parse_args()

    # --- Quick actions (status / download / cancel) ---
    if args.status or args.download or args.cancel:
        try:
            from higgsfield_client import SyncClient
            from higgsfield_client.types_ import Completed, Failed, NSFW, Cancelled
        except ImportError:
            print("FAIL: higgsfield-client not installed. Run: pip install higgsfield-client")
            sys.exit(1)
        client = SyncClient()

        if args.status:
            status = client.status(args.status)
            print(f"Request: {args.status}")
            print(f"Status:  {type(status).__name__}")
            sys.exit(0)

        if args.cancel:
            status = client.status(args.cancel)
            sname = type(status).__name__
            if sname == "Queued":
                client.cancel(args.cancel)
                print(f"Request {args.cancel}: Cancelled")
            else:
                print(f"Request {args.cancel}: cannot cancel (status: {sname})")
            sys.exit(0)

        if args.download:
            rid = args.download
            print(f"Checking request {rid} ...")
            status = client.status(rid)
            sname = type(status).__name__
            if not isinstance(status, Completed):
                print(f"Cannot download — status is: {sname}")
                sys.exit(1)
            print(f"Status: Completed — fetching result ...")
            result = client.result(rid)
            video_url = extract_video_url(result)
            if not video_url:
                print("FAIL: Could not find video URL in response.")
                print(f"  Raw: {json.dumps(result, indent=2, default=str)}")
                sys.exit(1)
            download_video(video_url, args.output)
            print("Done!")
            sys.exit(0)

    if not args.config:
        parser.error("--config is required for generation")


    # === Step 1: Credentials ================================================
    print("[1/6] Checking credentials ...")
    api_key = os.getenv("HF_API_KEY")
    api_secret = os.getenv("HF_API_SECRET")
    hf_key = os.getenv("HF_KEY")
    if not hf_key:
        if not api_key or api_key == "your-api-key-here":
            print("FAIL: Set HF_API_KEY in .env")
            sys.exit(1)
        if not api_secret or api_secret == "your-api-secret-here":
            print("FAIL: Set HF_API_SECRET in .env")
            sys.exit(1)
    print("[1/6] Credentials OK")

    # === Step 2: Load config =================================================
    print(f"[2/6] Loading config: {args.config} ...")
    config = load_config(args.config)
    print("[2/6] Config loaded")

    # === Step 3: Validate ====================================================
    print("[3/6] Validating config ...")
    errors = validate_config(config)
    if errors:
        print("[3/6] Validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    model_id = config["model_id"]
    tier = "pro (1080p)" if "/pro/" in model_id else "std (720p)"
    print(f"[3/6] Valid — Kling 3.0 {tier}")

    # === Step 4: Initialize SDK ==============================================
    print("[4/6] Initializing SDK ...")
    try:
        from higgsfield_client import SyncClient
        from higgsfield_client.types_ import Completed, Failed, NSFW, Cancelled
    except ImportError:
        print("FAIL: higgsfield-client not installed. Run: pip install higgsfield-client")
        sys.exit(1)
    client = SyncClient()
    print("[4/6] SDK ready")

    # === Step 5: Build arguments & submit ====================================
    arguments = build_arguments(config)

    # Print summary
    print()
    print(f"  Model:        {model_id}")
    print(f"  Tier:         {tier}")
    print(f"  Duration:     {arguments['duration']}s")
    print(f"  Aspect ratio: {arguments['aspect_ratio']}")
    if arguments.get("prompt"):
        print(f"  Prompt:       {arguments['prompt'][:80]}")
    if arguments.get("multi_shots"):
        shots = config["shots"]
        print(f"  Multi-shots:  {len(shots)}")
        for i, s in enumerate(shots):
            print(f"    [{i+1}] {s['duration']}s — {s['prompt'][:60]}")
    print()

    if args.dry_run:
        print("=== DRY RUN — arguments that would be sent ===")
        print(json.dumps(arguments, indent=2))
        print("=== End dry run (nothing submitted, no credits used) ===")
        sys.exit(0)

    print("[5/6] Submitting to Higgsfield API ...")
    try:
        controller = client.submit(model_id, arguments=arguments)
    except Exception as e:
        print(f"FAIL: Submit error: {e}")
        sys.exit(1)
    print(f"[5/6] Submitted — request_id: {controller.request_id}")

    # === Step 6: Poll, check, download =======================================
    print("[6/6] Waiting for generation ...")
    last_type = None
    final_status = None
    try:
        for status in controller.poll_request_status():
            stype = type(status).__name__
            if stype != last_type:
                print(f"  Status: {stype}")
                last_type = stype
            final_status = status
    except Exception as e:
        print(f"FAIL: Polling error: {e}")
        sys.exit(1)

    if isinstance(final_status, Failed):
        print("FAIL: Generation failed on server.")
        sys.exit(1)
    if isinstance(final_status, NSFW):
        print("FAIL: Flagged as NSFW content.")
        sys.exit(1)
    if isinstance(final_status, Cancelled):
        print("FAIL: Request was cancelled.")
        sys.exit(1)
    if not isinstance(final_status, Completed):
        print(f"FAIL: Unexpected final status: {type(final_status).__name__}")
        sys.exit(1)

    print("  Fetching result ...")
    try:
        result = controller.get()
    except Exception as e:
        print(f"FAIL: Could not fetch result: {e}")
        sys.exit(1)

    video_url = extract_video_url(result)
    if not video_url:
        print("FAIL: Could not find video URL in API response.")
        print(f"  Raw result: {json.dumps(result, indent=2, default=str)}")
        sys.exit(1)

    download_video(video_url, args.output)
    print("[6/6] Done!")


if __name__ == "__main__":
    main()
