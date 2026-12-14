"""Bounded native review and verified, reusable mutation templates."""
import re,time
from backend import Worker

SCHEMA="""
CREATE TABLE IF NOT EXISTS patterns(pattern TEXT, uid TEXT, PRIMARY KEY(pattern,uid));
CREATE TABLE IF NOT EXISTS transferred(uid TEXT,pattern TEXT,PRIMARY KEY(uid,pattern));
CREATE TABLE IF NOT EXISTS repairs(uid TEXT PRIMARY KEY,code TEXT,parent TEXT);
"""
class Deep:
    def __init__(self,cfg,snap):
        self.workers=[Worker(dict(cfg,max_steps=max(n,cfg['max_steps']),
                            timeout_seconds=max(t,cfg['timeout_seconds'])),snap)
                      for n,t in [(250000,4),(2000000,12)]]
        self.begin()
    def begin(self):
        self.deadline=time.monotonic()+90
        self.tier=0
    def evaluate(self,*args,**kwargs):
        for i in range(self.tier,2):
            if time.monotonic()>self.deadline:return 'timeout'
            self.tier=i
            result=self.workers[i].evaluate(*args,**kwargs)
            if result not in ('timeout','resource'):return result
        return result
    def __enter__(self):return self
    def __exit__(self,*exc):
        for w in self.workers:w.close()

def body(code):
    return [s for line in code.splitlines() if (s:=line.partition(';')[0].strip()) and not s.startswith('#')]

def clean(code):
    # Only prune dead writes of total arithmetic operations in direct straight-line code.
    lines=body(code)
    if not all(re.fullmatch(r'(mov|add|sub|mul|max|min|equ|neq|dir) \$[0-9]{1,2},\$?-?[0-9]{1,12}',s) for s in lines):
        return code
    live={'$0'}
    keep=[]
    for line in reversed(lines):
        op,rest=line.split()
        dst,src=rest.split(',')
        if dst not in live:continue
        if dst==src and op in ('mov','min','max'):continue
        if op=='mov':live.discard(dst)
        if src.startswith('$'):live.add(src)
        keep.append(line)
    return '\n'.join(reversed(keep))+'\n'

def transfer(code):
    lines=body(code)
    for j in range(1,len(lines)):
        m=re.fullmatch(r'mod (\$\d+),\$\d+',lines[j-1])
        if m and lines[j]=='neq '+m[1]+',0':
            return '\n'.join(lines[:j]+lines[j+1:])+'\n'

def learn(db,uid,code,parent):
    if parent and transfer(parent) and body(transfer(parent))==body(code):
        db.execute("INSERT OR IGNORE INTO patterns VALUES('mod-neq',?)",(uid,))

def propose(db,uid,code,n,v):
    if n>0 and v>0 and n%v==0 and body(clean(code))==['dir $0,2']:
        k=n//v
        if k>1 and k&(k-1)==0:
            db.execute('INSERT OR IGNORE INTO repairs VALUES(?,?,?)',(uid,f'mov $1,{k}\ngcd $1,$0\ndiv $0,$1\n',code))
