"""Local, opt-in evidence exports. Never upload."""
from pathlib import Path
import json,sys,sqlite3,subprocess,platform,time,os
import engine as e

def git(*args):
    p=subprocess.run(['git',*args],capture_output=True,text=True)
    return p.stdout.strip() if not p.returncode else 'not available'

def main():
    cfg,snap,state=e.config(e.ROOT/'config.json')
    db=sqlite3.connect((state/'search.sqlite3').as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('BEGIN')
    if sys.argv[1]=='review':
        data=[]
        for r in db.execute("""SELECT q.*,r.detail FROM review_queue q LEFT JOIN reviews r USING(uid,hash)
         WHERE q.status!='rejected' ORDER BY q.ticket"""):
            obj=dict(r)
            obj['evidence']=json.loads(obj['evidence'])
            obj['detail']=json.loads(obj['detail'] or '{}')
            data.append(obj)
    elif sys.argv[1]=='diagnose':
        data=dict(version=(e.ROOT/'VERSION').read_text().strip(),commit=git('rev-parse','HEAD'),
            tracked_changes=git('diff','--stat','HEAD'),python=platform.python_version(),sqlite=sqlite3.sqlite_version,
            machine=platform.machine(),worker=e.sha(e.ROOT/'bin/worker'),
            runtime={k:cfg[k] for k in ('backend','batch','workers','max_steps','max_cells','validation_online')},
            snapshot=json.loads((snap/'manifest.json').read_text())['index_sha256'],
            counters=dict(db.execute('select * from counters')),epochs=list(map(dict,db.execute('select * from epochs'))),
            cursor=e.get_meta(db,'cursor'),review=dict(db.execute('select status,count(*) from review_queue group by status')))
        if '--source' in sys.argv:
            data['tracked_diff']=git('diff','HEAD')
    else:raise SystemExit('diagnose or review')
    path=state/(sys.argv[1]+'-'+str(time.time_ns())+'.json')
    with path.open('x') as f:
        os.fchmod(f.fileno(),0o600)
        json.dump(data,f,ensure_ascii=False,indent=2)
    print(path)
if __name__=='__main__': main()
