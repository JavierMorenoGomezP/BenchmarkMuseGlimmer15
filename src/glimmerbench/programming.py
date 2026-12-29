"""Small Python repairs. Check typed behavior on fixed inputs without running generated code."""
import ast
from dataclasses import dataclass
from itertools import product
import json
import operator


@dataclass(frozen=True)
class Task:
    family: str
    contract: str
    # Each hole maps to a trusted, single-expression function and its hidden input vectors.
    holes: dict
    regression: tuple


def _tiles(start, end, size):
    return len({x // size for x in range(start, end)})


def _stripe(i, n):
    row, offset = divmod(i, n - 1)
    lanes = [x for x in range(n) if x != row % n]
    return (lanes[::-1] if row % 2 else lanes)[offset]


def _index(row, lane_id, n):
    return next(i for i in range(row * (n - 1), (row + 1) * (n - 1)) if _stripe(i, n) == lane_id)


def _balance(tokens, cap, elapsed, period, cost):
    available = min(cap, tokens + elapsed // period)
    return available - cost if available >= cost else available


def _wait(tokens, cap, elapsed, period, cost):
    if cost > cap:
        return -1
    return max(0, (cost - tokens) * period - elapsed)


TASKS = {
    "cursor": Task("cross_file", """Fix a paginated feed ordered by score descending, id ascending.
storage.py: def after(score, uid, last_score, last_uid): return <after>
api.py: def more(fetched, limit): return <more>
after is True exactly for rows strictly after the cursor, including ties on score.
Fetched rows are already filtered and include at most one lookahead row beyond the
positive page limit. more must say whether another page exists. Both return bool.
Regression: [after(9,8,9,7), after(8,1,9,7), after(9,7,9,7), more(4,4)].""",
        {"after": (lambda score, uid, last_score, last_uid: (-score, uid) > (-last_score, last_uid),
                   tuple(product((-2, 0, 9), (1, 7, 8), (-2, 0, 9), (1, 7, 8)))),
         "more": (lambda fetched, limit: fetched > limit,
                  tuple((f, n) for n in (1, 4, 17) for f in range(n + 2)))},
        (True, True, False, False)),
    "tiles": Task("boundary", """Repair partitioning of signed integer coordinates.
def first(start, size): return <first>
def count(start, end, size): return <count>
Tile k contains integer coordinates k*size through (k+1)*size-1, size positive.
first returns the integer tile containing start. count returns the number of distinct
tiles touched by the half-open interval [start,end), zero if empty or reversed.
Regression: [first(-1,4), count(-5,0,4), count(3,3,4), count(-1,5,4)].""",
        {"first": (lambda start, size: start // size, tuple(product(range(-10, 11), (1, 3, 4, 7)))),
         "count": (_tiles, tuple(product((-9, -4, -1, 0, 2, 3, 8), (-8, -1, 0, 3, 4, 8, 15), (1, 3, 4, 7))))},
        (-1, 2, 0, 3)),
    "patch": Task("api_contract", """Fix a versioned settings PATCH returning two integers.
def value(old, present, new, current, expected): return <value>
def version(old, present, new, current, expected): return <version>
A stale expected version leaves both fields untouched. An absent key (present=False)
does nothing. Otherwise new=-1 resets the value to 10, and any nonnegative new
including zero is a literal replacement. Increment current by one only for an effective
value change. Inputs are ints except the boolean present.
Regression: [value(4,True,0,7,7), version(10,True,-1,7,7),
value(4,True,-1,7,6), version(4,True,-1,7,7)].""",
        {"value": (lambda old, present, new, current, expected:
                   (10 if new == -1 else new) if present and current == expected else old,
                   tuple(product((0, 4, 10), (False, True), (-1, 0, 4, 10, 20), (0, 7), (0, 6, 7)))),
         "version": (lambda old, present, new, current, expected:
                     current + int(present and current == expected and old != (10 if new == -1 else new)),
                     tuple(product((0, 4, 10), (False, True), (-1, 0, 4, 10, 20), (0, 7), (0, 6, 7))))},
        (0, 7, 4, 8)),
    "stripe": Task("cross_file", """Implement matching integer expressions in the writer and reader.
writer.py: def lane(i, n): return <lane>
reader.py: def index(row, lane_id, n): return <index>
Write items i=0,1,... across n lanes numbered 0..n-1, n >= 2. In each row r
reserve lane r % n for parity. This lane consumes no item. Fill the other n-1
lanes in ascending lane order on even rows, descending on odd rows. Start at row 0.
Return the lane for i, and invert the layout for a valid row and non-parity lane_id.
Regression: [lane(4,4), lane(7,4), index(3,1,4), index(8,1,2)].""",
        {"lane": (_stripe, tuple(product(range(64), (2, 3, 4, 5, 8)))),
         "index": (_index, tuple((r, l, n) for r in range(12) for n in (2, 3, 4, 5, 8)
                                 for l in range(n) if l != r % n))},
        (2, 1, 10, 8)),
    "sequence": Task("boundary", """Repair replay handling for a wrapping sequence counter.
def advance(old, new, mod): return <advance>
def missing(old, new, mod): return <missing>
Counters are integers in [0,mod), mod is even and at least 4. Accept only strictly
forward movement of LESS than half the ring, even across wrap. Exactly halfway is
ambiguous and must be rejected. advance returns a bool. missing returns the number
of skipped counters if accepted, 0 for a duplicate and -1 for any other rejection.
Regression: [advance(15,1,16), missing(15,1,16), missing(1,9,16), missing(3,3,16)].""",
        {"advance": (lambda old, new, mod: 0 < (new - old) % mod < mod // 2,
                     tuple((a, b, m) for m in (4, 6, 10, 16) for a in range(m) for b in range(m))),
         "missing": (lambda old, new, mod: max(0, (new - old) % mod - 1) if (new - old) % mod < mod // 2 else -1,
                     tuple((a, b, m) for m in (4, 6, 10, 16) for a in range(m) for b in range(m)))},
        (True, 1, -1, 0)),
    "bucket": Task("api_contract", """Fix a rate limiter. Both functions use the SAME pre-request snapshot.
def balance(tokens, cap, elapsed, period, cost): return <balance>
def wait(tokens, cap, elapsed, period, cost): return <wait>
At time 0 the bucket holds tokens (0..cap). Add one token every period seconds,
saturating at cap. At elapsed seconds inclusive, charge cost only if fully affordable.
balance returns the integer tokens left after this attempt. wait returns 0 if accepted,
-1 if cost can never fit, otherwise the smallest additional whole seconds until this
same request could succeed, preserving fractional progress to the next tick.
All inputs are integers, elapsed >= 0 and cap, period, cost positive.
Regression: [balance(1,4,8,3,4), wait(1,4,8,3,4), balance(3,4,15,3,2), wait(4,4,2,3,5)].""",
        {k: (fn, tuple((t, c, e, p, w) for c in (1, 4, 7) for t in (0, c - 1, c)
                       for e, p, w in product((0, 1, 2, 3, 5, 8, 21), (1, 3, 5), (1, 2, 4, 8))))
         for k, fn in (("balance", _balance), ("wait", _wait))},
        (3, 1, 2, -1)),
}


def prompt(task):
    return TASKS[task].contract + """
Return one JSON object with exactly two fields. "edits" maps each of the two hole
names (without angle brackets) to a Python 3 expression string replacing that hole.
"regression" is the JSON array of the four expected results in the stated order.
Use each function's own arguments only. Allowed: integer and boolean literals, (),
+ - * // %, comparisons == != < <= > >=, and/or/not, conditional expressions
(x if condition else y), min(a,b), max(a,b). No other calls, comments or statements.
Use at most 256 ASCII characters and 160 AST nodes per expression, 2048 characters
for the entire JSON response. Keep intermediate
integers within signed 32-bit range on small test inputs. No markdown or explanation."""


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge}
UNARY = {ast.Not: operator.not_, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _parse(source, names):
    if (type(source) is not str or len(source) > 256 or not source.isascii() or "#" in source):
        raise ValueError
    tree = ast.parse(source.strip(), mode="eval").body
    nodes = list(ast.walk(tree))
    if len(nodes) > 160:
        raise ValueError
    # Validate even unreachable branches. Only fixed operators on scalar data are modeled.
    functions = {n.func for n in nodes if isinstance(n, ast.Call)}
    for node in nodes:
        if isinstance(node, ast.Name):
            if node.id not in names and node not in functions:
                raise ValueError
        elif isinstance(node, ast.Constant):
            if type(node.value) not in (int, bool):
                raise ValueError
        elif isinstance(node, ast.Call):
            if (not isinstance(node.func, ast.Name) or node.func.id not in ("min", "max")
                    or len(node.args) != 2 or node.keywords):
                raise ValueError
        elif type(node) not in (ast.Load, ast.Compare, ast.BinOp, ast.UnaryOp, ast.IfExp,
                                ast.BoolOp, ast.And, ast.Or, *BINARY, *COMPARE, *UNARY):
            raise ValueError
    return tree


def _value(node, env):
    def val(child):
        return _value(child, env)
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant):
        result = node.value
    elif isinstance(node, ast.IfExp):
        return val(node.body if val(node.test) else node.orelse)
    elif isinstance(node, ast.Compare):
        left = val(node.left)
        for op, child in zip(node.ops, node.comparators):
            right = val(child)
            if not COMPARE[type(op)](left, right):
                return False
            left = right
        return True
    elif isinstance(node, ast.BoolOp):
        for child in node.values:
            result = val(child)
            if bool(result) == isinstance(node.op, ast.Or):
                break
        return result
    elif isinstance(node, ast.UnaryOp):
        result = UNARY[type(node.op)](val(node.operand))
    elif isinstance(node, ast.BinOp):
        result = BINARY[type(node.op)](val(node.left), val(node.right))
    else:
        result = (min if node.func.id == "min" else max)(val(node.args[0]), val(node.args[1]))
    if not -(2**31) <= result < 2**31:
        raise ArithmeticError
    return result


def _unique(items):
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


def score(task, submission, tools, exhausted):
    """Return typed test outcomes. Never import, compile to bytecode or run a model answer."""
    if exhausted:
        return {"outcome": "length"}
    if tools:
        return {"outcome": "tool_call"}
    fixture = TASKS[task]
    try:
        if type(submission) is not str or len(submission) > 2048:
            raise ValueError
        obj = json.loads(submission, object_pairs_hook=_unique)
        if (type(obj) is not dict or set(obj) != {"edits", "regression"}
                or type(obj["edits"]) is not dict or obj["edits"].keys() != fixture.holes.keys()
                or type(obj["regression"]) is not list or len(obj["regression"]) != len(fixture.regression)
                or any(type(x) not in (int, bool) for x in obj["regression"])):
            raise ValueError
        examples = {}
        for i, (x, y) in enumerate(zip(obj["regression"], fixture.regression)):
            if type(x) is not type(y) or x != y:
                examples["regression"] = dict(index=i, expected=y, actual=x)
                break
        regression = not examples
        checks = {}
        for hole, (oracle, vectors) in fixture.holes.items():
            names = oracle.__code__.co_varnames[:oracle.__code__.co_argcount]
            tree = _parse(obj["edits"][hole], names)
            passed = 0
            for args in vectors:
                expected = oracle(*args)
                env = dict(zip(names, args))
                try:
                    actual = _value(tree, env)
                except ArithmeticError:
                    actual = "arithmetic_error"
                if type(actual) is type(expected) and actual == expected:
                    passed += 1
                elif hole not in examples:
                    examples[hole] = dict(inputs=env, expected=expected, actual=actual)
            checks[hole] = [passed, len(vectors)]
    except (ValueError, KeyError, TypeError, RecursionError, SyntaxError):
        return {"outcome": "invalid_format"}
    outcome = "wrong_edit" if any(n != total for n, total in checks.values()) else (
        "pass" if regression else "wrong_regression")
    return dict(outcome=outcome, checks=checks, regression=regression, counterexamples=examples)
