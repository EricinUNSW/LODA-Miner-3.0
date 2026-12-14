"""Read only ASM blobs. Never execute repository scripts or accept remote verdicts."""
import fcntl,hashlib,json,math,re,sqlite3,subprocess,sys
from pathlib import Path
import engine,evolution
from backend import ROOT,Evaluation
def fact(n):
 d=2
 while d*d<=n:
  while n%d==0:yield d;n//=d
  d+=1
 if n>1:yield n
def prime(n):return n>1 and next(fact(n))==n
def cot(n):
 a=n
 for p in set(fact(n)):a-=a//p
 d=n-a
 return d>0 and d&(d-1)==0
P=[i for i in range(2,12000) if prime(i)]
def truth(i,n):
 f=list(fact(n)) if n else []
 if i==24:return math.prod(f)//math.prod(set(f))//(2**max(0,f.count(2)-1))
 if i==29:return math.prod((P.index(p)+1)**(f.count(p)-1) for p in set(f))
 if i==18:return int(sum(n//p for p in f)%3==0)
 if i==2:return sum(int(str(k)[::-1]) for k in range(1,n+1) if n%k==0)
 if i==7:return n//math.gcd(n,256)

SIZES=[(7,'A276234',1024),(24,'A336651',4096),(29,'A290106',1024),
       (18,'A359430',512),(2,'A069192',256),(25,'A032665',256),(30,'A053577',256)]
URL='https://github.com/EricinUNSW/loda-miner-findings.git'

def sync(cache,db,snap,cfg,online=True):
    cache.mkdir(exist_ok=True)
    def git(*cmd):
        return subprocess.check_output(['git','-C',cache,*cmd],timeout=120)
    if online:
        if not (cache/'HEAD').exists():git('init','--bare','-q')
        git('fetch','--depth=1',URL,'refs/heads/main')
    rev=git('rev-parse','FETCH_HEAD').decode().strip()
    files=set(git('ls-tree','-r','--name-only',rev,'programs').decode().splitlines())
    saved=[]
    with evolution.Deep(cfg,snap) as w, engine.corpus_db(snap) as data:
        for i,uid,size in SIZES:
            row=data.execute('select * from data where uid=?',(uid,)).fetchone()
            if not row:continue
            off=0 if i==18 else 1
            vals=([k for k in range(1,5000) if (prime(int('2'+str(k))) if i==25 else cot(k))][:size]
                  if i in (25,30) else [truth(i,n) for n in range(off,off+size)])
            base=engine.terms(row)
            if row['off']!=off or tuple(vals[:len(base)])!=base:raise ValueError(uid+' index conflict')
            for label in ('miner','review'):
                path=f'programs/{label}/{uid}.asm'
                if path not in files:continue
                ref=rev+':'+path
                if int(git('cat-file','-s',ref))>16000:raise ValueError(path)
                raw=git('cat-file','blob',ref)
                code='\n'.join(x.rstrip() for x in raw.decode().splitlines() if not x.startswith(';'))+'\n'
                if any(not re.fullmatch(r'(?:#offset 1|[a-z]{3}(?: +\$\d{1,2}(?:,\$?-?\d{1,12})?)?)',s.strip()) for s in code.splitlines()):
                    raise ValueError(path)
                if code.startswith('#offset 1')!=bool(off):raise ValueError(path)
                digest=engine.h(code)
                w.begin()
                score=w.evaluate(code,off,64)
                for j in range(0,size,32):
                    out=w.evaluate(code,off+j,32)
                    if not isinstance(out,Evaluation) or out.values!=tuple(vals[j:j+32]):
                        raise ValueError((path,j+off,'independent check failed'))
                if not isinstance(score,Evaluation):raise ValueError(path)
                record=dict(uid=uid,hash=digest,length=score.length,steps=score.steps,code=code,
                    utc=rev[:12],origin=path,blob_sha256=hashlib.sha256(raw).hexdigest(),revision=rev,
                    evidence=json.dumps(dict(name=row['name'],offset=off,reference=None)))
                note=('矿机' if label=='miner' else '审核改写')+f' · 独立对照 {size} 项 · 有限验证'
                saved.append((uid,digest,json.dumps(record),note))
                print(uid,label,size,score.steps,flush=True)
    with db:
        db.executemany('INSERT OR REPLACE INTO curated VALUES(?,?,?,?)',saved)
        for uid,digest,record,note in saved:
            row=db.execute('select code from audit where uid=?',(uid,)).fetchone()
            if row:evolution.learn(db,uid,json.loads(record)['code'],row[0])
    return len(saved)
if __name__=='__main__':
    cfg,snap,state=engine.config(ROOT/'config.json')
    lock=open(ROOT/'.release.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    db=engine.disk_db(state)
    print('Verified files',sync(state/'findings.git',db,snap,cfg,'--cached' not in sys.argv))
    engine.report(db,state)
