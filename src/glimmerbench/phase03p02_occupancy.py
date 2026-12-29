"""Measured input occupancy and matched effort comparisons, one cold chat per case."""
from copy import deepcopy
import hashlib
import inspect
import json
from statistics import median

from . import desktop, phase03p01_allocation as allocation, phase02p01_reuse as reuse
from . import phase01p01_first_load as first, policy

ID = "phase03p02_occupancy"
REPEAT = "phase03p02a_repeat"
EXTENSION = "phase03p02b_extension"
ORIGINAL_STOP = "573e0996e3924564a34d81beddc55224"
SECOND_STOP = "347cd44762e445938007be8aaf24ac1b"
POWER_RUN = "df0e88e13fde4e528c2d754e179ddd4b"
RELEASE_RUN = "40cc7c1bc82c4887aa7285d9c4d9567b"
DISPLAY_RUN = "fa7602b1038e49b6b4b5231f057e7e7a"
REVIEWED_STOP = DISPLAY_RUN
REVIEWED = {
    ORIGINAL_STOP: "9c79b81747eefbc7851955fdbfa27767497dbe159ac0f618097a21ece5a206e1",
    SECOND_STOP: "35330a102946fd0906f69bfc77281b59ae844ced0e45013fd98b68766aeb7674",
    POWER_RUN: "79568ec9fa87cd31412d0d5c87b01462678b3941f332762ee414262996643b75",
    RELEASE_RUN: "19cfc74a59bb81f90b70794e1276d5eabeb22f9f8de4fd77a7e9c95e0e6a4c21",
    DISPLAY_RUN: "7aa2caf79ac10c30ebd77acbdc20e177ddf456f137694f9cb309282693285d76",
}
POWER_STOP = "RuntimeError: Resource stop: Dedicated GPU power above configured cap"
DISPLAY_STOP = "RuntimeError: Display comparison requires enabled iGPU output and no enabled XTX output"
# First case without a verified pass. Only the fifth attempt stopped before dispatch.
NEXT_CASE = {ORIGINAL_STOP: 4, SECOND_STOP: 4, POWER_RUN: 4, RELEASE_RUN: 22, DISPLAY_RUN: 30}
CARRIED = NEXT_CASE[REVIEWED_STOP] - 1
PASS = "05058edd41d9442d86af2cf23a25abad"
FINGERPRINTS = {
    "cold_16384_dispatch.json": "2e4e3b211fa565cfc360884f65dde20e6177feb3ad670abecbcf0745ba3b3084",
    "cold_16384_response.json": "32afc4b9e9da3b48b89d69d33d8b45db50556704b3b0c71e15d3590c00d45166",
    "cold_16384_result.json": "d98e15e818918ef14586df7199bf610fb23dbfa307f0f117d9838466cf033ca4",
    "cold_8192_dispatch.json": "a32b0a78e4fb328f7f937f7871362c903502935aeb79cb8bc4b595d372ee0903",
    "cold_8192_response.json": "a5a823b04185744c39fda331b50c2a1a1960691a71d57bdec29fdf9157b021bc",
    "cold_8192_result.json": "5d418c758cb6a0b8aaa932928b655592cb580513c7af20b16c090f95dab15d74",
    "result.json": "ab2492dfa21ddfa444f61966a242ece82edef56d6fc06d1587c97f618edf8920",
    "samples.jsonl": "a5e75d3e0a44d756308ee9ebc417105450c1bd4d151d2dffa7518794926d2e08",
    "start.json": "1f26ac9d0ac9dc0713e55a211c44cdbdb099c990ccb4e20f649891c85dc0ae43",
}
TARGETS = (2048, 6144, 10240)
EXTENDED_TARGET = 20480
EFFORTS = ("low", "medium", "high", "xhigh")
MATCHED = {2048: EFFORTS, 10240: EFFORTS[::-1]}
POSITIONS = ("start", "middle", "end")
OUTPUT = 2048
RESERVE = 512
TOLERANCE_PERCENT = 2


def prerequisite(runs):
    allocation.prerequisite(runs)
    reuse.verify_run(runs, allocation.ID, PASS, FINGERPRINTS)
    return PASS


def fixture(target, position):
    """Fixed-width decimal pairs. Only the runtime can verify the rendered count."""
    # Estimate 151 template tokens from the 185-token boundary control, 31 for
    # the instructions and Python wrapper, and seven per six-digit pair.
    count = round((target - 182) / 7)
    index = {"start": 0, "middle": count // 2, "end": count - 1}[position]
    rows = []
    for i in range(count):
        # Disjoint key/value domains and no repeated keys. The answer cannot
        # be obtained from the position or from the digits of the key.
        key = 100000 + (i * 7919 + 7900) % 400000
        digest = hashlib.sha256(f"lookup-v1:7900:{target}:{i}".encode()).digest()
        value = 500000 + int.from_bytes(digest[:4], "big") % 500000
        rows.append((key, value))
    key, value = rows[index]
    prompt = ("Python 3. Look up the exact value printed by this code. Answer with the integer alone.\n"
              "values = {\n" + "".join(f"{k}: {v},\n" for k, v in rows) + f"}}\nprint(values[{key}])")
    return prompt, str(value)


def make_case(context, target, position, effort):
    if target * (100 + TOLERANCE_PERCENT) > 100 * (context - OUTPUT - RESERVE):
        raise ValueError("Insufficient output and context reserve")
    prompt, answer = fixture(target, position)
    body = first.plan()["request"]
    body["messages"][0]["content"] = prompt
    body["options"].update(num_ctx=context, num_predict=OUTPUT)
    body["think"] = effort
    return dict(label=f"ctx{context}_in{target:05d}_{position}_{effort}",
                part=ID if context == 16384 else EXTENSION, target_input=target,
                position=position, effort=effort, expected_visible=answer, request=body,
                prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())


def plan(sleep=False, resume=None):
    base = allocation.plan(sleep)
    margin = policy.ADVANCE_FREE_VRAM_BYTES / desktop.GIB
    cases = []
    for context in (16384, 32768):
        sizes = TARGETS if context == 16384 else (*TARGETS, EXTENDED_TARGET)
        for target in sizes:
            cases.append(make_case(context, target, "start", "low"))
            # Match the middle prompt across windows and efforts. Reverse
            # effort order on the longer matched input to limit order bias.
            for effort in MATCHED.get(target, ("low",)):
                cases.append(make_case(context, target, "middle", effort))
            cases.append(make_case(context, target, "end", "low"))
        if context == 16384:
            # Select the actual lowest-headroom 10K low case after its release.
            candidates = [c["label"] for c in cases if c["target_input"] == 10240 and c["effort"] == "low"]
            for i in range(1, 4):
                cases.append(dict(label=f"repeat_{i:02d}", part=REPEAT, repeat_candidates=candidates))
    limits = {**base["limits"], "step_minimum_free_vram_bytes_exclusive": policy.ADVANCE_FREE_VRAM_BYTES}
    del limits["consecutive_over_cap_stop"]
    data = {
        **base, "id": ID, "configuration": "occupancy-effort-v1", "fixture": "lookup-v1",
        "scorer": "lookup-integer-v1", "predecessor": PASS,
        "prerequisite": "Reviewed 8K/16K allocation pass, fresh iGPU admission under all client locks",
        "question": "How do actual code length, lookup position, requested effort and context affect exact retrieval, latency and VRAM?",
        "run_directory": f".local/runs/{ID}/<unique-run-id>/", "cases": cases,
        "max_requests": len(cases), "estimated_minutes": [25, 55], "queue_seconds": 5400,
        "max_evaluated_input": EXTENDED_TARGET * (100 + TOLERANCE_PERCENT) // 100,
        "input_tolerance_percent": TOLERANCE_PERCENT, "output_tokens": OUTPUT, "reserve_tokens": RESERVE,
        "limits": limits, "efforts": list(EFFORTS),
        "release_policy": "occupancy-release-v4",
        "display_policy": "occupancy-display-v2", "display_wait_seconds": 120,
        "display_condition": "Require active iGPU and zero enabled XTX outputs. Between calls only, "
                             "wait for a connected but inactive iGPU display under monitoring.",
        "thermal_policy": "junction-95-100-v2",
        "power_policy": "occupancy-power-v2",
        "measured_power": "Log watts, peak and above-cap sample count. Measured watts alone never stop the queue.",
        "recovery": base["recovery"] + " When residency clears, one changed service worker must "
                    "disappear by the next sample. GPU activity and memory may still be settling. "
                    "Only worker-free idle samples with RAM and VRAM recovered count toward release.",
        "repeat_rule": "Repeat the 16K/10240 low case with the least free VRAM three times. Earliest wins ties.",
        "stop_on": first.plan()["stop_on"] + ["wrong integer", "unverified input size or reserve",
                    "missing requested context or GPU activity", f"minimum free VRAM <={margin:g} GiB",
                    "changed configured power cap, missing power telemetry or changed cooling controls"],
        "advance_if": f"Every case exact, actual prompt within {TOLERANCE_PERCENT}%, >{margin:g} GiB "
                      "minimum free VRAM and verified release. Review before larger workloads.",
    }
    if resume is not None:
        if resume != REVIEWED_STOP:
            raise ValueError("Only the reviewed occupancy stop can be resumed")
        data.update(resume_from=resume, resume_sha256=REVIEWED[resume], carried_cases=CARRIED,
                    reviewed_history=dict(REVIEWED),
                    cases=cases[CARRIED:], max_requests=len(cases) - CARRIED,
                    estimated_minutes=[6, 20],
                    prerequisite=data["prerequisite"] + ", all reviewed stops intact and no later attempt")
        if not any(c["part"] == REPEAT for c in data["cases"]):
            del data["repeat_rule"]
    return data


def evidence_digest(path):
    """Pin every filename and byte of the original stopped run, including telemetry."""
    files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in path.iterdir()}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def resume_prefix(root):
    """Only the exact reviewed history authorizes a continuation under the client locks."""
    if not root.is_dir() or {p.name for p in root.iterdir()} != set(REVIEWED):
        raise RuntimeError("Resume requires exactly the reviewed attempts. Check run history.")
    return reviewed_prefix(root)


def reviewed_prefix(root):
    """Rebuild the contiguous verified prefix in attempt order, excluding any failed dispatch."""
    current = plan()
    # Validate the original power and hotspot rules without changing the new plan.
    historical_limits = deepcopy(current["limits"])
    historical_limits["consecutive_over_cap_stop"] = 3
    historical_limits["warning_critical_c"]["junction"] = [100, 105]
    scorer = inspect.getsource(first.answer_passes) + inspect.getsource(input_verified)
    keys = ("configuration", "fixture", "scorer", "model_digest", "output_tokens",
            "reserve_tokens", "input_tolerance_percent", "chat_seconds", "release_seconds")
    prefix = []
    parent = None
    for run, digest in REVIEWED.items():
        path = root / run
        if not path.is_dir() or evidence_digest(path) != digest:
            raise RuntimeError(f"Missing or changed reviewed occupancy evidence: {run}")
        start = json.loads((path / "start.json").read_text())
        old = start["plan"]
        result = json.loads((path / "result.json").read_text())
        offset = len(prefix)
        completed = NEXT_CASE[run] - 1
        stop = completed if run == DISPLAY_RUN else completed + 1
        expected_limits = historical_limits if run in (ORIGINAL_STOP, SECOND_STOP, POWER_RUN) else current["limits"]
        if (old["limits"] != expected_limits or start["scorer_sha256"] != hashlib.sha256(scorer.encode()).hexdigest()
                or old["cases"] != current["cases"][offset:] or any(old[k] != current[k] for k in keys)):
            raise RuntimeError("Occupancy conditions changed since the reviewed stop")
        if parent and (old.get("resume_from") != parent or result.get("resume_from") != parent
                       or old.get("resume_sha256") != REVIEWED[parent]
                       or old.get("carried_cases") != offset or result.get("carried_cases") != offset
                       or result.get("attempted_this_run") != stop - offset):
            raise RuntimeError("Incorrect occupancy resume lineage")
        cases = result["cases"]
        expected = current["cases"][offset:stop]
        if (result["status"] != "failed" or result["passed"] or not cases
                or [c["label"] for c in cases] != [c["label"] for c in expected]
                or cases[-1]["release"] != result["release"]):
            raise RuntimeError("Unexpected occupancy stop or incomplete prior passes")
        if run == DISPLAY_RUN:
            dispatches = {p.name for p in path.glob("*_dispatch.json")}
            if (result["release"] != "verified" or result["cleanup_error"] is not None
                    or result["error"] != DISPLAY_STOP or old.get("enabled_outputs") != {"0x164e": 1, "0x744c": 0}
                    or dispatches != {c["label"] + "_dispatch.json" for c in expected}):
                raise RuntimeError("Unexpected display stop or dispatch history")
        elif cases[-1]["passed"]:
            raise RuntimeError("Expected failed final case")
        elif run == POWER_RUN:
            if (result["release"] != "verified" or result["cleanup_error"] is not None
                    or result["error"] != POWER_STOP or cases[-1].get("error") != POWER_STOP
                    or cases[-1]["answer"] is not None):
                raise RuntimeError("Unexpected power stop or unverified recovery")
        elif (result["release"] != "unverified"
              or result["cleanup_error"] != "RuntimeError: Worker changed during release"):
            raise RuntimeError("Unexpected prior release stop")
        for spec, case in zip(expected[:completed - offset], cases[:completed - offset]):
            resolved = resolve(spec, current["cases"], prefix)
            if (not all(case[k] is True for k in ("passed", "hardware", "answer", "input_verified", "headroom"))
                    or case["release"] != "verified" or case["prompt_sha256"] != resolved["prompt_sha256"]
                    or case.get("repeat_of") != resolved.get("repeat_of")
                    or json.loads((path / (case["label"] + "_result.json")).read_text()) != case):
                raise RuntimeError("Incomplete prior pass: " + case["label"])
            prefix.append(case)
        parent = run
    if len(prefix) != CARRIED:
        raise RuntimeError("Incomplete reviewed prefix")
    return prefix


def resolve(case, cases, records):
    if case["part"] != REPEAT:
        return case
    candidates = [r for r in records if r["label"] in case["repeat_candidates"] and r["passed"]]
    if len(candidates) != len(case["repeat_candidates"]):
        raise RuntimeError("Incomplete repeat prerequisites")
    selected = min(candidates, key=lambda r: r["min_free_vram_bytes"])["label"]
    original = next(c for c in cases if c["label"] == selected)
    return {**original, "label": case["label"], "part": REPEAT, "repeat_of": selected}


def input_verified(count, target, context):
    return (type(count) is int and count > 0
            and abs(count - target) * 100 <= TOLERANCE_PERCENT * target
            and count + OUTPUT + RESERVE <= context)


def preview(data):
    """Keep long synthetic tables out of terminal output. The live manifest retains them."""
    result = deepcopy(data)
    for case in result["cases"]:
        if "request" in case:
            message = case["request"]["messages"][0]
            text = message["content"]
            case["prompt_bytes"] = len(text.encode())
            message["content"] = text[:125] + "\n... [table abbreviated in preview] ...\n" + text[-50:]
    return result


def summary(records, planned):
    """Report only fully passed position sets and effort-matched observations."""
    levels = {}
    for context in (16384, 32768):
        passed = [r for r in records if r["requested_context"] == context and r["passed"]
                  and r["part"] != REPEAT and r["effort"] == "low"]
        levels[str(context)] = [target for target in (*TARGETS, EXTENDED_TARGET)
                                if {r["position"] for r in passed if r["target_input"] == target}
                                == set(POSITIONS)]
    repeats = [r["min_free_vram_bytes"] / desktop.GIB for r in records
               if r["part"] == REPEAT and r["passed"]]
    return dict(planned=planned, attempted=len(records), passed=sum(r["passed"] for r in records),
                exact_answers=sum(r["answer"] is True for r in records),
                verified_low_input_targets=levels,
                repeat_free_gib_range=[min(repeats), max(repeats)] if len(repeats) == 3 else None)


def comparisons(records):
    """One row per window and effort. Only compare fully matched prompt sets."""
    rows = []
    for context in (16384, 32768):
        for target in MATCHED:
            group = [r for r in records if r["part"] != REPEAT and r["requested_context"] == context
                     and r["target_input"] == target and r["position"] == "middle"]
            if (len(group) != len(EFFORTS) or {r["effort"] for r in group} != set(EFFORTS)
                    or len({r["prompt_sha256"] for r in group}) != 1 or not all(r["passed"] for r in group)):
                continue
            low = next(r for r in group if r["effort"] == "low")
            for r in group:
                rows.append(dict(context=context, target=target, actual=r["metrics"]["prompt_eval_count"],
                                 effort=r["effort"], seconds=r["request_seconds"],
                                 delta_vs_low_seconds=r["request_seconds"] - low["request_seconds"],
                                 load=r["load_seconds"],
                                 first_visible=r["first_visible_seconds"], generated=r["metrics"]["eval_count"],
                                 prompt_tps=r["metrics"]["prompt_reported_tps"],
                                 generation_tps=r["metrics"]["generation_reported_tps"],
                                 min_free_gib=r["min_free_vram_bytes"] / desktop.GIB))
    return rows


def review(root):
    """Review the latest attempt alongside all earlier reviewed failures."""
    folder = root / ID
    paths = list(folder.glob("*"))
    prefix = []
    parent = None
    if len(paths) == 1:
        path = paths[0]
    elif len(paths) in (len(REVIEWED), len(REVIEWED) + 1) and set(REVIEWED).issubset(p.name for p in paths):
        prefix = reviewed_prefix(folder)
        if len(paths) == len(REVIEWED):
            path, parent = folder / REVIEWED_STOP, list(REVIEWED)[-2]
            # This attempt is also the report being displayed. Include its
            # records only once.
            prefix = prefix[:NEXT_CASE[parent] - 1]
        else:
            path, = [p for p in paths if p.name not in REVIEWED]
            parent = REVIEWED_STOP
        for run in REVIEWED:
            if run == path.name:
                continue
            if run == DISPLAY_RUN:
                print(f"Prior run {run} stopped at the display check before case 30. Case 29 release verified.")
            elif run == POWER_RUN:
                print(f"Prior run {run} stopped on measured power in case 4. Release verified, answer unscored.")
            else:
                print(f"Prior run {run} stopped with case {NEXT_CASE[run]} release unverified.")
        print(f"Carrying {len(prefix)} verified passes from earlier attempts.")
    else:
        raise ValueError(f"Unexpected run history under {folder}")
    print(path)
    if not (path / "result.json").is_file():
        raise ValueError("No terminal evidence. Inspect dispatch, case and sample files before recovery.")
    data = json.loads((path / "result.json").read_text())
    if prefix:
        manifest = json.loads((path / "start.json").read_text())["plan"]
        if (manifest.get("resume_from") != parent or manifest.get("resume_sha256") != REVIEWED[parent]
                or data.get("resume_from") != parent or data.get("carried_cases") != len(prefix)
                or data.get("attempted_this_run") != len(data["cases"])):
            raise ValueError("Unlinked occupancy attempts")
    elif data.get("resume_from"):
        raise ValueError("Missing original occupancy evidence")
    combined = prefix + data["cases"]
    planned = [c["label"] for c in plan()["cases"]]
    labels = [c["label"] for c in combined]
    if labels != planned[:len(labels)] or (data["passed"] and labels != planned):
        raise ValueError("Unexpected or incomplete case order")
    for case in data["cases"]:
        if json.loads((path / (case["label"] + "_result.json")).read_text()) != case:
            raise ValueError(f"Case evidence disagrees with summary for {case['label']}")
    if data["matched_efforts"] != comparisons(combined) or data["result"] != summary(combined, len(planned)):
        raise ValueError("Stored comparison disagrees with case evidence")
    print(json.dumps({k: v for k, v in data.items() if k not in ("cases", "matched_efforts")}, indent=2))

    def number(value):
        return "-" if value is None else f"{value:.3f}"

    print("case  input  generated  load_s  visible_s  total_s  min_free_GiB  peak_W  over_cap_samples  hardware  answer  release  passed")
    boundaries = {NEXT_CASE[run] - 1 for run in REVIEWED if NEXT_CASE[run] <= len(prefix) + 1}
    for index, case in enumerate(combined):
        if prefix and index in boundaries:
            print("--- resumed attempt ---")
        metrics = case.get("metrics", {})
        free = case.get("min_free_vram_bytes")
        print(case["label"], metrics.get("prompt_eval_count"), metrics.get("eval_count"),
              number(case.get("load_seconds")), number(case.get("first_visible_seconds")),
              number(case.get("request_seconds")), number(free / desktop.GIB if free is not None else None),
              case.get("peak_power_w"), case.get("over_cap_samples"),
              case["hardware"], case["answer"], case["release"], case["passed"])
    print("Paired total seconds minus low, complete four-effort groups only")
    for effort in EFFORTS[1:]:
        deltas = [row["delta_vs_low_seconds"] for row in data["matched_efforts"] if row["effort"] == effort]
        if deltas:
            print(f"{effort}  {len(deltas)}/{2*len(MATCHED)} pairs  median {median(deltas):+.3f} s  "
                  f"range {min(deltas):+.3f} to {max(deltas):+.3f} s")
    return 0 if data["passed"] else 2
