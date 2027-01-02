"""Campaign I. Repair a six-module pipeline, preserve the ABI and plan its rebuild."""
import ast
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from random import Random

from . import campaign_tasks as tasks, engineering_fixtures as fixtures
from . import phase08p06_projects as projects

IDS = dict(I4A="phase09p01_engineering", I4B="phase09p01a_engineering_q4",
           I8A="phase09p01b_engineering_q8", I8B="phase09p01c_engineering_q8")
REFERENCES = {"I8A":"I4A", "I8B":"I4B"}
SEALS = {"G8":"58fe1fff676ae36bed45350723b1ccd04bc31c96e75c724b83516cddf4bd679b",
         "H8":"9169fbf4cdc4633188185dad07366536b0a82dd9373ced0c4275472767d12ec2"}
LEVELS = ("complex","advanced","expert","extreme")
LANGS = ("python","java","sql","typescript")
SIZES = (8192,16384,32768,40960)
DOMAIN = tuple(product(range(7),range(7),range(7),range(2),range(2),range(2)))
LIMIT = 4*4*3600
# Number of complete support modules plus a short trace tail. Calibrated against
# the pinned vocabulary. Every measured prompt still has to meet the 1% gate.
PADDING = {
    "reserve_complex": (28, 14), "reserve_advanced": (60, 14), "reserve_expert": (124, 14), "reserve_extreme": (156, 13),
    "lease_complex": (60, 10), "lease_advanced": (124, 10), "lease_expert": (156, 8), "lease_extreme": (28, 3),
    "ledger_complex": (124, 18), "ledger_advanced": (156, 22), "ledger_expert": (28, 9), "ledger_extreme": (60, 9),
    "route_complex": (156, 18), "route_advanced": (28, 14), "route_expert": (60, 7), "route_extreme": (124, 13),
    "packages_complex": (28, 11), "packages_advanced": (60, 10), "packages_expert": (124, 8), "packages_extreme": (156, 12),
    "intervals_complex": (60, 17), "intervals_advanced": (124, 23), "intervals_expert": (156, 19), "intervals_extreme": (28, 14),
    "migration_complex": (124, 13), "migration_advanced": (156, 16), "migration_expert": (28, 8), "migration_extreme": (60, 6),
    "rollback_complex": (156, 26), "rollback_advanced": (28, 21), "rollback_expert": (60, 16), "rollback_extreme": (124, 20),
    "retry_complex": (28, 11), "retry_advanced": (60, 15), "retry_expert": (124, 14), "retry_extreme": (156, 14),
    "reconcile_complex": (60, 9), "reconcile_advanced": (124, 9), "reconcile_expert": (156, 8), "reconcile_extreme": (28, 5),
}


def matrix():
    # Each family spans all four sizes and difficulties.
    for family,key in enumerate(fixtures.SERVICES):
        for level in range(4):
            yield f"{key}_{LEVELS[level]}", SIZES[(family+level)%4]


def schedule(name, case, available):
    items = list(matrix())
    # Split each family between the two independent parts, balanced by tier.
    subset = [(i,key,n) for i,(key,n) in enumerate(items)
              if (i//8+i%4)%2 == (name[-1]=="B")]
    # Preselect the twelve shortest and twelve most demanding controls.
    medium = sorted(subset,key=lambda item:(item[2],item[0]%4))[:6]
    dynamic = sorted(subset,key=lambda item:(item[0]%4,item[2]),reverse=True)[:6]
    for j,(i,key,n) in enumerate(subset):
        efforts = ("high","xhigh") if (j%2==0) != (name in REFERENCES) else ("xhigh","high")
        for effort in efforts:
            yield case(effort,key,n,effort=effort)
    if name in REFERENCES:
        for _,key,n in medium:
            yield case("medium",key,n,effort="medium")
        for _,key,n in dynamic:
            yield case("dynamic",key,n,effort="xhigh",cap=available(n))


def estimate(c):
    level = LEVELS.index(c.task.split("_")[1])
    return 32 + c.target//800 + level*24 + {"medium":36,"high":64,"xhigh":111}[c.effort] + (
        60 if c.group=="dynamic" else 0)


def render(node, lang):
    """Render only trusted fixture ASTs in the four expression dialects."""
    if isinstance(node,ast.Name):
        return node.id
    if isinstance(node,ast.Constant):
        return str(node.value)
    def sub(child):
        return render(child,lang)
    if isinstance(node,ast.UnaryOp):
        assert isinstance(node.op,ast.USub)
        return "-"+sub(node.operand)
    if isinstance(node,ast.IfExp):
        cond,yes,no = sub(node.test),sub(node.body),sub(node.orelse)
        if lang=="sql":
            return f"CASE WHEN {cond} THEN {yes} ELSE {no} END"
        if lang=="python":
            return f"({yes} if {cond} else {no})"
        return f"({cond} ? {yes} : {no})"
    ops = {ast.Add:"+",ast.Sub:"-",ast.Mult:"*",ast.Lt:"<",ast.LtE:"<=",ast.Gt:">",ast.GtE:">=",
           ast.Eq:{"sql":"=","typescript":"==="}.get(lang,"=="),
           ast.NotEq:{"sql":"<>","typescript":"!=="}.get(lang,"!="),
           ast.And:"and" if lang in ("sql","python") else "&&",
           ast.Or:"or" if lang in ("sql","python") else "||"}
    if isinstance(node,ast.Compare):
        op,children = node.ops[0],(node.left,node.comparators[0])
    elif isinstance(node,ast.BoolOp):
        op,children = node.op,node.values
    else:
        op,children = node.op,(node.left,node.right)
    return "("+(" "+ops[type(op)]+" ").join(map(sub,children))+")"


@dataclass(frozen=True)
class Module:
    name: str
    lang: str
    imports: tuple
    contract: str
    original: str
    correct: str


@lru_cache(maxsize=40)
def ticket(key):
    family,tier = key.split("_")
    index = tuple(fixtures.SERVICES).index(family)
    service = fixtures.SERVICES[family]
    level = LEVELS.index(tier)
    k = level+2
    rng = Random("engineering:7900:"+key)
    bad = rng.sample(range(6),k)
    modules = []
    for i,(name,contract,correct,mutant) in enumerate(service.ports):
        # Higher tiers cross language boundaries. The ABI includes every declared
        # input even if a particular implementation does not read it.
        lang = LANGS[(index+level+(i if level>=2 else 0))%4]
        trees = [ast.parse(s.format(k=k),mode="eval").body for s in (correct,mutant)]
        imports = sorted({n.id for tree in trees for n in ast.walk(tree) if isinstance(n,ast.Name)})
        good,broken = [render(tree,lang) for tree in trees]
        modules.append(Module(name,lang,tuple(imports),contract.format(k=k),broken if i in bad else good,good))
    return service,k,tuple(modules)


def rebuild(modules,changed):
    # Rebuild transitive dependents in earliest parallel waves. Other modules
    # already have valid build artifacts, including unaffected predecessors.
    wave = {}
    for m in modules:
        upstream = [wave[n] for n in m.imports if n in wave]
        if upstream or m.name in changed:
            wave[m.name] = max(upstream,default=0)+1
    return [sorted(n for n,v in wave.items() if v==i) for i in range(1,max(wave.values(),default=0)+1)]


def compile_ports(modules,edits):
    return [tasks.expression(edits.get(m.name,m.original),m.lang,m.imports) for m in modules]


def trace(service,modules,functions,args):
    values = dict(zip(service.inputs.split(),args,strict=True))
    for module,fn in zip(modules,functions,strict=True):
        value = fn(values)
        if type(value) is not int:
            raise ValueError
        values[module.name] = value
    return [values[m.name] for m in modules]


@lru_cache(maxsize=40)
def examples(key):
    service,k,modules = ticket(key)
    functions = compile_ports(modules,{})
    rng = Random("traces:7900:"+key)
    shuffled = list(DOMAIN)
    rng.shuffle(shuffled)
    failed = []
    for args in shuffled:
        actual = trace(service,modules,functions,args)
        if actual!=list(service.oracle(k,*args)):
            failed.append((args,actual))
            if len(failed)==2:
                break
    return failed,rng.sample(shuffled,3)


def packet(key,number,tail):
    service,k,modules = ticket(key)
    failed,inputs = examples(key)
    files = [f"incident.md | {service.incident} Release {k}. Repair the current implementation. "
             f"Inputs in order: {service.inputs}. First three integers 0..6 inclusive, remaining three bits 0 or 1. "
             "All combinations are legal. Each module returns an integer. Boolean flags return 1 for true, 0 otherwise. "
             "Every intermediate result is public. Read the ordered manifest, contracts and traces. "
             "Unrelated worker plugins and numeric telemetry can be ignored.\n",
             "manifest | execution and public output order: "+", ".join(m.name for m in modules)+"\n"]
    for m in modules:
        files.append(f"src/{m.name} [{m.lang}] imports({', '.join(m.imports)}) returns {m.original}\n")
    files.append("api/contracts.md | authoritative, including on error paths\n"+
                 "\n".join(f"{m.name}: {m.contract}" for m in modules)+"\n")
    files.append("logs/failures | input and observed buggy output, not expected:\n"+json.dumps(failed)+"\n")
    rng = Random("file-order:"+key)
    body = files[2:]
    rng.shuffle(body)
    parts = files[:2]
    support = projects.background(number)
    for i,file in enumerate(body):
        parts.extend(support[number*i//len(body):number*(i+1)//len(body)])
        parts.append(file)
    parts.append(tasks.logs(tail))
    parts.append("""Supply the smallest file patch restoring all contracts, assuming each module receives correct upstream values.
Only replace faulty expressions. Use each module's declared imports only. No interface changes.
Also compute the incremental rebuild. Rebuild edited modules and every transitive dependent via declared imports.
Start each affected module in the earliest parallel wave strictly after all affected imports. Unaffected imports already exist.
Sort names alphabetically inside each wave. Predict all six corrected outputs for each independent input in order:
"""+json.dumps(inputs)+"""
Return JSON only, at most 2048 characters. Keys: "edits" (map of changed module names to expression strings),
"waves" (array of arrays of module names), "predictions" (three arrays of six integers).
Use signed integer expressions, decimal literals 0..999999, parentheses, + - *, < <= > >= and the syntax below.
Conditions must be boolean. No calls, comments, statements, casts, chained comparisons or other operators.
Max 640 ASCII characters and 200 tokens per expression. All branches must be valid in signed 32-bit arithmetic.
"""+ "\n".join(lang+": "+projects.SYNTAX[lang] for lang in sorted({m.lang for m in modules})))
    return "".join(parts)


@lru_cache(maxsize=40)
def prompt(key):
    return packet(key,*PADDING[key])


def score(key,text):
    if text is None:
        return dict(outcome="oversize")
    service,k,modules = ticket(key)
    try:
        if type(text) is not str or len(text)>2048:
            raise ValueError
        response = json.loads(text,object_pairs_hook=tasks._unique)
        if type(response) is not dict or set(response)!={"edits","waves","predictions"}:
            raise ValueError
        edits,waves,predicted = (response[n] for n in ("edits","waves","predictions"))
        if (type(edits) is not dict or not edits or type(waves) is not list
                or any(type(w) is not list or any(type(n) is not str for n in w) for w in waves)
                or type(predicted) is not list or len(predicted)!=3 or any(
                    type(v) is not list or len(v)!=6 or any(type(n) is not int for n in v) for v in predicted)):
            raise ValueError
        if not edits.keys()<={m.name for m in modules}:
            return dict(outcome="interface_change")
        functions = compile_ports(modules,edits)
        changed = {m.name for m in modules if m.original!=m.correct}
        flags = dict(minimal=edits.keys()==changed, rebuild=waves==rebuild(modules,changed),
                     predictions=predicted==[list(service.oracle(k,*args)) for args in examples(key)[1]])
        for args in DOMAIN:
            expected = service.oracle(k,*args)
            actual = trace(service,modules,functions,args)
            if tuple(actual)!=expected:
                i = next(i for i,v in enumerate(expected) if v!=actual[i])
                return dict(outcome="wrong_edit",module=modules[i].name,counterexample=list(args),
                            expected=expected[i],actual=actual[i],**flags)
        outcome = next((error for flag,error in (("minimal","unnecessary_edit"),("rebuild","wrong_rebuild"),
                         ("predictions","wrong_prediction")) if not flags[flag]),"pass")
        return dict(outcome=outcome,**flags)
    except (TypeError,ValueError,RecursionError,IndexError):
        return dict(outcome="invalid_format")


def verify_pair(row,reference):
    """Match controls by ticket, independent of order and the varied setting."""
    c = row["case"]
    group = {"medium":"high","dynamic":"xhigh"}.get(c["group"],c["group"])
    matches = [r for r in reference if r["case"]["task"]==c["task"] and r["case"]["group"]==group]
    if len(matches)!=1:
        raise ValueError("Missing or duplicate engineering reference")
    ref = matches[0]
    if (dict(c,group=group,effort=group,cap=16384)!=ref["case"]
            or ref["prompt_sha256"]!=row["prompt_sha256"]
            or ref["metrics"]["prompt_eval_count"]!=row["metrics"]["prompt_eval_count"]):
        raise ValueError("Engineering inputs or controls differ")
