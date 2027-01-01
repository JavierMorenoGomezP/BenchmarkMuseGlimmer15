"""Twelve-turn editor sessions with a separately computed expected policy at every step."""
from functools import lru_cache
from itertools import product
from random import Random
import json

from . import campaign_tasks as tasks, phase08p06_projects as projects

ID = "phase08p07_revisions"
TURNS = 12
BASES = {
    "python": ("Return x minus y, floored at zero.", lambda x,y: max(0,x-y)),
    "java": ("Return the smaller of x plus twice y and 9.", lambda x,y: min(9,x+2*y)),
    "typescript": ("Return absolute difference of x and y plus 1.", lambda x,y: abs(x-y)+1),
    "sql": ("Return 0 if y is zero, else x times y minus 2.", lambda x,y: 0 if not y else x*y-2),
}
CHANGES = (
    "Implement the original base only. Ignore all flags.",
    "Add a guard before the base. If locked is 1, return -5.",
    "Change the guard. Owner 1 now bypasses the lock.",
    "After the guard add a cap. No base result may exceed 6.",
    "Add a top-priority override before every rule. When mode is 2 return saved unchanged.",
    "Temporarily replace ONLY the base with x plus y plus 1. Keep all other rules.",
    "Change the cap to 4. Owner 1 no longer bypasses the lock. Keep the temporary base.",
    "Restore the original step 1 base. Retain the current guard, cap and override.",
    "Roll back the entire policy to exactly the end of step 5.",
    "After the guard but before the cap, mode 1 adds 3 to the base result. Keep mode 2 unchanged.",
    "Change precedence. The guard now runs before the mode 2 override. Retain the owner bypass.",
    "Remove the cap entirely. Keep every other rule as of step 11.",
)
NAMES = ("x","y","locked","owner","mode","saved")


def schedule(case):
    for block in (0,1):
        for i,lang in enumerate(BASES):
            size = (8192,32768)[(i+block)%2]
            efforts = ("high","xhigh") if (i//2+block)%2==0 else ("xhigh","high")
            for effort in efforts:
                for turn in range(1,TURNS+1):
                    yield case(f"{size//1024}k_{effort}",lang,size,effort=effort,turn=turn)


def expected(lang,turn,x,y,locked,owner,mode,saved):
    blocked = turn>=2 and locked and (turn in (2,7,8) or not owner)
    if 5<=turn<=10 and mode==2:
        return saved
    if blocked:
        return -5
    if turn>=11 and mode==2:
        return saved
    value = x+y+1 if turn in (6,7) else BASES[lang][1](x,y)
    if turn>=10 and mode==1:
        value += 3
    if turn in (7,8):
        return min(4,value)
    return min(6,value) if 4<=turn<=11 else value


@lru_cache(maxsize=48)
def item(lang,turn):
    if not 1<=turn<=TURNS:
        raise ValueError("Invalid revision")
    domain = list(product(range(7),range(7),range(2),range(2),range(3),(2,9)))
    Random(f"revisions:7900:{lang}:{turn}").shuffle(domain)
    checks = tuple((v,expected(lang,turn,*v)) for v in domain)
    inputs = [v for v,_ in checks[:3]]
    instruction = (f"Step {turn}. {CHANGES[turn-1]}\n"
                   "Return the entire current expression, not a diff. User instructions override earlier replies. "
                   "Use the original output format. Predict the three rows in order: "+json.dumps(inputs))
    return tasks.Task((),instruction,tuple(y for _,y in checks[:3]),checks,NAMES)


@lru_cache(maxsize=96)
def turn_message(lang,size,turn):
    change = item(lang,turn).instruction
    if turn>1:
        return change
    files = (f"ticket/source: implement a {lang} integer expression. Input order is {', '.join(NAMES)}.",
             "ticket/schema: x,y are integers 0..6. locked,owner are 0 or 1. mode is 0,1,2. saved is 2 or 9.",
             "ticket/base: "+BASES[lang][0],
             f"ticket/syntax: use only inputs, integers, parentheses, + - *, < <= > >= and {projects.SYNTAX[lang]}. "
             "Boolean conditions only. No calls, casts or chained comparisons. Signed 32-bit intermediates.")
    instruction = ('For every revision return only JSON {"edit":"expression","predictions":[int,int,int]}. '
                   'Limit the edit to 640 ASCII characters and 200 lexical tokens.\n'+change)
    return projects.packet(files,instruction,{8192:30,32768:126}[size])


def messages(case,rows):
    result = []
    start = len(rows)-case.turn+1
    if start<0:
        raise ValueError("Missing session prefix")
    for turn,r in enumerate(rows[start:],1):
        prior = r["case"]
        if (prior["turn"]!=turn or prior["task"]!=case.task or prior["group"]!=case.group
                or prior["target"]!=case.target or prior["effort"]!=case.effort
                or type(r["submission"]) is not str):
            raise ValueError("Inconsistent revision history")
        result.extend([dict(role="user",content=turn_message(case.task,case.target,turn)),
                       dict(role="assistant",content=r["submission"])])
    return result+[dict(role="user",content=turn_message(case.task,case.target,case.turn))]


def score(case,text):
    return tasks.score(case.task,text,item(case.task,case.turn))
