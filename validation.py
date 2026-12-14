"""Conservative second-stage finite validation; never represents a proof.
Only pinned OEIS b-files (or an explicitly marked test fixture) are trusted.
"""
import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from backend import Evaluation
import evolution
import adjudicate

VERSION = 'extended-finite-v3'
MAX_FILE = 16 * 2**20
MAX_INDEX = 10_000_000
MAX_QUEUE = 2048
MAX_HISTORY = 4096
SCHEMA = '''
CREATE TABLE IF NOT EXISTS review_queue(
 uid TEXT NOT NULL,hash TEXT NOT NULL,ticket INTEGER,category TEXT NOT NULL,
 length INTEGER NOT NULL,steps INTEGER NOT NULL,ns INTEGER NOT NULL,utc TEXT NOT NULL,
 code TEXT NOT NULL,evidence TEXT NOT NULL,status TEXT NOT NULL,reason TEXT NOT NULL,retry_after INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(uid,hash));
CREATE INDEX IF NOT EXISTS review_status ON review_queue(status,ticket);
CREATE TABLE IF NOT EXISTS quarantine(
 uid TEXT NOT NULL,hash TEXT NOT NULL,ticket INTEGER,category TEXT NOT NULL,
 length INTEGER NOT NULL,steps INTEGER NOT NULL,ns INTEGER NOT NULL,utc TEXT NOT NULL,
 code TEXT NOT NULL,evidence TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(uid,hash));
'''

class Unavailable(Exception):
    pass

class Rejected(Exception):
    pass


def informative_tail(values):
    # Evaluate the holdout itself, not the first outlier or prefix transition.
    if len(values) < 24:
        return False
    diffs = [b-a for a,b in zip(values,values[1:])]
    if len(set(diffs)) < 2 or sum(v != 0 for v in diffs) < 3:
        return False
    return not any(diffs[p:] == diffs[:-p] for p in range(1,9))


def preliminary(name, values, prefix):
    if re.search(r'\b(?:duplicate of|duplicate sequence|withdrawn|erroneous sequence)\b',name,re.I):
        return 'duplicate_or_withdrawn'
    tail = values[max(prefix,len(values)//2):]
    if not informative_tail(tail):
        return 'uninformative_holdout'
    return None


def git_blob(repo, rev, name, limit):
    if not re.fullmatch(r'[0-9a-f]{40}',rev or '') or not (repo/'.git').exists():
        raise Unavailable('pinned_source_unavailable')
    ref = rev + ':' + name
    try:
        size = int(subprocess.check_output(['git','-C',str(repo),'cat-file','-s',ref],stderr=subprocess.DEVNULL,timeout=8))
        if size > limit:
            raise Unavailable('pinned_blob_too_large')
        return subprocess.check_output(['git','-C',str(repo),'cat-file','blob',ref],stderr=subprocess.DEVNULL,timeout=8)
    except (subprocess.SubprocessError, ValueError, OSError) as e:
        raise Unavailable('pinned_blob_missing') from e


def source_bytes(snapshot, state, manifest, uid, online):
    if not re.fullmatch(r'A[0-9]{6,}',uid):
        raise Rejected('invalid_uid')
    repo = snapshot/'sources/oeis'
    rev = manifest.get('oeis_revision')
    # OEIS entry keywords, independent of the abbreviated index title.
    entry = git_blob(repo,rev,f'seq/{uid[:4]}/{uid}.seq',256*1024)
    for line in entry.decode('utf-8',errors='replace').splitlines():
        if line.startswith('%K '+uid+' ') and 'dead' in line.split(' ',2)[2].split(','):
            raise Rejected('dead_sequence')
    filename = 'b'+uid[1:]+'.txt'
    blob = git_blob(repo,rev,f'files/{uid[:4]}/{filename}',MAX_FILE)
    pointer = re.search(rb'^oid sha256:([0-9a-f]{64})\r?$',blob,re.M)
    if not pointer:
        if blob.startswith(b'version https://git-lfs.github.com/'):
            raise Unavailable('invalid_lfs_pointer')
        return blob, hashlib.sha256(blob).hexdigest(), 'pinned_git_blob'
    digest = pointer[1].decode()
    m = re.search(rb'^size ([0-9]+)\r?$',blob,re.M)
    if not m or not 0 < int(m[1]) <= MAX_FILE:
        raise Unavailable('bfile_size_limit')
    size = int(m[1])
    cache = state/'validation-cache'
    for path in (snapshot/'bfiles'/filename,cache/(digest+'.txt')):
        if path.is_file() and path.stat().st_size == size:
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() == digest:
                return raw,digest,'pinned_lfs_sha256'
    if not online:
        raise Unavailable('needs_pinned_bfile')
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        p = Path(tmp)/'download'
        try:
            subprocess.run(['curl','--fail','--silent','--show-error','--location','--max-time','20',
                            '--max-filesize',str(MAX_FILE),'--output',str(p),
                            f'https://oeis.org/{uid}/{filename}'],check=True,timeout=22)
            if p.stat().st_size != size:
                raise Unavailable('live_bfile_differs_from_pinned_snapshot')
            raw = p.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise Unavailable('live_bfile_differs_from_pinned_snapshot')
            p.replace(cache/(digest+'.txt'))
        except (subprocess.SubprocessError,OSError) as e:
            raise Unavailable('bfile_download_failed') from e
    paths = sorted(cache.glob('[0-9a-f]*.txt'),key=lambda p:p.stat().st_mtime)
    total = sum(p.stat().st_size for p in paths)
    for p in paths:
        if total <= 128*2**20:
            break
        total -= p.stat().st_size
        p.unlink()
    return raw,digest,'pinned_lfs_sha256'


def cases_from_bytes(raw,offset,original):
    # Keep at most 512 contiguous entries, plus deterministic sparse checkpoints
    # drawn from the full file. All indices must be supported by the worker.
    rows = []
    last = None
    try:
        for line in raw.splitlines():
            fields = line.partition(b'#')[0].split()
            if not fields:
                continue
            if len(fields)!=2 or len(fields[0])>16 or len(fields[1])>2048:
                raise Unavailable('unsupported_bfile_row')
            idx,val = map(int,fields)
            if last is not None and idx <= last:
                raise Unavailable('nonmonotone_bfile')
            last = idx
            if offset <= idx <= MAX_INDEX:
                rows.append((idx,val))
    except (UnicodeError,ValueError) as e:
        raise Unavailable('invalid_bfile') from e
    prefix = []
    for i,v in rows:
        if i != offset+len(prefix) or len(prefix)>=512:
            break
        prefix.append(v)
    if len(prefix)<len(original) or tuple(prefix[:len(original)]) != tuple(original):
        raise Unavailable('bfile_disagrees_with_index')
    extra = prefix[len(original):]
    if len(extra)<128:
        raise Unavailable('insufficient_independent_terms')
    if not informative_tail(extra):
        raise Rejected('uninformative_extended_holdout')
    # evenly sample across the remaining actual index range, not only nearby terms
    rest = [(i,v) for i,v in rows if i>=offset+len(prefix)]
    sparse = [rest[k] for k in sorted({j*(len(rest)-1)//23 for j in range(24)})] if rest else []
    return [[offset,list(map(str,prefix))]]+[[i,[str(v)]] for i,v in sparse]


def evaluate_cases(worker,code,cases):
    total, length = 0, None
    for offset, values in cases:
        # bounded calls; avoids one large slow evaluation monopolizing the worker
        for j in range(0,len(values),128):
            expected = tuple(map(int,values[j:j+128]))
            result = worker.evaluate(code,offset+j,len(expected),1,expected)
            if not isinstance(result,Evaluation) or result.values != expected:
                reason = result if isinstance(result,str) else 'mismatch'
                raise Rejected('native_'+reason)
            total += result.steps
            if length is not None and length != result.length:
                raise Rejected('native_length_changed')
            length = result.length
    return {'length':length,'steps':total}


def queue(db,record,changes):
    uid,digest=record[:2]
    if db.execute('SELECT 1 FROM review_queue WHERE uid=? AND hash=?',(uid,digest)).fetchone():
        changes['review_duplicate'] += 1
        return False
    if db.execute('SELECT 1 FROM quarantine WHERE uid=? AND hash=?',(uid,digest)).fetchone():
        changes['quarantined_duplicate'] += 1
        return False
    if db.execute("SELECT count(*) FROM review_queue WHERE status!='rejected'").fetchone()[0]>=32768:
        changes['review_capacity']+=1
        return False
    if db.execute("SELECT count(*) FROM review_queue WHERE status='pending'").fetchone()[0]>=MAX_QUEUE:
        changes['review_queue_full']+=1
        return False
    if db.execute("SELECT count(*) FROM review_queue WHERE uid=? AND status='pending'",(uid,)).fetchone()[0]>=4:
        changes['review_uid_full']+=1
        return False
    # Bound cold records separately. Never evict disputes or supported corrections.
    cold=db.execute("SELECT hash,length,steps FROM review_queue WHERE uid=? AND hash NOT IN (SELECT hash FROM curated) AND status IN ('needs_data','routine','limited') ORDER BY length,steps",(uid,)).fetchall()
    if len(cold)>=8:
        if (record[4],record[5]) >= tuple(cold[-1][1:]):
            changes['review_cold_limit']+=1
            return False
        for table in ('review_queue','reviews'):
            db.execute(f'DELETE FROM {table} WHERE uid=? AND hash=?',(uid,cold[-1][0]))
    db.execute('INSERT INTO review_queue VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(*record,'pending','',0))
    changes['review_queued']+=1
    return False  # not a verified result / no progression yet


class Verdict(Exception):
    pass

def validate_one(db,worker,snapshot,state,manifest,online=False,retry=False,exclude=()):
    # Offline missing data remains pending manual review; network failures can
    # retry in online mode after a one-hour cooldown, not in a tight loop.
    where="status='pending'"
    params=()
    if retry:
        where="status IN ('pending','needs_data','limited','routine','dispute')"
    elif online:
        where += " OR (status='needs_data' AND reason IN ('bfile_download_failed','needs_pinned_bfile') AND retry_after<=?)"
        params=(int(time.time()),)
    rows=db.execute(f"SELECT * FROM review_queue WHERE {where} ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,ticket",params)
    row = next((r for r in rows if (r['uid'],r['hash']) not in exclude),None)
    rows.close()  # Release the read snapshot before native work and concurrent commits.
    if row is None:
        return None
    key = row['uid'],row['hash']
    ev = json.loads(row['evidence'])
    detail={}
    if isinstance(worker,evolution.Deep):worker.begin()
    status,reason='rejected',''
    try:
        if ev['snapshot'] != manifest:
            raise Unavailable('snapshot_mismatch')
        original = tuple(map(int,ev['terms']))
        why = preliminary(ev['name'],original,ev['prefix'])
        if why:
            raise Rejected(why)
        uid=row['uid']
        if not re.fullmatch(r'A[0-9]{6,}',uid) or hashlib.sha256(row['code'].encode()).hexdigest()!=row['hash']:
            raise Verdict('conflict','invalid_record')
        entry=git_blob(snapshot/'sources/oeis',manifest.get('oeis_revision'),f'seq/{uid[:4]}/{uid}.seq',256*1024)
        try:
            raw,digest,source = source_bytes(snapshot,state,manifest,uid,online)
            cases = cases_from_bytes(raw,ev['offset'],original)
        except Unavailable as exc:
            detail['unavailable']=str(exc)
            outcome=adjudicate.inspect(db,worker,row,ev,entry,detail)
            if outcome: raise Verdict(*outcome)
            if detail.get('routine'): raise Verdict('routine','dead_write')
            raise
        ref=ev.get('reference')
        # Prior confirmed points also apply when a full b-file exists.
        for idx,truth,origin in db.execute("SELECT n,expected,source FROM witnesses WHERE uid=? ORDER BY n LIMIT 16",(uid,)):
            a=worker.evaluate(row['code'],idx,1)
            if not isinstance(a,Evaluation):raise Verdict('limited','candidate_'+str(a))
            if a.values[0]!=int(truth):
                detail.update(n=idx,candidate=str(a.values[0]),expected=truth,source=origin)
                raise Rejected('known_counterexample')
        # Keep actual witnesses, including mismatches shared by both programs.
        for off,values in cases:
            for pos in range(0,len(values),64):
                expected=tuple(map(int,values[pos:pos+64]))
                i=off+pos
                a=worker.evaluate(row['code'],i,len(expected))
                if not isinstance(a,Evaluation): raise Verdict('limited','candidate_'+str(a))
                b=worker.evaluate(ref['code'],i,len(expected)) if ref else None
                for j,v in enumerate(expected):
                    other=b.values[j] if isinstance(b,Evaluation) else None
                    if a.values[j]!=v or (other is not None and other!=v):
                        detail.update(n=i+j,expected=str(v),candidate=str(a.values[j]),reference=str(other),source=source+':'+digest)
                        if a.values[j]!=v: raise Rejected('native_mismatch')
                        raise Verdict('correction','reference_counterexample')
                if ref and not isinstance(b,Evaluation): raise Verdict('limited','reference_'+str(b))
        if ref and adjudicate.trivial(row['code'],ref['code']): raise Verdict('routine','dead_write')
        new = evaluate_cases(worker,row['code'],cases)
        baseline = None
        current = db.execute('SELECT * FROM results WHERE uid=? ORDER BY rowid DESC LIMIT 1',(row['uid'],)).fetchone()
        ref = ev.get('reference')
        if ref:
            try:
                reference_metrics = evaluate_cases(worker,ref['code'],cases)
            except Rejected as e:
                raise Rejected('reference_'+str(e)) from e
            baseline = reference_metrics
        if current:
            baseline = evaluate_cases(worker,current['code'],cases)
        category = 'improvement' if ref else ('local_improvement' if current else 'absent_from_snapshot')
        if baseline:
            if not ((new['length']<=baseline['length']-2 and new['steps']<=baseline['steps']) or
                    (baseline['steps']>0 and new['steps']*100<=85*baseline['steps'] and new['length']<=baseline['length'])):
                raise Rejected('no_extended_improvement')
        # retain original replay evidence; refresh previous pointer to the actual current baseline
        evolution.learn(db,uid,row['code'],(ref or {}).get('code'))
        if isinstance(worker,evolution.Deep):
            ev['limits'].update(max_steps=worker.workers[1].config['max_steps'],timeout_seconds=worker.workers[1].config['timeout_seconds'])
        ev['previous'] = current['code'] if current else None
        ev['previous_metrics'] = {k:current[k] for k in ('length','steps','ns')} if current else None
        ev['status'] = 'extended_finite_verified'
        ev['extended'] = {'policy':VERSION,'source':source,'sha256':digest,'cases':cases,
                          'count':sum(len(v) for _,v in cases),'metrics':new,'baseline':baseline}
        record = tuple(row[k] for k in ('uid','hash','ticket'))+(category,)+tuple(row[k] for k in ('length','steps','ns','utc','code'))+(json.dumps(ev,ensure_ascii=False),)
        cursor=int(db.execute("SELECT coalesce((SELECT value FROM meta WHERE key='cursor'),0)").fetchone()[0])
        db.execute("INSERT INTO rewards VALUES(?,96,?) ON CONFLICT(uid) DO UPDATE SET credit=96,last_ticket=excluded.last_ticket",(uid,cursor))
        db.execute("UPDATE tasks SET misses=0,due=? WHERE uid=? AND due<?",(cursor,uid,2**62))
        db.execute("INSERT INTO operators VALUES(?,0,1) ON CONFLICT(mode) DO UPDATE SET wins=wins+1",(ev.get('mode',-1),))
        db.execute('INSERT INTO results VALUES(?,?,?,?,?,?,?,?,?,?)',record)
        db.execute('DELETE FROM review_queue WHERE uid=? AND hash=?',key)
        db.execute('INSERT INTO counters VALUES(?,1) ON CONFLICT(kind) DO UPDATE SET n=n+1',(category,))
        status='verified'
    except Verdict as e:
        status,reason=e.args
    except (ValueError, ArithmeticError) as e:
        status,reason='conflict',type(e).__name__
    except Unavailable as e:
        status,reason='needs_data',str(e)
    except Rejected as e:
        status,reason='rejected',str(e)
    if reason.startswith(('native_','reference_native_')) and not reason.endswith('mismatch'):
        status='limited'
    if isinstance(worker,evolution.Deep):detail['tier']=worker.tier+2
    if detail.get('expected') is not None:
        if status=="rejected":evolution.propose(db,uid,row['code'],detail['n'],int(detail['expected']))
        db.execute("INSERT OR IGNORE INTO witnesses VALUES(?,?,?,?)",(key[0],detail['n'],detail['expected'],detail['source']))
    db.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?,?,?,?)',(*key,status,reason,json.dumps(detail),int(time.time())))
    if status!='verified':
        db.execute('UPDATE review_queue SET status=?,reason=?,retry_after=? WHERE uid=? AND hash=?',(status,reason,int(time.time())+3600 if status=='needs_data' else 0,*key))
    db.execute('INSERT INTO counters VALUES(?,1) ON CONFLICT(kind) DO UPDATE SET n=n+1',('review_'+status,))
    db.execute("DELETE FROM review_queue WHERE rowid IN (SELECT rowid FROM review_queue WHERE status='rejected' ORDER BY ticket DESC LIMIT -1 OFFSET ?)",(MAX_HISTORY,))
    db.execute("DELETE FROM reviews WHERE status='rejected' AND NOT EXISTS (SELECT 1 FROM review_queue q WHERE q.uid=reviews.uid AND q.hash=reviews.hash)")
    return key,status,reason
