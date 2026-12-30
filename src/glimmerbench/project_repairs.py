"""Six development projects. Only trusted, bounded scalar operations can be scored."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain, product
import json
from random import Random

from . import programming


@dataclass(frozen=True)
class Project:
    inputs: str
    holes: dict
    contract: str
    policy: str
    examples: tuple
    domains: tuple
    oracle: object


def cancel(now, due, running, cancelled, attempt, limit, retry):
    # Cancellation wins. A running job must acknowledge before removal.
    if cancelled:
        return (3, -1, attempt, False) if running else (4, -1, attempt, True)
    if running or now < due:
        return 0, due, attempt, False
    if attempt >= limit:
        return 5, -1, attempt, True
    if retry:
        return 2, now + min(30, 3 * (attempt+1)), attempt+1, False
    return 1, -1, attempt+1, False


def rollback(balance, delta, revision, expected, reserved, orphan, written, failed):
    free = balance - reserved + orphan
    if revision != expected:
        code = 412
    elif free + delta < 0:
        code = 409
    elif failed:
        code = 503
    else:
        code = 201
    committed = code == 201
    return code, balance + (delta if committed else 0), revision + int(committed), (
        reserved - orphan), bool(not committed and written)


def resolve(floor, ceiling, block, pinned, installed, candidate, stable):
    allowed = [v for v in (installed, candidate)
               if floor <= v < ceiling and v != block and pinned in (-1, v)
               and (not stable or v % 2 == 0)]
    version = max(allowed, default=-1)
    if version < 0:
        return -1, False, 9
    return version, version != installed, 3 if installed > version else int(version > installed)


def refresh(now, stamp, ttl, generation, required, busy, offline):
    age = max(0, now - stamp)
    valid = generation == required
    fresh = valid and age < ttl
    stale = valid and age < ttl+7
    if fresh:
        return 200, False, stamp+ttl
    if stale:
        return 206, not (offline or busy), stamp+ttl+7
    if offline:
        return 503, False, -1
    return (202, False, -1) if busy else (102, True, -1)


def events(last, seq, clock, previous, epoch, incoming, snapshot):
    if incoming < epoch:
        return 4, last, previous, 0
    if incoming > epoch and not snapshot:
        return 3, last, previous, -1
    if incoming == epoch:
        if seq == last or (seq-last) % 32 >= 16:
            return 0, last, previous, 0
        if not snapshot and (seq-last) % 32 > 1:
            return 2, last, previous, (seq-last) % 32 - 1
    return 1, seq, max(clock, previous) if incoming == epoch else clock, 0


def capacity(pool, used, own, demand, copies, priority, partial):
    room = max(0, pool - used + own - (0 if priority else 3))
    count = min(demand, room // copies)
    if count < demand and (not partial or not count):
        return 429, own, used, 0
    new = copies * count
    return (206 if count < demand else 200), new, used - own + new, max(0, own - new)


PROJECTS = {
    "cancel": Project("now due running cancelled attempt limit retry",
        dict(action=int, wake=int, attempts=int, remove=bool),
        """Process one scheduler tick. Cancellation overrides every other rule. For a running job
signal cancellation, otherwise discard it. Absent cancellation, leave running or not yet
due jobs untouched. For due idle jobs, discard as exhausted if attempt >= limit, else
consume one attempt and either schedule a retry (retry true) or launch. Return action,
next wake, new attempt count, and whether to remove the job. Times are integer ticks.""",
        """ACTION = dict(idle=0, launch=1, retry=2, signal=3, discard=4, exhausted=5)
# Only discard and exhausted remove the row. Idle preserves due. All other wakes
# are -1 except retry, whose wake is now plus 3 times the NEW count capped at 30 ticks delay.""",
        ((12,12,False,False,9,10,True), (4,8,True,True,2,2,False)),
        ((1,6,12),(1,6,15),(False,True),(False,True),(0,1,3,9,12),(1,3,10,15),(False,True)), cancel),
    "rollback": Project("balance delta revision expected reserved orphan written failed",
        dict(code=int, stored=int, version=int, held=int, undo=bool),
        """Apply one signed balance delta. Release orphan units from reservations even on
failure. Validate the expected revision first, then ensure the resulting balance covers
the remaining reservations, then check failed (storage failure). Commit on success only.
Return status, new balance, revision, remaining reserved units, and whether to issue undo.
Inputs satisfy 0 <= orphan <= reserved <= balance. written indicates a provisional write.""",
        """STATUS = dict(conflict=409, stale=412, storage=503, committed=201)
# stale = version mismatch. conflict = insufficient funds. Even a zero delta commits
# a revision increment of one. Undo every provisional write on ANY rejected request.""",
        ((10,-6,3,3,6,2,True,False), (9,-8,2,3,5,0,True,True)),
        ((8,12),(-10,-6,-2,0,4),(2,3),(2,3),(3,6),(0,1,3),(False,True),(False,True)), rollback),
    "resolve": Project("floor ceiling block pinned old new stable",
        dict(version=int, change=bool, action=int),
        """Resolve the highest compatible package version from old (installed) and new (candidate) only.
Both are nonnegative versions. Apply all constraints to BOTH choices. A pin cannot override
a block. Stable-only mode requires an even version. Return selected version, whether to
replace the installed package, and the action. Never remove the installed version on failure.""",
        """ACTION = dict(keep=0, upgrade=1, downgrade=3, impossible=9)
# Compatibility interval is [floor, ceiling). block excludes one exact version.
# pinned=-1 permits any version, otherwise require an exact match. Return -1 on failure.""",
        ((2,9,6,-1,8,6,True),(2,8,5,4,7,4,False)),
        ((0,3),(6,9),(2,5,8),(-1,2,5,7),(1,2,5,7,8),(2,4,5,6,7,8),(True,False)), resolve),
    "refresh": Project("now stamp ttl generation required busy offline",
        dict(status=int, start=bool, until=int),
        """Choose the cache response and whether to start a refresh. A generation mismatch is
always a miss. Age is now minus stamp clamped to zero. A matching entry is fresh for age
strictly below ttl and then stale within the grace window. Serve fresh without refresh.
Serve stale even offline. On a miss prefer offline failure to waiting on a busy worker,
otherwise fetch. Return status, start flag and the absolute expiration of the served phase.""",
        """STATUS = dict(fresh=200, stale=206, offline=503, waiting=202, fetch=102)
GRACE = 7  # stale expires at stamp + ttl + GRACE, exclusive
# Fresh expires at stamp + ttl. Misses have expiration -1. Start work for stale or
# missing data only when online and no worker is busy.""",
        ((10,7,3,2,2,False,False),(19,7,5,1,1,True,True)),
        ((1,5,10,15,20),(0,3,5,8),(0,2,5,10),(1,2),(1,2),(True,False),(True,False)), refresh),
    "events": Project("last seq clock previous epoch incoming snapshot",
        dict(action=int, saved=int, watermark=int, missing=int),
        """Receive a stream event. Reject older epochs. A newer epoch requires a snapshot to
accept, otherwise request resync. For the same epoch ignore duplicates and old sequence
numbers even on snapshots. Accept forward snapshots and contiguous deltas. A forward gap
on a delta requests replay. Return action, stored sequence, watermark and missing count.
Only acceptance stores seq and updates time, otherwise keep last and previous.""",
        """ACTION = dict(ignore=0, accept=1, replay=2, resync=3, reject=4)
# Sequence numbers wrap modulo 32. Forward distances 1..15 are new. Replay reports
# skipped entries, resync reports -1, other actions report 0. On accept take the larger
# of clock and previous within an epoch, but reset to clock on a new epoch.""",
        ((30,1,2,8,5,5,False),(9,2,1,10,5,6,True)),
        ((0,1,15,30,31),(0,1,2,14,15,16,17,30,31),(1,6),(2,5),(5,),(4,5,6),(False,True)), events),
    "capacity": Project("pool used own demand copies priority partial",
        dict(code=int, granted=int, total=int, returned=int),
        """Replace an existing allocation atomically. used includes own. demand is the desired
number of bundles, each costs copies units. Reclaim own for the capacity calculation.
Priority can consume the protected reserve. Otherwise leave reserve unused. Allocate as
many complete bundles as allowed by policy, never more than demand. Return status, new
owned units, total used units, and how many previously owned units were relinquished.""",
        """RESERVE = 3
STATUS = dict(full=200, reduced=206, rejected=429)
# Zero demand always releases everything. For positive demand, partial allows a smaller
# allocation only if at least one bundle fits. Rejection preserves all allocations.
# Inputs satisfy 0 <= own <= used <= pool, copies >= 1. Returned units cannot be negative.""",
        ((12,9,3,4,2,False,True),(8,8,2,1,3,True,False)),
        ((8,12,16),(4,7,8),(0,2,4),(0,1,2,4,8),(1,2,3),(True,False),(True,False)), capacity),
}


def score(task, submission, tools, exhausted):
    if exhausted or tools:
        return dict(outcome="length" if exhausted else "tool_call")
    project = PROJECTS[task]
    try:
        if type(submission) is not str or len(submission) > 2048:
            raise ValueError
        data = json.loads(submission, object_pairs_hook=programming._unique)
        if (type(data) is not dict or set(data) != {"edits", "regression"}
                or type(data["edits"]) is not dict or data["edits"].keys() != project.holes.keys()
                or type(data["regression"]) is not list or len(data["regression"]) != 2):
            raise ValueError
        trees = {}
        for name in project.holes:
            trees[name] = programming._parse(data["edits"][name], project.inputs.split()+list(trees))
        misses = {}
        for i, args in enumerate(project.examples):
            actual = data["regression"][i]
            if type(actual) is not list or len(actual) != len(trees) or any(type(v) not in (int,bool) for v in actual):
                raise ValueError
            expected = project.oracle(*args)
            if any(type(x) != type(y) or x != y for x,y in zip(actual,expected)):
                misses["regression"] = dict(index=i, expected=list(expected), actual=actual)
        passed = total = 0
        for args in chain(project.examples, product(*project.domains)):
            total += 1
            env = dict(zip(project.inputs.split(),args))
            try:
                for name, tree in trees.items():
                    env[name] = programming._value(tree, env)
                values = [env[key] for key in trees]
            except ArithmeticError:
                values = []
            expected = project.oracle(*args)
            if len(values) == len(expected) and all(type(x)==type(y) and x==y for x,y in zip(values,expected)):
                passed += 1
            elif "edit" not in misses:
                misses["edit"] = dict(inputs=list(args), expected=list(expected), actual=values)
    except (ValueError, KeyError, TypeError, RecursionError, SyntaxError):
        return dict(outcome="invalid_format")
    outcome = "wrong_edit" if "edit" in misses else ("wrong_regression" if misses else "pass")
    return dict(outcome=outcome, checks=[passed,total], counterexamples=misses)


def _support(index, rng):
    """Deterministic, unrelated package modules with their own configuration and tests."""
    name = ("worker", "ledger", "registry", "cache", "stream", "quota")[index % 6]
    module = f"{name}_{index:03d}"
    limit = rng.randint(8, 96)
    offset = rng.randint(2, 7)
    body = (
        """def schedule(rows, now):
    ready = sorted((due, key) for key, due in rows if due <= now)
    return [key for _, key in ready[:LIMIT]]

def retry(now, attempts):
    return now + min(LIMIT, STEP * (2 ** min(8, attempts)))

def test_schedule():
    assert schedule([('a', 9), ('b', 6)], 8) == ['b']
    assert retry(10, 0) == 10 + STEP""",
        """def apply(accounts, entries):
    pending = dict(accounts)
    for key, amount in entries:
        updated = pending.get(key, 0) + amount
        if not 0 <= updated <= LIMIT:
            return False
        pending[key] = updated
    accounts.update(pending)
    return True

def test_apply():
    data = {'a': STEP}
    assert not apply(data, [('a', -STEP), ('b', -1)])
    assert data == {'a': STEP}""",
        """def compatible(versions, blocked):
    choices = set(versions).difference(blocked)
    return sorted(v for v in choices if STEP <= v <= LIMIT)

def select(versions, blocked):
    return max(compatible(versions, blocked), default=None)

def test_select():
    assert select([STEP, LIMIT], {LIMIT}) == STEP
    assert select([], set()) is None""",
        """def lookup(cache, key, now):
    if key not in cache:
        return None
    expires, value = cache[key]
    if expires <= now:
        del cache[key]
        return None
    return value

def test_lookup():
    data = {'id': (LIMIT, STEP)}
    assert lookup(data, 'id', 0) == STEP
    assert lookup(data, 'id', LIMIT) is None
    assert not data""",
        """def replay(cursor, events):
    window = {n: value for n, value in events if n > cursor}
    applied = []
    while cursor+1 in window and len(applied) < LIMIT:
        cursor += 1
        applied.append(window.pop(cursor))
    return cursor, applied

def test_replay():
    assert replay(1, [(3, STEP), (2, LIMIT)]) == (3, [LIMIT, STEP])
    assert replay(1, [(3, STEP)]) == (1, [])""",
        """def distribute(requests, available):
    result = {}
    for key, amount in sorted(requests.items()):
        count = min(LIMIT, amount, available // STEP)
        result[key] = count
        available -= count * STEP
    return result, available

def test_distribute():
    result, free = distribute({'a': 2, 'b': 1}, STEP)
    assert result == {'a': 1, 'b': 0}
    assert free == 0""",
    )[index % 6]
    # Deployment-specific replay data keeps repeated modules byte-distinct.
    samples = "".join(f"    ({rng.randrange(100,999)}, {rng.randrange(100,999)}, {rng.randrange(100,999)}),\n"
                      for _ in range(12))
    return (f"\n# file: plugins/{module}.py\nLIMIT = {limit}\nSTEP = {offset}\n\n{body}\n\n"
            f"# Recorded input triples for the {module} deployment\nREPLAY = [\n{samples}]\n")


def _files(task):
    p = PROJECTS[task]
    names = list(p.holes)
    args = p.inputs.split()
    split = len(names)//2
    inputs = ", ".join(args)
    def block(keys):
        return "".join(f"    {key} = <{key}>  # {p.holes[key].__name__}\n" for key in keys)
    return [
        f'\n# file: {task}/contract.md\n{p.contract}\n',
        f'\n# file: {task}/decide.py\ndef decide({inputs}):\n' + block(names[:split])
        + '    return (' + ', '.join(names[:split]) + ',)\n',
        f'\n# file: {task}/policy.py\n{p.policy}\n',
        f'\n# file: {task}/apply.py\nfrom .decide import decide\n\ndef apply({inputs}):\n'
        + '    (' + ', '.join(names[:split]) + f',) = decide({inputs})\n'
        + block(names[split:]) + '    return (' + ', '.join(names) + ')\n',
    ]


# Module counts calibrated offline using the installed vocabulary and earlier rendered counts.
COUNTS = {12: 45, 40: 157, 88: 350}


@lru_cache(maxsize=18)
def prompt(task, target):
    p = PROJECTS[task]
    count = COUNTS[target//1024]
    rng = Random("project-v1:7900:" + task)
    parts = [f"""Repair the two incomplete Python modules in the {task}/ package.
Read its contract.md and policy.py. Only that package governs the result. Other plugins
are independent. Fill every <hole> with one expression. Return the patch and predict
the two apply() results specified after this repository snapshot.
"""]
    files = _files(task)
    positions = dict(zip((count//10, count//3, 2*count//3, 9*count//10),files))
    for i in range(count):
        if i in positions:
            parts.append(positions[i])
        parts.append(_support(i, rng))
    parts.append(f"""
End of snapshot. For {task}/apply.py predict apply(*args) for these arguments in order:
{json.dumps(p.examples)}
Return just one JSON object. "edits" maps each hole name without brackets to a Python
expression string. "regression" is an array of two arrays in apply() return order.
Use JSON booleans in predictions. No markdown or extra keys. Each expression may use
the function arguments and earlier computed holes only. Inline policy constants as
literals. Use Python integers, booleans, parentheses, + - * // %, comparisons,
and/or/not, x if condition else y, min(a,b), max(a,b). No other calls, comments,
statements, indexing, powers or attributes. Limit each to 256 ASCII characters and
160 AST nodes, intermediates to signed 32-bit integers, entire JSON to 2048 characters.
""")
    return "".join(parts)
