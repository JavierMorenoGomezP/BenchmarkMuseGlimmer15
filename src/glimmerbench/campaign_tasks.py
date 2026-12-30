"""Deterministic campaign fixtures and a small scalar interpreter. No generated code runs."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product, permutations
import json
from random import Random
import re

from .programming import _unique

FAMILIES = ("python", "java", "sql", "typescript", "logic", "documents")
LEVELS = ("simple", "complex", "demanding")
# Separate contracts for each language. (inputs, domain rule, reference function)
RULES = {
    "python": (
        ("due now", "Delay until the due tick, floored at zero.", lambda a,b: max(0,a-b)),
        ("balance debit", "Subtract debit. Return -1 on overdraft.", lambda a,b: a-b if a>=b else -1),
        ("age ttl", "Age strictly less than ttl returns 200, otherwise 410.", lambda a,b: 200 if a<b else 410),
        ("start end", "Number of ticks in the inclusive interval, zero for reversed endpoints.", lambda a,b:max(0,b-a+1))),
    "java": (
        ("held requested", "Lock order violation returns -1 when requested < held, otherwise requested.", lambda a,b:-1 if b<a else b),
        ("epoch received", "Return the newer epoch. Equal epochs signal duplicate with -2.", lambda a,b:max(a,b) if a!=b else -2),
        ("permits cost", "Consume cost in permits if affordable. On rejection preserve permits.",lambda a,b:a-b if a>=b else a),
        ("refs drops", "Decrease refs by drops, saturating at zero. Zero refs before the operation returns -3.", lambda a,b:max(0,a-b) if a else -3)),
    "sql": (
        ("sold refunded", "Net units after refunds. Negative totals are valid.", lambda a,b:a-b),
        ("latest prior", "Percentage-free change score: 0 if unchanged, 1 if latest rose, -1 if it fell.", lambda a,b:(a>b)-(a<b)),
        ("opened closed", "Count nights [opened,closed). Return -1 for reversed dates.", lambda a,b:b-a if a<=b else -1),
        ("paid matched", "Unmatched units on either side of a reconciliation (absolute difference).", lambda a,b:abs(a-b))),
    "typescript": (
        ("sent ack", "Pending requests, zero if ack overtook sent.",lambda a,b:max(0,a-b)),
        ("rev pending", "Apply pending only if exactly one ahead of rev. Otherwise retain rev.", lambda a,b:b if b==a+1 else a),
        ("width gutter", "Content width after a gutter on each side, minimum one.", lambda a,b:max(1,a-2*b)),
        ("page pages", "Clamp zero-based page to last available page. No pages returns -1.", lambda a,b:min(a,b-1))),
}
# Extra files for the two harder levels. The outer rule takes precedence.
GUARDS = (
    ("token", "owner", "Token mismatch returns -7 before normal processing.", lambda x,y:x!=y),
    ("used", "quota", "Reject with -7 only when used exceeds quota.", lambda x,y:x>y),
    ("tick", "expiry", "At or after expiry return -7.", lambda x,y:x>=y),
    ("votes", "needed", "If votes fall short of needed return -7.", lambda x,y:x<y),
)
OUTER = (
    ("Abort on odd sequence (1, 3 or 5) unless forced. Abort preserves saved.",lambda seq,force:seq%2 and not force),
    ("Preserve saved for sequence 0 or a forced call with sequence below 3.",lambda seq,force:seq==0 or (force and seq<3)),
    ("Preserve saved when sequence is outside [2,4] and force is zero.",lambda seq,force:not 2<=seq<=4 and not force),
    ("Preserve saved on sequence 2 when forced, or on sequence 5 unconditionally.",lambda seq,force:(seq==2 and force) or seq==5),
)


def expression(text, lang, names):
    """Parse only the documented common, typed integer/boolean expression subset."""
    if type(text) is not str or len(text)>640 or not text.isascii():
        raise ValueError
    tokens = re.findall(r"\d+|[A-Za-z_]+|===|!==|==|!=|<>|<=|>=|&&|\|\||\S", text)
    if not 0 < len(tokens) <= 200 or any(t in text for t in ("++","--","/*","//")):
        raise ValueError
    if lang == "sql":
        tokens = [t.lower() for t in tokens]
    equality = {"python":("==","!="), "typescript":("===","!=="), "java":("==","!="), "sql":("=","<>")}[lang]
    logic = ("and","or") if lang in ("sql","python") else ("&&","||")
    levels = [(logic[1],),(logic[0],),(*equality,"<","<=",">",">="),("+","-"),("*",)]
    index = 0

    def take(*choices):
        nonlocal index
        if index < len(tokens) and tokens[index] in choices:
            index += 1
            return tokens[index-1]

    def require(token):
        if not take(token):
            raise ValueError

    def conditional():
        if lang == "sql" and take("case"):
            branches = []
            while take("when"):
                cond = binary(0)
                require("then")
                branches.append((cond,conditional()))
            if not branches:
                raise ValueError
            require("else")
            node = conditional()
            require("end")
            for cond, yes in reversed(branches):
                node = ("?",cond,yes,node)
            return node
        node = binary(0)
        if lang == "python" and take("if"):
            cond = binary(0)
            require("else")
            return ("?",cond,node,conditional())
        if lang in ("java","typescript") and take("?"):
            yes = conditional()
            require(":")
            return ("?",node,yes,conditional())
        return node

    def binary(level):
        nonlocal index
        if level == len(levels):
            if take("("):
                node = conditional()
                require(")")
                return node
            if lang=="sql" and index<len(tokens) and tokens[index]=="case":
                return conditional()
            if take("-"):
                return ("-",0,binary(level))
            if index >= len(tokens):
                raise ValueError
            t = tokens[index]
            index += 1
            if t in names:
                return t
            if not re.fullmatch("0|[1-9][0-9]{0,5}",t):
                raise ValueError
            return int(t)
        left = binary(level+1)
        while op := take(*levels[level]):
            left = (op,left,binary(level+1))
            if level==2:
                break
        return left

    tree = conditional()
    if index != len(tokens):
        raise ValueError

    def evaluate(node, env):
        if type(node) is int:
            return node
        if type(node) is str:
            return env[node]
        op = node[0]
        a = evaluate(node[1],env)
        b = evaluate(node[2],env)
        if op == "?":
            c = evaluate(node[3],env)
            if type(a) is not bool or type(b)!=type(c):
                raise ValueError
            return b if a else c
        if op in logic:
            if type(a) is not bool or type(b) is not bool:
                raise ValueError
            return a and b if op==logic[0] else a or b
        if type(a) is not int or type(b) is not int:
            raise ValueError
        if op in levels[2]:
            return {equality[0]:a==b,equality[1]:a!=b,"<":a<b,"<=":a<=b,">":a>b,">=":a>=b}[op]
        value = {"+":a+b,"-":a-b,"*":a*b}[op]
        if not -(2**31)<=value<2**31:
            raise ValueError
        return value

    return lambda env: evaluate(tree,env)


@dataclass(frozen=True)
class Task:
    files: tuple
    instruction: str
    expected: tuple
    checks: tuple = ()
    names: tuple = ()


def trace(lang,variant,holdout):
    """A second file with a language-specific trace, interpreted by trusted oracles."""
    rng = Random(f"trace:7900:{lang}:{variant}:{holdout}")
    x = rng.randint(2,7)
    if lang=="python":
        return f"""# src/scheduler.py
events = []
async def worker(i):
    events.append(i)
    await asyncio.sleep(0)
    events.append(i+10)
async def run():
    pending = [asyncio.create_task(worker(i)) for i in [{x},{x+1},{x+2}]]
    await asyncio.sleep(0)
    pending[1].cancel()
    await asyncio.gather(*pending, return_exceptions=True)
# Run run() once with FIFO ready callbacks, no eager tasks. Trace events.""", (x,x+1,x+2,x+10,x+12)
    if lang=="java":
        end = x+2
        return f"""// src/Reservation.java
AtomicInteger slots = new AtomicInteger({x});
int a = slots.get(); // worker A
int b = slots.getAndAdd(2); // B
boolean one = slots.compareAndSet(a, 0); // A
int before = slots.getAndUpdate(v -> Math.min(v, {x+1})); // C
boolean two = slots.compareAndSet(b+1, 0); // B
// Operations interleave exactly in listing order.
// Trace one (1 true, 0 false), before, two (1 true, 0 false), slots.get().""",(0,end,1,0)
    if lang=="typescript":
        return f"""// src/refresh.ts, single JS event loop
let rev = {x};
const events: number[] = [];
const start = rev;
Promise.resolve().then(() => {{
  events.push(rev++);
  queueMicrotask(() => events.push(rev));
}}).then(() => events.push(++rev));
queueMicrotask(() => events.push(start === rev ? 0 : -1));
events.push(rev);
// Trace events after draining all microtasks.""",(x,x,-1,x+1,x+2)
    return f"""-- src/history.sql
WITH jobs(id) AS (VALUES (1),(2),(3)),
  writes(id,rev,qty) AS (VALUES (1,1,{x}),(1,3,2),(2,2,4),(2,1,9)),
  ranked AS (
    SELECT *, ROW_NUMBER() OVER(PARTITION BY id ORDER BY rev DESC) AS rn FROM writes
  )
SELECT SUM(COALESCE(qty, {x})) OVER (ORDER BY j.id ROWS UNBOUNDED PRECEDING)
FROM jobs j LEFT JOIN ranked r ON j.id=r.id AND r.rn=1 ORDER BY j.id;
-- Trace the single output column in order.""",(2,6,6+x)


def code(lang, level, variant, holdout):
    names, contract, base = RULES[lang][variant]
    names = names.split()
    guard = GUARDS[(variant+FAMILIES.index(lang)+int(holdout))%4]
    outer, preserve = OUTER[(variant+2*int(holdout))%4]
    if level:
        names.extend(guard[:2])
    if level==2:
        names.extend(("seq","force","saved"))
    args = ", ".join(names)
    source = {
        "python":f"def update({args}):\n    return HOLE",
        "java":"static int update(" + ", ".join("int "+x for x in names) + ") { return HOLE; }",
        "sql":f"SELECT {args}, HOLE AS result FROM reconciled",
        "typescript":"function update("+", ".join(x+": number" for x in names)+"): number { return HOLE; }"
    }[lang]
    syntax = {"python":"x if condition else y, == != and or",
              "sql":"CASE WHEN condition THEN x ELSE y END, = <> AND OR",
              "java":"condition ? x : y, == != && ||",
              "typescript":"condition ? x : y, === !== && ||"}[lang]
    policy = guard[2] if level else "No authorization check."
    final = outer+" seq is 0..5 and force is 0 or 1." if level==2 else "No override."
    if holdout:
        final = "Before all rules, equal first two arguments return 17. Otherwise: "+final
    files = ("src/update\n"+source, "spec/base\n"+contract, "spec/guard\n"+policy,
             "spec/override\n"+final)
    def answer(a,b,x=0,y=0,seq=0,force=0,saved=0):
        if holdout and a==b:
            return 17
        if level==2 and preserve(seq,force):
            return saved
        if level and guard[3](x,y):
            return -7
        return base(a,b)
    domain = [range(6),range(6)]
    if level:
        domain += [range(3),range(3)]
    if level==2:
        domain += [range(6),range(2),(3,9)]
    # Include every boundary plus a reproducible hidden sample of cross-file interactions.
    vectors = list(product(*domain))
    rng = Random(f"7900:{lang}:{level}:{variant}:{holdout}")
    rng.shuffle(vectors)
    checks = tuple((v,answer(*v)) for v in vectors[:700])
    instruction = f"""Complete HOLE in {lang} and predict results on the three input rows below in argument order.
All inputs are nonnegative integers. Override has highest priority, then guard, then base.
Use only these variables, integer literals, parentheses, + - *, < <= > >= and {syntax}.
No calls or chained comparisons. Use integer arithmetic and boolean conditions, no implicit casts.
Use signed 32-bit intermediates. Return only JSON {{"edit":"expression","predictions":[int,int,int]}}.
Limit expression to 640 ASCII characters and 200 lexical tokens. Rows: {json.dumps([r for r,_ in checks[:3]])}"""
    expected = tuple(y for _,y in checks[:3])
    if level==2:
        snippet,extra = trace(lang,variant,holdout)
        files = (*files[:2], files[2]+"\n"+snippet, files[3])
        instruction = instruction.replace("[int,int,int]", "[int,...]")
        instruction += ("\nAppend the independent trace requested in the extra source file to the same "
                        "predictions array after those three integers. Keep all entries flat.")
        expected += extra
    return Task(files,instruction,expected,checks,tuple(names))


def reasoning(family, level, variant, holdout):
    rng = Random(f"7900:{family}:{level}:{variant}:{holdout}")
    n = 3+level
    if family=="logic":
        # Permutation optimization with asymmetric costs and cross-file constraints.
        costs = [[rng.randrange(1,21) for _ in range(n)] for _ in range(n)]
        edges = [[rng.randrange(1,8) for _ in range(n)] for _ in range(n)]
        rules = ("Job 0 before job 1", "Job 1 must not be first",
                 "Jobs 0 and 1 cannot be adjacent", "Job 2 must be last")[variant]
        def feasible(p):
            a,b = p.index(0),p.index(1)
            return (a<b, b!=0, abs(a-b)>1, p[-1]==2)[variant] and (level<2 or p[0]!=n-1)
        def cost(p):
            return (sum(costs[i][j] for i,j in enumerate(p)) +
                    (sum(edges[a][b] for a,b in zip(p,p[1:])) if level else 0))
        best, order = min((cost(p),p) for p in permutations(range(n)) if feasible(p))
        files = (f"schedule: arrange jobs 0..{n-1} exactly once. {rules}.",
                 f"Base cost by [slot][job], zero based: {costs}",
                 f"Add transition cost [from][to] for consecutive jobs: {edges}" if level else "No transition costs.",
                 f"Job {n-1} cannot be first." if level==2 else "No further exclusions.")
        instruction = "Minimize total cost. Break ties by lexicographically smallest order. Return JSON array [cost,job0,job1,...] in scheduled order."
        return Task(files,instruction,(best,*order))
    rows = [(i%5, i+1, rng.randint(1,80),rng.randrange(2)) for i in range(5+level*5)]
    rng.shuffle(rows)
    excluded = variant
    final = {k:max(r for r in rows if r[0]==k) for k in range(5)}
    selected = [r for k,r in final.items() if k!=excluded and (level<2 or r[3]==1)]
    factor = variant+1
    files = ("Ledger entries [account,revision,amount,active]: "+str(rows[::2]),
             "Amendments (same schema): "+str(rows[1::2]),
             f"Merge sources. Keep only the largest revision per account. Always exclude account {excluded}.",
             ("Then exclude inactive (active=0) accounts. " if level==2 else "Ignore active flags. ")+
             f"Multiply retained amounts by {factor}.")
    instruction = "Return just JSON [retained account count, adjusted total, sum of retained revision numbers]."
    return Task(files,instruction,(len(selected),sum(r[2]*factor for r in selected),sum(r[1] for r in selected)))


@lru_cache(maxsize=128)
def task(key):
    family, tier, variant = key.split("_")
    index = int(variant)
    make = code if family in RULES else reasoning
    return make(family, LEVELS.index(tier), index%4, index>=4)


def score(key, submission, item=None):
    item = item or task(key)
    try:
        obj = json.loads(submission,object_pairs_hook=_unique)
        if item.names:
            if type(obj) is not dict or set(obj)!={"edit","predictions"}:
                raise ValueError
            solve = expression(obj["edit"],key.split("_")[0],item.names)
            for args,expected in item.checks:
                actual = solve(dict(zip(item.names,args)))
                if type(actual) is not int:
                    raise ValueError
                if actual!=expected:
                    return dict(outcome="wrong_edit", counterexample=[list(args),expected,actual])
            obj = obj["predictions"]
        if type(obj) is not list or any(type(x) is not int for x in obj):
            raise ValueError
        return dict(outcome="pass" if tuple(obj)==item.expected else
                    ("wrong_prediction" if item.names else "wrong_answer"))
    except (ValueError,TypeError,RecursionError,IndexError):
        return dict(outcome="invalid_format")


@lru_cache(maxsize=8)
def logs(rows):
    # Seven tokens per fixed-width record for the pinned tokenizer.
    return "".join(f"{100000+i}: {500000+(i*7919)%400000},\n" for i in range(rows))


def render(item, rows, position):
    chunks = [logs(rows//4)]*3 + [logs(rows-3*(rows//4))]
    chunks.insert({"first":0, "middle":2, "last":4}[position],item.files[0])
    for i, file in enumerate(item.files[1:]):
        chunks.insert(1+2*i,file)
    return ("Read the project packet. Numeric trace rows are unrelated background records.\n"
            + "\n".join(chunks) + "\n" + item.instruction)


@lru_cache(maxsize=48)
def prompt(key, target, position):
    item = task(key)
    group,index = key.rsplit("_",1)
    overhead = OVERHEAD[group][int(index)]
    return render(item,round((target-overhead)/7),position)


# Pinned tokenizer overhead including the rendered chat template, indexed by fixture.
OVERHEAD = {
    "python_simple": (346, 344, 347, 347, 360, 358),
    "python_complex": (373, 372, 373, 375, 388, 384),
    "python_demanding": (565, 561, 562, 565, 576, 573),
    "java_simple": (352, 351, 350, 357, 366, 365),
    "java_complex": (382, 379, 380, 386, 394, 395),
    "java_demanding": (596, 590, 591, 598, 604, 606),
    "sql_simple": (350, 361, 353, 352, 364, 375),
    "sql_complex": (376, 389, 380, 380, 392, 402),
    "sql_demanding": (606, 616, 607, 608, 618, 629),
    "typescript_simple": (350, 355, 352, 356, 364, 369),
    "typescript_complex": (382, 386, 384, 386, 395, 401),
    "typescript_demanding": (568, 569, 567, 570, 577, 584),
    "logic_simple": (261, 261, 263, 260, 261, 261),
    "logic_complex": (338, 338, 340, 337, 338, 338),
    "logic_demanding": (394, 394, 396, 393, 394, 394),
    "documents_simple": (288, 288, 288, 288, 288, 288),
    "documents_complex": (348, 348, 348, 348, 348, 348),
    "documents_demanding": (414, 414, 414, 414, 414, 414),
}
