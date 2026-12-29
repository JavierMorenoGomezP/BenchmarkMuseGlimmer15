"""Frozen synthetic repairs for 07a. Model text is data for the restricted expression checker."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from random import Random

from . import programming


@dataclass(frozen=True)
class Repair:
    family: str
    contract: str
    inputs: str | dict
    # Insertion order is the evaluation order. Only earlier holes are in scope.
    holes: dict
    examples: tuple
    vectors: tuple
    oracle: object
    driver: object = None


def _sample(seed, domains, count=320):
    values = list(product(*domains))
    return tuple(Random(seed).sample(values, min(count, len(values))))


def _timeout(old, sec, ms, rev, expected):
    def decode(value, multiplier):
        return 2500 if value == -1 else value * multiplier
    present = [decode(x, unit) for x, unit in ((sec, 1000), (ms, 1)) if x != -2]
    value = present[-1] if present else old
    if expected != -1 and expected != rev:
        status = 409
    elif len(set(present)) > 1 or value > 60000:
        status = 422
    else:
        status = 204 if value == old else 200
    stored = value if status == 200 else old
    return (decode(sec, 1000) if sec != -2 else -2), decode(ms, 1), status, stored, rev + int(status == 200), (stored + 999) // 1000


def _range(total, page, size, offset, limit):
    width = min(50, size if limit == -1 else limit)
    anchor = (page - 1) * size if offset == -999 else (offset if offset >= 0 else total + offset)
    start = min(total, max(0, anchor))
    end = min(start + width, total)
    token = end if end < total else -1
    legacy = end // size + 1 if token >= 0 and end % size == 0 else 0
    return start, end - 1 if end > start else -1, token, legacy


def _replica(epoch, tick, dead, writer, incoming, seq, deleted, source):
    distance = (seq - tick) % 16
    if incoming != epoch:
        wins = incoming > epoch
    elif distance:
        wins = distance < 8
    else:
        wins = (deleted, -source) > (dead, -writer)
    return wins, (incoming * 16 + seq if wins else epoch * 16 + tick), (
        deleted if wins else dead), (source if wins else writer)


def _watermark(base, pending, seq, snapshot):
    # pending is a single absolute sequence number. Simulate applying an ordered prefix.
    seen = {n for n in (pending, seq) if n > base}
    if snapshot and seq > base:
        base = seq
    while base + 1 in seen:
        base += 1
    future = sorted(n for n in seen if n > base)
    return base, future[0] if future else -1, len(future) > 1, (base + 1 if future else -1)


def _lease(cap, other, held, expiry, now, version, expected, want, ttl):
    active = held if expiry > now else 0
    if expected != version:
        code = 409
    elif want and ttl == 0:
        code = 422
    elif want + other > cap:
        code = 429
    else:
        code = 200
    amount = want if code == 200 else active
    until = (now + ttl if code == 200 else expiry) if amount else 0
    changed = (amount, until) != (active, expiry if active else 0)
    return code, amount, until, version + int(changed), cap - other - amount


def _move(a, b, limit, units, rev, expected, last, key, prev):
    if key == last:
        code = 208 if prev == units else 409
    elif key < last or expected != rev:
        code = 412
    else:
        code = 200 if units <= a and b + units <= limit else 429
    moved = units if code == 200 else 0
    return code, a - moved, b + moved, rev + int(bool(moved)), key if moved else last


def _lease_vectors():
    rng = Random(7904)
    for _ in range(480):
        cap = rng.choice((3, 5, 10))
        other = rng.randrange(cap + 1)
        yield (cap, other, rng.randrange(cap - other + 1), rng.choice((8, 10, 13)), 10,
               3, rng.choice((2, 3, 3)), rng.randrange(7), rng.choice((0, 1, 3)))


REPAIRS = {
    "timeout": Repair("api_migration", """Migrate the PATCH path across decoder.py, store.py and legacy.py.
old is the stored timeout in milliseconds (0..60000). sec and ms are simultaneous
integer wire fields. -2 means omitted, -1 resets to 2500 ms, otherwise use their
named units. Zero is literal. Return both decoded fields in ms (-2 for omitted)
even on rejection. Both fields, when present, must agree after decoding.
Return status 409 first if expected is neither -1 (wildcard) nor rev. Otherwise 422
for disagreement or a decoded timeout above 60000 ms. No field or no effective
change gives 204. A change gives 200. Only 200 writes and increments the revision.
Return stored milliseconds, resulting revision and legacy seconds rounded UP from
the resulting stored value, even on rejection.""",
        "old sec ms rev expected", dict(seconds_ms=int, millis=int, status=int, stored=int, revision=int, legacy=int),
        ((2701, -1, 2500, 8, -1), (2701, 3, 3001, 8, 7)),
        _sample(7900, ((0, 1999, 2500, 3000, 60000), (-2, -1, 0, 3, 60, 61),
                       (-2, -1, 0, 2500, 3000, 3001, 60000, 60001), (4, 8), (-1, 4, 8))), _timeout),
    "paging": Repair("api_migration", """Repair a request adapter, SQL slice and backward-compatible response.
total rows use zero-based indices. Legacy page >=1 and size >=1 are always present.
New offset and limit independently override the old fields. Only -999 means offset
omitted. A negative explicit offset counts from the end. The legacy start always
uses the original size, even if a limit is supplied. Clamp start to [0,total].
limit=-1 means omitted. Cap the requested positive width at 50. SQL needs first
and inclusive last (-1 when empty). Emit the next offset token only if more rows
remain, else -1. Emit the one-based legacy page that begins exactly at that next
offset, or 0 if no such page or no continuation. Keep the original legacy size.""",
        "total page size offset limit", dict(first=int, last=int, token=int, legacy_page=int),
        ((103, 2, 60, -999, -1), (70, 5, 7, -15, 8)),
        _sample(7901, ((0, 1, 13, 50, 77, 134), (1, 2, 6), (1, 5, 7, 51, 60),
                       (-999, -200, -11, -1, 0, 19, 51, 200), (-1, 1, 7, 10, 50, 80))), _range),
    "replica": Repair("event_order", """Repair a replicated record reducer. Current state is (epoch,tick,dead,writer).
Incoming event is (incoming,seq,deleted,source). dead and deleted are bool.
A higher epoch wins unconditionally and a lower epoch loses. Within one epoch
ticks wrap modulo 16. A forward jump strictly less than half the ring wins, a
half-turn or backward jump loses. Only for EQUAL ticks does deletion beat a live
record, then smaller writer ID wins. An identical record is ignored. A strictly
newer live record can resurrect a deletion. Return whether incoming wins, then
the winning epoch*16+tick, tombstone flag and writer ID as one atomic result.""",
        "epoch tick dead writer incoming seq deleted source",
        dict(accept=bool, stamp=int, tombstone=bool, owner=int),
        ((5, 15, True, 2, 5, 0, False, 6), (5, 3, False, 1, 5, 3, True, 9)),
        _sample(7902, ((5,), (0, 1, 7, 8, 15), (False, True), (2,), (4, 5, 6),
                       (0, 1, 7, 8, 9, 15), (False, True), (1, 2, 3)), 640), _replica),
    "watermark": Repair("event_order", """Repair a one-slot reorder buffer in a log consumer.
base is the largest applied contiguous sequence. pending is -1 or a buffered
delta strictly greater than base+1. A delta at seq applies only at the next
contiguous position. A snapshot (snapshot=True) covers everything through seq.
Ignore sequences <= base. A snapshot can cover a pending delta at the same seq. After applying, drain any newly contiguous
buffered delta. Discard covered deltas. If two distinct future deltas compete
for the slot, retain the smaller and raise overflow for this call only.
Return the resulting watermark, buffered sequence (-1 for empty), overflow bool,
and the first missing sequence to request (-1 when the slot ends empty).""",
        "base pending seq snapshot", dict(mark=int, buffered=int, overflow=bool, request=int),
        ((9, 14, 13, True), (9, 14, 12, False)),
        tuple((b, p, q, snap) for b in (0, 1, 7, 19, 50) for p in (-1, b+2, b+3, b+8)
              for q in range(max(0, b-2), b+11) for snap in (False, True)), _watermark),
    "lease": Repair("reservations", """Repair compare-and-swap lease replacement. Time is integral.
cap is total units. other is live usage by everyone else. First remove our old
held units if expiry <= now. Normalize an empty lease to amount=until=0. This
cleanup survives rejection and does not advance version. Check in order:
stale expected version gives 409, positive want with zero ttl gives 422, insufficient
capacity gives 429. Otherwise atomically REPLACE our lease with want units ending
at now+ttl, or cancel for want=0, status 200. Increment version exactly when this
changes the normalized (amount,until) pair. Return status, resulting amount and
absolute deadline, resulting version, and remaining free units. Inputs nonnegative.""",
        "cap other held expiry now version expected want ttl",
        dict(status=int, amount=int, until=int, revision=int, free=int),
        ((8, 3, 4, 12, 10, 4, 4, 5, 2), (8, 3, 4, 10, 10, 4, 3, 1, 0)),
        tuple(_lease_vectors()), _lease),
    "transfer": Repair("reservations", """Fix a replay-safe atomic transfer between two inventory pools.
a and b are current nonnegative balances. Destination capacity is limit >= b.
units and prev are positive. last is the last successful monotonically increasing
request key and prev its transfer size. A replay key == last has priority over all
checks: respond 208 if units match, otherwise 409. A smaller key OR a stale
expected revision gives 412 for non-replays. Otherwise reject with 429 if either
balance would be invalid. A successful transfer gives 200, moves all units, advances
rev by one and stores key. Every other outcome preserves both balances and metadata.
Return status, new source and destination balances, revision and last successful key.""",
        "a b limit units rev expected last key prev",
        dict(status=int, source=int, destination=int, revision=int, saved=int),
        ((1, 5, 5, 4, 6, 5, 9, 9, 4), (7, 1, 5, 4, 6, 6, 9, 10, 3)),
        _sample(7905, ((0, 1, 3, 8), (0, 3, 5), (5, 8), (1, 2, 5), (6,), (5, 6),
                       (9,), (8, 9, 10), (1, 5)), 480), _move),
}


# Independent exhaustive oracles for the two optimization tasks. No candidate code
# influences the instances, search order, recursion depth or expected answers.
def _jobs_optimum(jobs, budget):
    scores = []
    for mask in range(1 << len(jobs)):
        selected = [j for i, j in enumerate(jobs) if mask & (1 << i)]
        pairs = list(zip(selected, selected[1:]))
        if any(a[1] + int(a[2] != b[2]) > b[0] for a, b in pairs):
            continue
        swaps = sum(a[2] != b[2] for a, b in pairs)
        if sum(j[3] for j in selected) + swaps <= budget:
            scores.append((sum(j[4] for j in selected) - 2*swaps, -len(selected)))
    best = max(scores)
    return best[0], -best[1], scores.count(best)


def _packs_optimum(weights, cap):
    scores = []
    for cuts in product((False, True), repeat=len(weights)-1):
        split = [0] + [i for i, cut in enumerate(cuts, 1) if cut] + [len(weights)]
        boxes = [weights[i:j] for i, j in zip(split, split[1:])]
        if any(sum(box) > cap or len(box) > 3 for box in boxes):
            continue
        for coupon in range(-1, len(boxes)):
            if coupon >= 0 and len(boxes[coupon]) < 2:
                continue
            cost = 0
            for i, box in enumerate(boxes):
                cost += (0 if i == coupon else 4) + max(box)
                if i < len(boxes)-1:
                    cost += (cap - sum(box)) ** 2
            scores.append((cost, len(boxes)))
    best = min(scores)
    return *best, scores.count(best)


def _merge(call, best, candidate):
    if best is None:
        return candidate
    x, n, k = candidate
    y, m, j = best
    take = call("take", x=x, n=n, y=y, m=m)
    ways = call("ways", x=x, n=n, k=k, y=y, m=m, j=j, take=take)
    return (x, n, ways) if take else (y, m, ways)


def _jobs_driver(call, jobs, budget):
    @lru_cache(None)
    def visit(i, last, left):
        if i == len(jobs):
            return 0, 0, 1
        best = visit(i+1, last, left)
        start, _, kind, units, reward = jobs[i]
        end, prev = jobs[last][1:3] if last >= 0 else (0, -1)
        change = call("change", prev=prev, kind=kind)
        spend = call("spend", units=units, change=change)
        if call("allow", start=start, end=end, spend=spend, left=left, change=change):
            tail, count, ways = visit(i+1, i, left-spend)
            value = call("value", tail=tail, reward=reward, change=change)
            best = _merge(call, best, (value, count+1, ways))
        return best
    return visit(0, -1, budget)


def _packs_driver(call, weights, cap):
    @lru_cache(None)
    def visit(i, unused):
        if i == len(weights):
            return 0, 0, 1
        best = None
        for end in range(i+1, min(i+3, len(weights))+1):
            box = weights[i:end]
            for use in (False, True):
                if not call("allow", total=sum(box), cap=cap, size=len(box), unused=unused, use=use):
                    continue
                remaining = call("remaining", unused=unused, use=use)
                tail = visit(end, remaining)
                if tail is None:
                    continue
                penalty = call("penalty", total=sum(box), cap=cap, final=end == len(weights))
                cost = call("value", peak=max(box), penalty=penalty, use=use, tail=tail[0])
                best = _merge(call, best, (cost, 1+tail[1], tail[2]))
        return best
    return visit(0, True)


def _jobs():
    rng = Random(7906)
    yield (((0, 1, 0, 1, 0),), 1)
    yield (((0, 1, 0, 1, 3), (0, 1, 1, 1, 3), (1, 2, 1, 1, 4)), 2)
    # One long job ties two short jobs. Fewer selected jobs must win.
    yield (((0, 2, 0, 1, 4), (0, 1, 0, 1, 2), (1, 2, 0, 1, 2)), 2)
    for i in range(80):
        jobs = []
        for start in sorted(rng.choices(range(9), k=4+i%3)):
            jobs.append((start, start+rng.randint(1, 3), rng.randrange(3), rng.randint(1, 3), rng.randrange(7)))
        yield tuple(jobs), rng.randint(1, 9)


MERGE = """The supplied solver merges candidate (x,n,k) into incumbent (y,m,j), where
each triple is (objective value, count of selected jobs or boxes, number of optimal
plans attaining BOTH criteria). The first candidate initializes the incumbent.
<take> is True only for a strictly better candidate under the two criteria.
Keep the incumbent's first two fields on ties. <ways> returns the exact resulting
number of optimal plans, accounting for both branches when tied. An empty suffix
returns (0,0,1). Both merge holes are also checked in isolation.
Predict the returned triple for each regression instance."""
MERGE_ARGS = dict(take="x n y m", ways="x n k y m j take")
REPAIRS.update({
    "itinerary": Repair("optimization", """Repair a memoized job planner. Jobs are listed in start order as
(start, finish, kind, units, reward). Each distinct subset is a different plan.
Select any subsequence, possibly empty. Finish is exclusive. Switching kinds
between consecutive SELECTED jobs requires one additional idle time unit, consumes
one additional budget unit and deducts two reward points. No switching charge on
the first job. Total spending cannot exceed budget. Maximize net reward, then
minimize jobs selected. Count optimal plans exactly.
visit(i, last selected job, left) compares skipping job i with taking it:
  end, prev = previous finish and kind, or 0 and -1 for no predecessor
  change = <change>   # bool indicating a switch, kinds are nonnegative
  spend = <spend>     # int charged to remaining budget
  if <allow>:         # bool for time AND remaining budget
      tail, count, k = visit(i+1, i, left-spend)
      merge((<value>, count+1, k))  # value is total net reward of this branch
The skip branch leaves the previous selected job unchanged.
""" + MERGE,
        dict(change="prev kind", spend="units change", allow="start end spend left change",
             value="tail reward change", **MERGE_ARGS),
        dict(change=bool, spend=int, allow=bool, value=int, take=bool, ways=int),
        ((((0, 2, 0, 1, 4), (2, 3, 1, 1, 6), (3, 5, 1, 1, 4), (3, 5, 0, 2, 6)), 3),
         (((0, 1, 1, 1, 3), (0, 1, 0, 1, 3), (2, 3, 2, 1, 5), (3, 4, 2, 2, 0)), 3)),
        tuple(_jobs()), _jobs_optimum, _jobs_driver),
    "packing": Repair("optimization", """Repair an order-preserving shipment planner. Inputs are
(weights, cap), positive weights <= cap. Partition the entire sequence into
contiguous boxes of 1..3 items, with total weight <= cap per box. Each costs
4 plus its maximum item weight plus squared unused capacity. The final box
alone is exempt from the unused capacity penalty. One optional coupon waives
the 4 fee on one box containing at least two items. Minimize total cost, then
minimize boxes used. Distinct cuts OR coupon locations are different plans.
visit(i, unused) starts with unused=True, tries all lengths 1..3 that fit the
remaining input and BOTH use=False and use=True for each:
  size, total, peak = item count, sum and maximum weight of this box
  final = whether this box reaches the end of input
  if <allow>:      # bool for capacity and coupon legality
      tail, count, k = visit(i+size, <remaining>)  # bool coupon still unused
      penalty = <penalty>  # integer unused capacity charge
      merge((<value>, count+1, k))  # value is full branch cost including tail
""" + MERGE,
        dict(allow="total cap size unused use", remaining="unused use", penalty="total cap final",
             value="peak penalty use tail", **MERGE_ARGS),
        dict(allow=bool, remaining=bool, penalty=int, value=int, take=bool, ways=int),
        (((2, 2, 2, 2), 4), ((3, 1, 2, 1, 2, 3), 5)),
        tuple((weights, 5) for weights in product((1, 2, 4), repeat=4)) +
        (((1, 1, 1, 1, 1, 1), 6), ((2, 3, 2, 1, 4), 4), ((1,), 1), ((6, 6, 6), 6)),
        _packs_optimum, _packs_driver),
})


def prompt(task):
    fixture = REPAIRS[task]
    if fixture.driver:
        instructions = "Available names per hole (no other variables):"
        inputs = fixture.inputs
    else:
        instructions = ("Inputs in order: " + fixture.inputs + ". Fill the holes in the order below. "
                        "Each may also use the values of preceding holes. Predict all holes in order.")
        inputs = {key: fixture.inputs + " " + " ".join(list(fixture.holes)[:i])
                  for i, key in enumerate(fixture.holes)}
    schema = "\n".join(f"<{key}> -> {kind.__name__} using {inputs[key].strip()}"
                       for key, kind in fixture.holes.items())
    return f"""{fixture.contract}
{instructions}
{schema}
Regression instances in order: {json.dumps(fixture.examples)}
Return just one JSON object. "edits" must map every hole name without brackets to a
Python 3 expression string. "regression" must be an array of two arrays, one output
array per regression instance. Use JSON booleans in predictions. No extra keys.
Expressions may use integer and boolean literals, parentheses, + - * // %, comparisons,
and/or/not, x if condition else y, min(a,b), max(a,b). No other calls, comments,
statements, indexing, powers or attributes. Limit each to 256 ASCII characters and
160 AST nodes, intermediates to signed 32-bit integers, entire JSON to 2048 characters.
No markdown. Hidden tests include edge cases."""


def _parse(fixture, edits):
    trees = {}
    for name in fixture.holes:
        names = fixture.inputs[name].split() if fixture.driver else fixture.inputs.split()+list(trees)
        trees[name] = programming._parse(edits[name], names)
    return trees


def _predict(fixture, trees, args):
    def call(name, **env):
        value = programming._value(trees[name], env)
        if type(value) is not fixture.holes[name]:
            raise ArithmeticError
        return value

    if fixture.driver:
        return fixture.driver(call, *args)
    env = dict(zip(fixture.inputs.split(), args))
    for name in fixture.holes:
        env[name] = call(name, **env)
    return tuple(env[key] for key in fixture.holes)


def _same(actual, expected):
    return actual is not None and len(actual) == len(expected) and all(
        type(a) is type(b) and a == b for a, b in zip(actual, expected))


def _merge_checks(task, trees):
    # Some tie-breaking errors cannot be observed in the final objective alone.
    for x, n, k, y, m, j in product((7, 8), (2, 3), (1, 4), (7, 8), (2, 3), (2, 5)):
        args = dict(x=x, n=n, y=y, m=m)
        better = n < m if x == y else (x > y if task == "itinerary" else x < y)
        ways = k + j if (x, n) == (y, m) else (k if better else j)
        try:
            take = programming._value(trees["take"], args)
            actual = take, programming._value(trees["ways"], dict(args, k=k, j=j, take=take))
        except ArithmeticError:
            actual = None
        yield dict(args, k=k, j=j), (better, ways), actual


def score(task, submission, tools, exhausted):
    if exhausted:
        return {"outcome": "length"}
    if tools:
        return {"outcome": "tool_call"}
    fixture = REPAIRS[task]
    try:
        if type(submission) is not str or len(submission) > 2048:
            raise ValueError
        result = json.loads(submission, object_pairs_hook=programming._unique)
        if (type(result) is not dict or set(result) != {"edits", "regression"}
                or type(result["edits"]) is not dict or result["edits"].keys() != fixture.holes.keys()
                or type(result["regression"]) is not list or len(result["regression"]) != 2):
            raise ValueError
        trees = _parse(fixture, result["edits"])
        examples = {}
        for index, args in enumerate(fixture.examples):
            actual = result["regression"][index]
            expected = fixture.oracle(*args)
            if (type(actual) is not list or len(actual) != len(expected)
                    or any(type(v) not in (int, bool) for v in actual)):
                raise ValueError
            if not _same(actual, expected):
                examples["regression"] = dict(index=index, expected=list(expected), actual=actual)
        passed = 0
        vectors = fixture.examples + fixture.vectors
        for args in vectors:
            expected = fixture.oracle(*args)
            try:
                actual = _predict(fixture, trees, args)
            except ArithmeticError:
                actual = None
            if _same(actual, expected):
                passed += 1
            elif "edit" not in examples:
                examples["edit"] = dict(inputs=json.loads(json.dumps(args)), expected=list(expected),
                                        actual=list(actual) if actual is not None else "invalid_transition")
        total = len(vectors)
        if fixture.driver:
            for inputs, expected, actual in _merge_checks(task, trees):
                total += 1
                if _same(actual, expected):
                    passed += 1
                elif "edit" not in examples:
                    examples["edit"] = dict(transition="merge", inputs=inputs, expected=list(expected),
                                            actual=list(actual) if actual is not None else "invalid_transition")
    except (ValueError, KeyError, TypeError, RecursionError, SyntaxError):
        return {"outcome": "invalid_format"}
    outcome = "wrong_edit" if "edit" in examples else ("wrong_regression" if examples else "pass")
    return dict(outcome=outcome, checks=[passed, total], counterexamples=examples)
