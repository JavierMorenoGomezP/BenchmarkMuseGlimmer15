"""Only four local metadata routes. Direct numeric TCP, no redirects or proxy."""
import hashlib
import http.client
import json

from . import profile

ROUTES = ("version", "tags", "show", "ps")


def read_metadata(route):
    if route not in ROUTES:
        raise ValueError("Unsupported metadata route")
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=3)
    try:
        payload = json.dumps({"model": profile()["tag"]}) if route == "show" else None
        conn.request("POST" if payload else "GET", "/api/" + route, payload,
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"{route} HTTP {response.status}")
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Oversize metadata")
        return json.loads(raw)
    finally:
        conn.close()


def model_rows(data):
    rows = data["models"]
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Malformed model list")
    return rows


def inspect(read=read_metadata):
    p = profile()
    tags = model_rows(read("tags"))
    rows = [r for r in tags if r.get("name") == p["tag"]]
    if len(rows) != 1:
        raise ValueError("Expected one matching installed tag")
    tag, = rows
    show = read("show")
    capabilities = show["capabilities"]
    if not isinstance(capabilities, list) or not all(isinstance(v, str) for v in capabilities):
        raise ValueError("Malformed capability list")
    if not all(isinstance(r.get("name"), str) and r["name"] for r in tags):
        raise ValueError("Malformed installed tag")
    info = show["model_info"]
    template = show["template"]
    h = hashlib.sha256(template.encode()).hexdigest()
    d = show["details"]
    report = {
        "runtime": read("version")["version"], "installed_tags": [r["name"] for r in tags],
        "tag": tag["name"], "digest": tag["digest"].removeprefix("sha256:"),
        "architecture": info["general.architecture"], "weight_format": d["format"],
        "weight_quantization": d["quantization_level"], "parameters": info["general.parameter_count"],
        "model_context": info[p["architecture"] + ".context_length"],
        "serving_context": show.get("serving_context_length"), "template_sha256": h,
        "advertised_efforts": show["thinking"]["values"], "default_effort": show["thinking"]["default"],
        "resident_count": len(model_rows(read("ps"))),
    }
    for key in ("parameters", "model_context", "serving_context"):
        if type(report[key]) is not int or report[key] <= 0:
            raise ValueError("Malformed " + key)
    blockers = [f"Changed {key}" for key in report if key in p and report[key] != p[key]]
    if ("completion" not in show["capabilities"] or "thinking" not in show["capabilities"]
            or tag["details"]["quantization_level"] != p["weight_quantization"]
            or tag.get("remote_host") or show.get("remote_host")
            or tag.get("remote_model") or show.get("remote_model")):
        blockers.append("Local model capabilities or identity differ")
    if report["resident_count"]:
        blockers.append("Resident model")
    return report, blockers
