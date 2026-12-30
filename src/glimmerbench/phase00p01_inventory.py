"""Point-in-time inventory, never authorizes chat or cleanup."""
from datetime import datetime, timezone
import http.client
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from . import desktop, metadata, display_review, phase00p02_live_guards as guards

ID = "phase00p01_inventory"
MANIFEST = Path("/usr/share/ollama/.ollama/models/manifests/registry.ollama.ai/library/muse-glimmer-1.5/latest")


def components(manifest):
    layers = json.loads(manifest.read_bytes())["layers"]
    sizes = {}
    for layer in layers:
        kind = layer["mediaType"].removeprefix("application/vnd.ollama.image.")
        if kind not in ("model", "projector", "draft"):
            continue
        digest = layer["digest"]
        if kind in sizes or not re.fullmatch("sha256:[0-9a-f]{64}", digest):
            raise ValueError("Unexpected package layer")
        blob = manifest.parents[4] / "blobs" / digest.replace(":", "-")
        size = blob.stat().st_size
        if type(layer["size"]) is not int or not size or layer["size"] != size:
            raise ValueError("Component size differs from manifest")
        sizes[kind] = size
    if set(sizes) != {"model", "projector", "draft"}:
        raise ValueError("Missing package layer")
    return sizes


def inventory(*, wake_gpu=False, expected_kv=None):
    data = {"id": ID, "observed_utc": datetime.now(timezone.utc).isoformat(), "live_enabled": False}
    issues = guards.lock_access_issues()
    service, checks = desktop.service(expected_kv=expected_kv) if expected_kv else desktop.service()
    issues.extend(checks)
    data["service"] = service
    if service["active"] and service["loopback"]:
        try:
            data["model"], checks = metadata.inspect()
            issues.extend(checks)
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError) as e:
            issues.append("Metadata unavailable or malformed (" + type(e).__name__ + ")")
    try:
        data["package_bytes"] = components(MANIFEST)
    except PermissionError:
        issues.append("Permission denied reading the Ollama manifest or checking component sizes")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        issues.append("Cannot verify package manifest")
    try:
        data["host"] = desktop.awake_sample() if wake_gpu else desktop.sample()
    except (OSError, ValueError) as e:
        if not wake_gpu:
            raise
        issues.append("Dedicated telemetry wake failed (" + type(e).__name__ + ")")
        data["host"] = desktop.sample()
    data["wake_gpu_requested"] = wake_gpu
    issues.extend(desktop.concerns(data["host"]))
    for section, scope, select in (("current_kernel", [], ["-k", "-b", "0"]),
                                   ("recent_service", ["--since", "2 minutes ago"], ["-u", "ollama", "-b", "0"]),
                                   ("previous_kernel", [], ["-k", "-b", "-1"])):
        try:
            result = desktop.journal(scope, *select)
        except (OSError, subprocess.TimeoutExpired):
            result = None
        data[section] = result
        if result is None:
            issues.append(section + " journal visibility needs review")
        elif section != "previous_kernel" and any(result.values()):
            if section == "current_kernel" and display_review.recorded(display_review.candidate(result)):
                data["journal_advisory"] = "Reviewed integrated GPU display-init timeout in this boot"
            else:
                issues.append(section + " fault needs review")
    data["blockers"] = issues
    return data


def save(report):
    directory = Path(".local/preflight")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / (uuid4().hex + ".json")
    with file.open("x") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    return file
