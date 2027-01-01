"""Fresh cross-file repairs and operational decisions. No model code is executed."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from random import Random

from . import campaign_tasks as tasks, project_repairs

ID = "phase08p06_projects"
LANGUAGES = ("python", "java", "sql", "typescript")
SIZES = (16384, 28672, 40960)
# Twelve independent tickets. x is the prior state, y the incoming value.
# The action gates the second edit, which must preserve x on rejection.
TICKETS = {
    "python_stock": ("Inventory", "Ship y units only if x covers y plus a reserve of 2.",
                     "Priority removes the reserve.", "Subtract the shipment.",
                     lambda x,y,p: x >= y + (0 if p else 2), lambda x,y: x-y),
    "java_window": ("Revision window", "Accept only the next revision after x.",
                    "Priority accepts any strictly newer revision.", "Store y.",
                    lambda x,y,p: y>x and (p or y==x+1), lambda x,y: y),
    "sql_credit": ("Invoice credits", "Allow a positive credit y up to the open amount x.",
                   "Priority also permits excess credit, still positive.", "Subtract y, flooring at zero.",
                   lambda x,y,p: y>0 and (p or y<=x), lambda x,y: max(0,x-y)),
    "typescript_scroll": ("Scroll cursor", "Move forward by y only when the result is below 9.",
                          "Priority can also land exactly on 9.", "Add y.",
                          lambda x,y,p: x+y<9 or (p and x+y==9), lambda x,y: x+y),
    "python_delay": ("Backoff", "Accept only positive delays y at least as large as x.",
                     "Priority waives the lower bound x but never positivity.", "Store twice y capped at 11.",
                     lambda x,y,p: y>0 and (p or y>=x), lambda x,y: min(11,2*y)),
    "java_merge": ("Replica merge", "Accept a different value y within two units of x.",
                   "Priority widens the tolerance to four units.", "Store the larger value plus one.",
                   lambda x,y,p: 0<abs(x-y)<=(4 if p else 2), lambda x,y: max(x,y)+1),
    "sql_rebate": ("Order rebate", "Accept a quantity y of at least 3 if x is positive.",
                   "Priority lowers the minimum quantity to 1.", "Reduce x by twice y, minimum 1.",
                   lambda x,y,p: x>0 and y>=(1 if p else 3), lambda x,y: max(1,x-2*y)),
    "typescript_retry": ("Retry timer", "Accept only if current time y has reached deadline x.",
                         "Priority allows one tick early.", "Store y plus 3 unless late by over 2, then store y plus 6.",
                         lambda x,y,p: y+p>=x, lambda x,y: y+(6 if y-x>2 else 3)),
    "python_range": ("Range coalescing", "Accept a new endpoint y from x through x+3 inclusive.",
                     "Priority also permits x-1.", "Store one beyond the larger endpoint.",
                     lambda x,y,p: x-p<=y<=x+3, lambda x,y: max(x,y)+1),
    "java_pool": ("Permit pool", "Accept a positive request y costing two permits per unit if x covers it.",
                  "Priority can borrow up to 2 permits.", "Deduct the full cost, allowing a negative balance.",
                  lambda x,y,p: y>0 and 2*y<=x+2*p, lambda x,y: x-2*y),
    "sql_import": ("Daily import", "Accept an incoming count y above x and no more than 8.",
                   "Priority also permits equality with x, still at most 8.", "Store twice the increase plus x.",
                   lambda x,y,p: y<=8 and (y>x or (p and y==x)), lambda x,y: 2*y-x),
    "typescript_resize": ("Viewport", "Accept widths y of at least 2 and at most twice x.",
                          "Priority adds 3 to the upper bound.", "Store y minus one for a gutter if y exceeds 5, else y.",
                          lambda x,y,p: 2<=y<=2*x+3*p, lambda x,y: y-int(y>5)),
}
DECISIONS = ("rota_0","audit_0","rota_1","audit_1")
SYNTAX = {"python":"a if test else b, == != and or",
          "java":"test ? a : b, == != && ||",
          "typescript":"test ? a : b, === !== && ||",
          "sql":"CASE WHEN test THEN a ELSE b END, = <> AND OR"}


def schedule(case):
    # Rotate sizes and balance effort order independently of language and size.
    names = list(TICKETS)
    for i,name in enumerate(DECISIONS):
        names.insert(4*i+3,name)
    for block in range(3):
        for i,key in enumerate(names):
            size = SIZES[(block+i)%3]
            efforts = ("high","xhigh") if (i+block)%2==0 else ("xhigh","high")
            for effort in efforts:
                yield case(f"{size//1024}k_{effort}",key,size,effort=effort)


@lru_cache(maxsize=32)
def background(count):
    # Fixed prefix of the same synthetic repository across sizes, with its own tests.
    rng = Random("workbench-v1:7900")
    return tuple(project_repairs._support(i,rng) for i in range(count))


def packet(files, instruction, count):
    modules = background(count)
    chunks = ["Read only the four ticket files below. The independent Python plugins are unrelated.\n"]
    for i,file in enumerate(files):
        chunks.append(file+"\n")
        chunks.extend(modules[count*i//4:count*(i+1)//4])
    return "".join(chunks)+"\n"+instruction


def update(key,x,y,priority,locked,owner):
    *_,allowed,commit = TICKETS[key]
    decision = -3 if locked and not owner else int(allowed(x,y,priority))
    return decision,commit(x,y) if decision==1 else x


EXAMPLES = ((3,2,1,1,0),(4,5,1,0,0),(6,3,0,1,1),(0,0,1,0,0))


def repair(key):
    title,rule,exception,write,*_ = TICKETS[key]
    lang = key.split("_")[0]
    files = (f"ticket/schema: {title}. All inputs are integers. x and y range 0..10. priority, locked, owner are 0 or 1.",
             f"ticket/decide: {rule} {exception} Priority means priority equals 1. Return 1 if accepted, else 0.",
             "ticket/access: Before all rules a locked row (locked=1) with owner=0 returns -3 instead, even for priority.",
             f"ticket/apply: Only on decision 1 apply this rule: {write} Otherwise preserve x.")
    instruction = f"""Repair two {lang} integer expressions. decision uses x,y,priority,locked,owner.
stored uses those inputs and may also use decision. Predict [decision,stored] for each independent row in that input order:
{json.dumps(EXAMPLES)}. Return only JSON {{"decision":"expression","stored":"expression","predictions":[[int,int],...]}}.
Use only listed names, integer literals, parentheses, + - *, < <= > >= and {SYNTAX[lang]}.
No calls, casts or chained comparisons. All conditions must be boolean. Each expression at most 640 ASCII characters and 200 lexical tokens. Signed 32-bit intermediates."""
    return files,instruction


@lru_cache(maxsize=4)
def decision(key):
    rng = Random("operations:7900:"+key)
    if key.startswith("rota"):
        jobs = [(i,rng.randrange(9),rng.randint(1,4),rng.randint(3,14)) for i in range(9)]
        limit = 3+int(key[-1])
        def valid(subset):
            spans = sorted((s,s+d) for _,s,d,_ in subset)
            return len(subset)<=limit and all(a[1]<=b[0] for a,b in zip(spans,spans[1:]))
        options = [[j for j,take in zip(jobs,bits) if take] for bits in product((0,1),repeat=len(jobs))]
        reward,ids = min((-sum(j[3] for j in sub),tuple(j[0] for j in sub)) for sub in options if valid(sub))
        files = ("ticket/slots: one crew, jobs [id,start,duration,reward] "+str(jobs[:5]),
                 "ticket/addendum: additional jobs "+str(jobs[5:]),
                 f"ticket/rules: take at most {limit} jobs. No overlapping times. End equals next start is legal.",
                 "ticket/goal: maximize total reward. Break ties by lexicographically smallest sorted ID list.")
        return files,"Return only a flat JSON integer array [total reward, ...chosen IDs in ascending order].",(-reward,*ids)
    entries = [(i%7,i+1,rng.randint(1,60),rng.randint(0,1)) for i in range(21)]
    rng.shuffle(entries)
    hold = int(key[-1])+2
    latest = {k:max(row for row in entries if row[0]==k) for k in range(7)}
    kept = [v for k,v in latest.items() if k!=hold and v[3]==0]
    files = ("ticket/import: rows [id,revision,units,deleted] "+str(entries[:11]),
             "ticket/second: same schema "+str(entries[11:]),
             f"ticket/policy: drop account {hold}. Merge by highest revision per ID, then remove deleted=1.",
             "ticket/billing: first 20 units per retained ID cost 3 each. Additional units cost 2 each.")
    expected = (len(kept),sum(v[2] for v in kept),sum(2*v[2]+min(20,v[2]) for v in kept))
    return files,"Return only JSON [retained count,total retained units,total cost] as integers.",expected


@lru_cache(maxsize=48)
def prompt(key,target):
    files,instruction = repair(key) if key in TICKETS else decision(key)[:2]
    if key.startswith("rota"):
        instruction += (" Calculate full rewards for complete jobs only. There are no travel costs, "
                        "prerequisites, breaks, or minimum crew hours. Intervals include their starting "
                        "time and exclude their ending time. The order of IDs in the answer is independent "
                        "of the chronological execution order. Omit explanation and markdown.")
    return packet(files,instruction,{16384:62,28672:110,40960:158}[target])


def score(key,text):
    try:
        obj = json.loads(text,object_pairs_hook=tasks._unique)
        if key in DECISIONS:
            if type(obj) is not list or any(type(n) is not int for n in obj):
                raise ValueError
            return dict(outcome="pass" if tuple(obj)==decision(key)[2] else "wrong_answer")
        if type(obj) is not dict or set(obj)!={"decision","stored","predictions"}:
            raise ValueError
        lang = key.split("_")[0]
        names = ("x","y","priority","locked","owner")
        decide = tasks.expression(obj["decision"],lang,names)
        store = tasks.expression(obj["stored"],lang,names+("decision",))
        rows = obj["predictions"]
        if (type(rows) is not list or len(rows)!=len(EXAMPLES) or
                any(type(r) is not list or len(r)!=2 or any(type(i) is not int for i in r) for r in rows)):
            raise ValueError
        for args in product(range(11),range(11),range(2),range(2),range(2)):
            env = dict(zip(names,args))
            action = env["decision"] = decide(env)
            value = store(env)
            if type(action) is not int or type(value) is not int:
                raise ValueError
            if (action,value)!=update(key,*args):
                return dict(outcome="wrong_edit",counterexample=list(args))
        exact = rows==[list(update(key,*a)) for a in EXAMPLES]
        return dict(outcome="pass" if exact else "wrong_prediction")
    except (ValueError,TypeError,RecursionError,IndexError):
        return dict(outcome="invalid_format")
