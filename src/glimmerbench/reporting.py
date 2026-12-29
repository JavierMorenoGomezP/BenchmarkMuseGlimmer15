"""Console output for programming queues. The complete evidence stays in result.json."""
from collections import Counter
from statistics import median

from .desktop import GIB


MISSES = {"wrong_edit": "edit", "wrong_regression": "prediction", "invalid_format": "format",
          "length": "output limit", "tool_call": "tool call"}


def programming_report(plan, data, path):
    specs = plan["cases"]
    verified = [row for row in data["cases"] if row["comparison_verified"]]
    correct = sum(row["answer"] is True for row in verified)
    lines = [
        f'\n{plan["id"]}  |  {data["status"].upper()}',
        f'{len(verified)}/{len(specs)} calls verified  |  {correct}/{len(verified)} correct'
        if verified else f'0/{len(specs)} calls verified  |  No scored answers',
        f'Hardware {"OK" if data["hardware"] else "incomplete"}  |  Release {data["release"]}',
    ]
    for key, label in (("error", "Stop"), ("cleanup_error", "Cleanup")):
        if data.get(key):
            lines.append(f'{label}  {data[key]}')
    if verified:
        by_budget = len({c["effort"] for c in specs}) == 1
        if by_budget:
            groups = sorted({(c["request"]["options"]["num_ctx"], c["request"]["options"]["num_predict"])
                             for c in specs})
            heading = "Window  Output"
        else:
            groups = list(dict.fromkeys(c["effort"] for c in specs))
            heading = "Effort"
        width = max(8, len(heading))
        lines.extend(["", f'{heading:<{width}} {"Correct":>7}  {"Median s":>8}  {"Gen tok/s":>9}  Misses'])
        for group in groups:
            if by_budget:
                rows = [r for r in verified if (r["requested_context"], r["output_allowance"]) == group]
                ctx, cap = group
                label = f"{ctx//1024:>5}K  {cap:>6,}"
            else:
                rows = [r for r in verified if r["effort"] == group]
                label = group
            if not rows:
                continue
            counts = Counter(r["quality"]["outcome"] for r in rows)
            score = f'{counts.pop("pass", 0)}/{len(rows)}'
            elapsed = median(r["request_seconds"] for r in rows)
            speed = median(r["metrics"]["generation_reported_tps"] for r in rows)
            misses = ", ".join(f"{MISSES.get(k, k)} {n}" for k, n in sorted(counts.items()))
            lines.append(f'{label:<{width}} {score:>7}  {elapsed:8.1f}  {speed:9.1f}  {misses or "-"}')
        if data["comparison_verified"] and data["status"] == "completed":
            if "smallest_common_output" in data["result"]:
                minima = []
                for ctx, result in data["result"]["by_context"].items():
                    cap = result["smallest_passing_output"]
                    choice = f"{cap:,}" if cap else "control failed"
                    minima.append(f"{int(ctx)//1024}K  {choice}")
                lines.append("\nSmallest passing output  |  " + "  |  ".join(minima))
                common = data["result"]["smallest_common_output"]
                lines.append("Across all windows  " + (f"{common:,} tokens" if common else "none qualified"))
            perfect = data["result"].get("perfect_efforts")
            if perfect is not None:
                lines.append("\nPassed every task  " + (", ".join(perfect) or "none"))
        free = min(r["min_free_vram_bytes"] for r in verified) / GIB
        lines.append(f"Minimum free VRAM on verified calls  {free:.2f} GiB")
    lines.append(f'Full results  {path / "result.json"}')
    return "\n".join(lines)
