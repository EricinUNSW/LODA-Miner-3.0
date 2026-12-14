"""Offline sources and stress probes. A reference never supplies ground truth."""
from decimal import Decimal, localcontext, ROUND_CEILING
from math import isqrt
import json, re
from backend import Evaluation

SCHEMA = """
CREATE TABLE IF NOT EXISTS witnesses(uid TEXT, n INTEGER, expected TEXT, source TEXT, PRIMARY KEY(uid,n));
CREATE TABLE IF NOT EXISTS reviews(uid TEXT, hash TEXT, status TEXT, reason TEXT, detail TEXT,
 updated INTEGER, PRIMARY KEY(uid,hash));
CREATE TABLE IF NOT EXISTS rewards(uid TEXT PRIMARY KEY,credit INTEGER,last_ticket INTEGER);
CREATE TABLE IF NOT EXISTS operators(mode INTEGER PRIMARY KEY, trials INTEGER, wins INTEGER);
CREATE TABLE IF NOT EXISTS epochs(id INTEGER PRIMARY KEY,first_ticket INTEGER,identity TEXT,version TEXT);
"""

def greatest_factor(x):
    p, best = 2, 1
    while p*p <= x:
        while x%p == 0:
            best, x = p, x//p
        p += 1
    return max(x,best)

def root_digits(f, size):
    scale = 10**size
    lo, hi = 0, scale
    while hi-lo>1:
        m=(lo+hi)//2
        if f(m,scale)<0:
            lo=m
        else:
            hi=m
    return list(map(int,str(lo).zfill(size)))

def definition(uid,off,size):
    if uid=="A276234" and off==1 and 0<size<=1024:
        from math import gcd
        return [n//gcd(n,256) for n in range(1,size+1)]
    # Local, independently implemented definitions. No candidate hashes or answer tables.
    if off not in (0,1) or size>1024:
        return []
    if uid in ('A025483','A025484'):
        k=4 if uid=='A025483' else 5
        a=[0]
        for i in range(1,size):
            a.append(a[i//k]//k if i%k==0 and a[i//k]%k==0 else a[-1]+1)
        return a
    if uid=='A117707':
        freq=[0]*10
        a=[]
        for _ in range(size):
            a.append(max(freq))
            for d in set(str(a[-1])):
                freq[int(d)]+=1
        return a
    if uid=='A106487':
        a=[1]
        for i in range(1,size):
            a.append(sum(a[j//2] for j in range(i.bit_length()) if i>>j&1))
        return a
    if uid=='A365164':
        k=64*10**(2*size-2)
        return list(map(int,str(isqrt(2*k-isqrt(2*k*k)-1))))
    if uid=='A316163':
        return root_digits(lambda m,s:2*m**3+3*m*m*s-2*m*s*s-2*s**3,size)
    if uid=='A357106':
        return root_digits(lambda m,s:2*m**3+m*m*s-2*s**3,size)
    if uid in ('A092560','A394996','A004236'):
        def compute(prec):
            with localcontext() as c:
                c.prec=prec
                if uid=='A004236':
                    return [int((10*Decimal(i).ln()).to_integral_value(rounding=ROUND_CEILING))
                            for i in range(1,min(193,size+1))]
                x=(Decimal(-5)/(6 if uid=='A394996' else 1)).exp()
                return list(map(int,format(x,'f').split('.')[1][:size]))
        a=compute(size+30 if uid!='A004236' else 42)
        return a if a==compute(size+60 if uid!='A004236' else 76) else []
    if uid=='A077806':
        return [greatest_factor(int(format(i,'b'))) for i in range(1,min(257,size+1))]
    fn={'A275535':lambda n:n if n&(n-1) else 3*n,
        'A105340':lambda n:n*(n+1)//2%2048,
        'A133879':lambda n:(n//9+1)%9, 'A133880':lambda n:(n//10+1)%10,
        'A087058':lambda n:(isqrt(2*n*n)+1)**2,
        'A131470':lambda n:n//n.bit_count()+1,
        'A186646':lambda n:n//2 if n%4==0 else n,
        'A342281':lambda n:isqrt(2*(2*n+1)**2),
        'A134990':lambda n:n+7 if n%2 else 17-n}.get(uid)
    return [fn(i) for i in range(off,off+size)] if fn else []

def trivial(code,ref):
    def body(c):
        return [x for line in c.splitlines() if (x:=line.split(';')[0].strip()) and not x.startswith('#')]
    a,b=body(code),body(ref)
    if len(b)!=len(a)+1 or any(re.search(r'\$\$|^(lpb|lpe|rol|ror|clr|sor|prg)',x) for x in b):
        return False
    for i,x in enumerate(b):
        if a!=b[:i]+b[i+1:]: continue
        m=re.fullmatch(r'(mov|sub|add) (\$\d+),(-?\d+|\$\d+)',x)
        if not m: continue
        dest=m[2]
        for op in b[i+1:]:
            if dest not in re.findall(r'\$\d+',op): continue
            return op.startswith('mov '+dest+',') and op.split(',')[1]!=dest
        return dest!='$0'
    return False

def probes(code,start):
    pts=[]
    for x in re.findall(r',\s*(-?\d{1,6})\b',code):
        k=abs(int(x))
        for v in (k*2,k,k*k):
            pts.extend((v,v-1,v+1))
    pts.extend([start,81,100,125,128,255,256,257,511,512,513,1024])
    return list(dict.fromkeys(n for n in pts if start<=n<=4096))[:16]

def inspect(db,w,row,ev,entry,detail):
    uid,off,code=row['uid'],ev['offset'],row['code']
    prefix=list(map(int,ev['terms']))
    ref=(ev.get('reference') or {}).get('code')
    start=off+len(prefix)
    listed=[]
    for line in entry.decode(errors='replace').splitlines():
        if line.startswith(('%S '+uid+' ','%T '+uid+' ','%U '+uid+' ')):
            listed.extend(int(x) for x in line.split(' ',2)[2].strip(', ').split(',') if x)
    if listed[:len(prefix)]!=prefix[:len(listed)]:
        return 'conflict','entry_prefix_conflict'
    expected={i:(int(v),src) for i,v,src in db.execute('SELECT n,expected,source FROM witnesses WHERE uid=?',(uid,))}
    for vals,source in [(listed,'pinned_seq'),(definition(uid,off,640),'definition-v1')]:
        if not vals: continue
        if vals[:len(prefix)]!=prefix[:len(vals)]:
            return 'conflict',source+'_prefix_conflict'
        for i,v in enumerate(vals,off):
            if i in expected and expected[i][0]!=v: return 'conflict','sources_disagree'
            expected.setdefault(i,(v,source))
    detail['extra_checked']=0
    detail['routine']=bool(ref and trivial(code,ref))
    def check(i,n):
        a=w.evaluate(code,i,n)
        b=w.evaluate(ref,i,n) if ref else None
        if not isinstance(a,Evaluation) or (ref and not isinstance(b,Evaluation)):
            if n>1:
                for j in range(i,i+n):
                    outcome=check(j,1)
                    if outcome:return outcome
                return
            detail.update(n=i,candidate=str(a)[:120],reference=str(b)[:120])
            return 'limited',('candidate_'+str(a) if not isinstance(a,Evaluation) else 'reference_'+str(b))
        for j,v in enumerate(a.values,i):
            other=b.values[j-i] if b else None
            val,src=expected.get(j,(None,None))
            detail['extra_checked']+=int(j>=start and (val is not None or other is not None))
            if (val is not None and v!=val) or (other is not None and v!=other):
                detail.update(n=j,candidate=str(v),reference=str(other),expected=None if val is None else str(val),source=src)
                if val is None: return 'dispute','reference_disagrees'
                if v==val:return 'correction','reference_counterexample'
                return 'rejected','both_wrong' if other is not None and other!=val else 'counterexample'
    for i, in db.execute('SELECT n FROM witnesses WHERE uid=? ORDER BY n LIMIT 16',(uid,)):
        outcome=check(i,1)
        if outcome:return outcome
    stop=start+256 if ref or len(expected)>len(prefix) else start
    for i in range(start,stop,32):
        outcome=check(i,32)
        if outcome:return outcome
    if ref:
        for i in probes(code,stop):
            outcome=check(i,1)
            if outcome:return outcome
    return None
