"""Recheck historical claims without rewriting search records."""
import json, sqlite3, hashlib
from backend import Worker, Evaluation
from adjudicate import definition, trivial
import validation

PICKS={
 'A077806':('dc587fbb711efaf3411bc73f095c4f2f0af3809d0d88b702509c687673ea2a78',81,
 '参考纠错 · 最大质因数','按大小枚举二进制数字串，按十进制读取后顺序不变。81 对应 1010001 = 3 × 336667，最大质因数是 336667。固定参考多做一次变换而得到 13。公式依赖两个子程序正确。'),
 'A365164':('f12bce0cafdbcb5e838e4ce3e67ebec445a29966b6e9cc5fdaeb1fed96780914',457,
 '迭代优化 · 正八边形周长','从 4(n+11) 减到 4n，每位节约 44 轮。用整数平方根计算 8√(2−√2) 的前 457 位对照。更大输入可能溢出，未证明全域精度。')
}
SCHEMA="""
CREATE TABLE IF NOT EXISTS grading(uid TEXT,hash TEXT,note TEXT,PRIMARY KEY(uid,hash));
CREATE TABLE IF NOT EXISTS curated(uid TEXT,hash TEXT,record TEXT,note TEXT,PRIMARY KEY(uid,hash));
"""
def assess(w,r):
    ev=json.loads(r['evidence'])
    ex=ev['extended']
    try:
        metrics=validation.evaluate_cases(w,r['code'],ex['cases'])
        if metrics!=ex['metrics']:return '待核 · 执行指标变化'
    except validation.Rejected as err:return '待核 · '+str(err)
    return '历史重放通过'

def pick(w,r):
    uid=r['uid']
    digest,n,title,note=PICKS[uid]
    if digest!=hashlib.sha256(r['code'].encode()).hexdigest():return None
    truth=definition(uid,1,n)
    for i in range(0,n,4):
        expected=tuple(truth[i:i+4])
        result=w.evaluate(r['code'],i+1,len(expected))
        if not isinstance(result,Evaluation) or result.values!=expected:
            return None
    return f'{title} · 原生对照 1–{n} 通过。{note}'

def audit(db,cfg,snap):
    db.executescript(SCHEMA)
    db.row_factory=sqlite3.Row
    w=Worker(cfg,snap)
    try:
        with db:
            for r in db.execute('SELECT * FROM results'):
                note=assess(w,r)
                db.execute('INSERT OR REPLACE INTO grading VALUES(?,?,?)',(r['uid'],r['hash'],note))
                print(r['uid'],note,flush=True)
            for uid,(digest,*_) in PICKS.items():
                r=db.execute("SELECT * FROM review_queue WHERE uid=? AND hash=? AND status IN ('limited','correction','needs_data')",(uid,digest)).fetchone()
                if r:
                    note=pick(w,r)
                    print(uid,note or '独立复核未完成，保留原分类',flush=True)
                    if note:
                        db.execute('INSERT OR REPLACE INTO curated VALUES(?,?,?,?)',(uid,digest,json.dumps(dict(r)),note))
    finally:w.close()

if __name__=='__main__':
    import engine,fcntl
    cfg,snap,state=engine.config(engine.ROOT/'config.json')
    with (state/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        db=engine.disk_db(state)
        audit(db,cfg,snap)
        engine.report(db,state)
