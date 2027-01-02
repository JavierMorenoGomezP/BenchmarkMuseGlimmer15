"""Small versioned services. Each port has one public contract and a seeded faulty implementation.

The independent Python oracles consume only bounded integers. The text expressions
are fixture data for the restricted interpreter, never passed to eval or exec.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    inputs: str  # three counters in [0,6], followed by three bits
    incident: str
    ports: tuple  # name, contract, reference expression, mutant
    oracle: object


def reserve(k, stock, units, held, vip, frozen, admin):
    floor = 0 if vip else k
    free = stock-held-floor
    status = -2 if frozen and not admin else int(units>0 and free>=units)
    left = stock-units if status==1 else stock
    back = max(0,units-free) if status==0 else 0
    return floor,free,status,left,back,int(status==1 and left<=held+k)


def lease(k, now, expiry, generation, owner, cancelled, pending):
    valid = int(owner and now<expiry)
    revoke = int(cancelled or (pending and not valid))
    action = -1 if revoke else 1 if valid else 2 if now>=expiry else 0
    until = 0 if revoke else now+k if action>0 else expiry
    epoch = generation+int(action==2)
    return valid,revoke,action,until,epoch,int(action>0 and pending and epoch==generation)


def ledger(k, paid, due, credit, bonus, disputed, settled):
    net = paid+credit+bonus*k
    charge = min(6,net)
    code = -1 if disputed else 2 if settled else int(charge>=due)
    used = due if code==1 else 0
    return net,charge,code,used,net-used,int(not disputed and not settled and net>6)


def route(k, local, remote, schema, offline, stale, forced):
    compatible = int(schema>=k)
    usable = int(compatible and not stale)
    origin = 1 if usable and (offline or not forced) else -1 if offline else 2
    version = local if origin==1 else remote if origin==2 else -1
    refresh = int(origin==2 and (not usable or version!=local))
    return compatible,usable,origin,version,refresh,schema if not refresh else max(k,schema)


def packages(k, installed, candidate, blocked, pinned, preview, strict):
    def legal(v):
        return int(v>=k and v!=blocked and (not strict or v<6))
    keep = legal(installed)
    take = legal(candidate)*int(not preview)
    choice = installed if keep and (pinned or not take or installed>=candidate) else (
        candidate if not pinned and take else -1)
    change = int(choice>=0 and choice!=installed)
    return keep,take,choice,change,int(change and choice<installed),int(choice<0)


def intervals(k, start, end, fence, closed, priority, paused):
    length = max(0,end-start+closed)
    cost = length*(1 if priority else 2)
    overlap = max(0,end+closed-max(start,fence))
    weight = cost+overlap*k
    ok = int(not paused and length>0 and weight<=12)
    return length,cost,overlap,weight,ok,12-weight if ok else 12


def migration(k, old, incoming, epoch, tomb, replay, locked):
    fresh = int(incoming>old or (incoming==old and tomb))
    code = -1 if locked else 0 if replay or not fresh else 2 if tomb else 1
    version = incoming if code>0 else old
    next_epoch = epoch+int(code>0 and version!=old)
    visible = int(code!=2 and version>=k)
    return fresh,code,version,next_epoch,visible,int(code>0 and (visible or tomb))


def rollback(k, balance, debit, revision, owner, failed, emitted):
    amount = debit+(0 if owner else k)
    valid = int(balance>=amount)
    code = 409 if not valid else 503 if failed else 201
    value = balance-amount if code==201 else balance
    version = revision+int(code==201)
    return amount,valid,code,value,version,int(emitted and code!=201)


def retry(k, now, attempt, limit, urgent, running, cancel):
    delay = min(9,(attempt+1)*k)
    allowed = int(attempt<limit and not cancel)
    action = (-1 if running else -2) if cancel else 0 if running else 1 if allowed else 2
    due = (now if urgent else now+delay) if action==1 else -1
    count = attempt+int(action==1)
    return delay,allowed,action,due,count,int(action in (-2,2))


def reconcile(k, local, upstream, watermark, dirty, force, retired):
    ahead = int(upstream>watermark)
    conflict = int(dirty and ahead and upstream!=local)
    adopt = int(not retired and ahead and (force or not conflict))
    chosen = -1 if retired else upstream if adopt else local
    mark = max(watermark,upstream) if adopt or retired else watermark
    return ahead,conflict,adopt,chosen,mark,int(not retired and not adopt and dirty and mark+k<=local)


SERVICES = {
    "reserve": Service("stock units held vip frozen admin", "Retail checkout. A priority exemption and a safety alarm share a threshold.", (
        ("floor","VIP waives the {k} reserve, including on frozen accounts.","0 if vip==1 else {k}","{k} if vip==1 else 0"),
        ("free","Stock less held units and floor, even when negative.","stock-held-floor","stock-held+floor"),
        ("status","Frozen non-admin gets -2 first. Otherwise 1 for positive units within free, else 0.","-2 if frozen==1 and admin==0 else 1 if units>0 and units<=free else 0","-2 if frozen==1 else 1 if units>0 and units<free else 0"),
        ("left","Deduct units only on 1.","stock-units if status==1 else stock","stock-units if status!=0 else stock"),
        ("back","Only on 0, return units minus free floored at zero. Otherwise zero.","units-free if status==0 and units>free else 0","units-free if status!=1 else 0"),
        ("alarm","Successful checkout leaving at most held plus {k}, even for VIP.","1 if status==1 and left<=held+{k} else 0","1 if left<held+{k} else 0"),
    ),reserve),
    "lease": Service("now expiry generation owner cancelled pending", "Concurrent lease renewal. Atomic snapshot before dispatch.", (
        ("valid","Owner bit set and strictly before expiry.","1 if owner==1 and now<expiry else 0","1 if owner==1 and now<=expiry else 0"),
        ("revoke","Cancellation or pending work without a valid lease.","1 if cancelled==1 or (pending==1 and valid==0) else 0","1 if (cancelled==1 or pending==1) and valid==0 else 0"),
        ("action","Revoke -1 first, valid renewal 1, expired acquisition 2, otherwise 0.","-1 if revoke==1 else 1 if valid==1 else 2 if now>=expiry else 0","1 if valid==1 else -1 if revoke==1 else 2 if now>expiry else 0"),
        ("until","Revocation clears to 0. Renewal or acquisition expires at now plus {k}, otherwise unchanged.","0 if revoke==1 else now+{k} if action>0 else expiry","0 if revoke==1 else expiry+{k} if action>0 else expiry"),
        ("epoch","Increment generation only on acquisition.","generation+1 if action==2 else generation","generation+1 if action>0 else generation"),
        ("deliver","Pending, positive action and unchanged generation.","1 if pending==1 and action>0 and epoch==generation else 0","1 if pending==1 and epoch==generation else 0"),
    ),lease),
    "ledger": Service("paid due credit bonus disputed settled", "Invoice reconciliation. Bonus must pass through the same billing cap.", (
        ("net","Sum paid and credit then add {k} for bonus.","paid+credit+{k}*bonus","paid+credit+{k}*(1-bonus)"),
        ("charge","Cap the whole net at 6.","6 if net>6 else net","net if bonus==1 else 6 if net>6 else net"),
        ("code","Disputed -1 takes priority over settled 2. Otherwise 1 if charge covers due, else 0.","-1 if disputed==1 else 2 if settled==1 else 1 if charge>=due else 0","2 if settled==1 else -1 if disputed==1 else 1 if charge>due else 0"),
        ("used","Consume due only for code 1.","due if code==1 else 0","due if code>0 else 0"),
        ("carry","Preserve uncharged excess. Subtract used from net.","net-used","charge-used"),
        ("audit","Neither disputed nor settled, and net exceeds 6.","1 if disputed==0 and settled==0 and net>6 else 0","1 if disputed==0 and net>=6 else 0"),
    ),ledger),
    "route": Service("local remote schema offline stale forced", "Offline-first adapter refactor. Local and remote versions use different stores.", (
        ("compatible","Schema is at least {k}.","1 if schema>={k} else 0","1 if schema>{k} else 0"),
        ("usable","Compatible and not stale.","1 if compatible==1 and stale==0 else 0","1 if compatible==1 or stale==0 else 0"),
        ("origin","Use local 1 when usable unless forced online. Otherwise offline gives -1, online remote gives 2.","1 if usable==1 and (offline==1 or forced==0) else -1 if offline==1 else 2","1 if usable==1 and forced==0 else -1 if offline==1 else 2"),
        ("version","Origin 1 selects local, 2 selects remote, error gives -1.","local if origin==1 else remote if origin==2 else -1","remote if origin==2 else local"),
        ("refresh","Remote selected and either unusable locally or different version.","1 if origin==2 and (usable==0 or version!=local) else 0","1 if origin==2 and version!=local else 0"),
        ("schema_out","Refresh raises schema to at least {k}, never downgrades. Otherwise unchanged.","{k} if refresh==1 and schema<{k} else schema","{k} if refresh==1 else schema"),
    ),route),
    "packages": Service("installed candidate blocked pinned preview strict", "Dependency resolver. Preview describes only the candidate. A pin cannot fall back.", (
        ("keep","Installed is legal at {k} or above excluding blocked and, in strict mode, 6.","1 if installed>={k} and installed!=blocked and (strict==0 or installed<6) else 0","1 if installed>{k} and installed!=blocked else 0"),
        ("take","Candidate legal by the same version rules and not a preview.","1 if candidate>={k} and candidate!=blocked and (strict==0 or candidate<6) and preview==0 else 0","1 if candidate>={k} and candidate!=blocked and preview==0 else 0"),
        ("choice","Pin requires legal installed. Otherwise greatest eligible version. No solution gives -1.","installed if keep==1 and (pinned==1 or take==0 or installed>=candidate) else candidate if pinned==0 and take==1 else -1","candidate if take==1 and (keep==0 or candidate>installed) else installed if keep==1 else -1"),
        ("change","A solution different from installed.","1 if choice>=0 and choice!=installed else 0","1 if choice!=installed else 0"),
        ("downgrade","Change to a lower version.","1 if change==1 and choice<installed else 0","1 if choice<installed else 0"),
        ("error","No solution.","1 if choice<0 else 0","1 if choice<0 or choice==6 else 0"),
    ),packages),
    "intervals": Service("start end fence closed priority paused", "Interval cost optimizer. Integer ticks start inclusive, end inclusive only when closed.", (
        ("length","Count ticks, empty intervals give zero.","end-start+closed if end+closed>start else 0","end-start+closed if end>start else 0"),
        ("cost","Charge two per tick, one for priority.","length*(2-priority)","length*(1+priority)"),
        ("overlap","Count interval ticks at or after fence.","end+closed-fence if fence>start and end+closed>fence else length if fence<=start else 0","end+closed-fence if end+closed>fence else 0"),
        ("weight","Add {k} per overlap tick to cost, also for priority.","cost+{k}*overlap","cost+{k}*overlap*(1-priority)"),
        ("ok","Not paused, nonempty and weight at most 12.","1 if paused==0 and length>0 and weight<=12 else 0","1 if paused==0 and weight<12 else 0"),
        ("remaining","Start from 12 and deduct weight only on ok.","12-weight if ok==1 else 12","12-weight"),
    ),intervals),
    "migration": Service("old incoming epoch tomb replay locked", "Schema migration. Preserve tombstones across replay and version ties.", (
        ("fresh","Newer version or equal version with tombstone.","1 if incoming>old or (incoming==old and tomb==1) else 0","1 if incoming>old else 0"),
        ("code","Lock -1 beats replay. Replay or nonfresh 0. Accepted tombstone 2, ordinary write 1.","-1 if locked==1 else 0 if replay==1 or fresh==0 else 2 if tomb==1 else 1","0 if replay==1 else -1 if locked==1 else 2 if tomb==1 else fresh"),
        ("version","Adopt incoming only for positive codes.","incoming if code>0 else old","incoming if code==1 else old"),
        ("next_epoch","Bump epoch once on accepted version change.","epoch+1 if code>0 and version!=old else epoch","epoch+1 if code>0 else epoch"),
        ("visible","Version at least {k} unless this operation accepted a tombstone.","1 if code!=2 and version>={k} else 0","1 if tomb==0 and version>={k} else 0"),
        ("publish","Accepted and either visible or a tombstone.","1 if code>0 and (visible==1 or tomb==1) else 0","1 if code>0 and visible==1 else 0"),
    ),migration),
    "rollback": Service("balance debit revision owner failed emitted", "Transactional outbox. Credit checks precede storage failure handling.", (
        ("amount","Debit plus a fee of {k} waived for owner.","debit+{k}*(1-owner)","debit+{k}*owner"),
        ("valid","Balance covers amount including fee.","1 if balance>=amount else 0","1 if balance>amount else 0"),
        ("code","Insufficient gets 409, otherwise failed gets 503, otherwise 201.","409 if valid==0 else 503 if failed==1 else 201","503 if failed==1 else 409 if valid==0 else 201"),
        ("value","Only 201 deducts amount from balance.","balance-amount if code==201 else balance","balance-amount if code!=409 else balance"),
        ("version","Only 201 increments revision.","revision+1 if code==201 else revision","revision+valid"),
        ("compensate","Emitted operation without a 201.","1 if emitted==1 and code!=201 else 0","1 if emitted==1 and code==503 else 0"),
    ),rollback),
    "retry": Service("now attempt limit urgent running cancel", "Scheduler debugging. Attempt is zero-based. Running work must acknowledge cancellation.", (
        ("delay","Multiply attempt plus one by {k}, capped at 9.","9 if (attempt+1)*{k}>9 else (attempt+1)*{k}","(attempt+1)*{k}"),
        ("allowed","Below limit and not cancelled.","1 if attempt<limit and cancel==0 else 0","1 if attempt<=limit and cancel==0 else 0"),
        ("action","Cancellation returns -1 if running, -2 otherwise. Else running 0, allowed 1, exhausted 2.","-1 if cancel==1 and running==1 else -2 if cancel==1 else 0 if running==1 else 1 if allowed==1 else 2","0 if running==1 else -2 if cancel==1 else 1 if allowed==1 else 2"),
        ("due","Only action 1 schedules, now for urgent or now plus delay. All other actions -1.","now+delay*(1-urgent) if action==1 else -1","now+delay if action==1 else -1"),
        ("count","Increment attempt exactly for action 1.","attempt+1 if action==1 else attempt","attempt+allowed"),
        ("done","Idle cancellation or exhausted action.","1 if action==-2 or action==2 else 0","1 if action<0 or action==2 else 0"),
    ),retry),
    "reconcile": Service("local upstream watermark dirty force retired", "Replica convergence. A retired record advances the watermark without adoption.", (
        ("ahead","Upstream exceeds watermark.","1 if upstream>watermark else 0","1 if upstream>=watermark else 0"),
        ("conflict","Dirty local version differs from an ahead upstream.","1 if dirty==1 and ahead==1 and upstream!=local else 0","1 if dirty==1 and ahead==1 else 0"),
        ("adopt","Never adopt on retirement. Otherwise require ahead, plus either force or no conflict.","1 if retired==0 and ahead==1 and (force==1 or conflict==0) else 0","1 if force==1 or (retired==0 and ahead==1 and conflict==0) else 0"),
        ("chosen","Retired yields -1, else upstream if adopting, else local.","-1 if retired==1 else upstream if adopt==1 else local","upstream if adopt==1 else local"),
        ("mark","Maximum of watermark and upstream when adopting or retired, otherwise watermark.","upstream if (adopt==1 or retired==1) and upstream>watermark else watermark","upstream if adopt==1 else watermark"),
        ("push","Still dirty without adoption or retirement, local at least mark plus {k}.","1 if dirty==1 and retired==0 and adopt==0 and local>=mark+{k} else 0","1 if dirty==1 and adopt==0 and local>mark+{k} else 0"),
    ),reconcile),
}
