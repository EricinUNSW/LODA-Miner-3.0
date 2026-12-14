"""Copy a stopped release into a fresh 3.0 state. No in-place migrations."""
import argparse, fcntl, json, os, sqlite3, tempfile, shutil, subprocess
from contextlib import ExitStack,closing
from pathlib import Path
import engine as e

TABLES='counters seen audit tasks population results legacy review_queue quarantine'.split()
def require(ok,msg):
    if not ok: raise ValueError(msg)

def acquire(stack,path):
    handle=stack.enter_context(path.open('a'))
    fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)

def check(db):
    require(db.execute('PRAGMA quick_check').fetchall()[0][0]=='ok','SQLite check failed')
    count={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in TABLES}
    cursor=int(e.get_meta(db,'cursor',0))
    require(cursor==db.execute("SELECT coalesce((SELECT n FROM counters WHERE kind='tickets'),0)").fetchone()[0],'ticket counter mismatch')
    require(count['seen']==int(e.get_meta(db,'seen_count',0)),'dedup counter mismatch')
    return cursor,count

def convert(db):
    cursor,counts=check(db)
    old=e.get_meta(db,'identity')
    require(old and len(old)==64,'missing source identity')
    db.executescript(e.adjudicate.SCHEMA+e.evolution.SCHEMA+e.collection.SCHEMA)
    if not e.get_meta(db,"deep32"):
        db.execute("UPDATE review_queue SET status='pending' WHERE status='limited' AND (reason LIKE '%resource' OR reason LIKE '%timeout' OR uid='A276234')")
        e.put_meta(db,"deep32",1)
    if not db.execute('SELECT 1 FROM epochs').fetchone():
        db.execute("INSERT INTO epochs VALUES(1,0,?,'2.0')",(old,))
        db.execute("""UPDATE review_queue SET status='pending',reason='',retry_after=0
            WHERE status='needs_data' OR (status='rejected' AND
            (reason LIKE 'reference_%' OR reason IN ('native_error','native_resource','native_timeout')))""")
        db.execute("""INSERT INTO rewards SELECT uid,48,? FROM results GROUP BY uid""",(cursor,))
    db.execute("DELETE FROM meta WHERE key='identity'")
    require(check(db)==(cursor,counts),'migration count mismatch')
    return cursor,counts

def copy(src,tmp,manifest=None,cfg=None,snap=None):
    with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)) as old,closing(sqlite3.connect(tmp)) as db:
        old.backup(db,pages=1024)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA journal_mode=DELETE')
        with db:
            cursor,counts=convert(db)
            if manifest:
                for t in ('results','review_queue'):
                    for row in db.execute('SELECT evidence,code,hash FROM '+t):
                        require(json.loads(row['evidence'])['snapshot']==manifest,'snapshot mismatch in '+t)
                        require(e.h(row['code'])==row['hash'],'code digest mismatch')
                e.init_session(db,snap,cfg)
        require(check(db)==(cursor,counts),'copy verification failed')
        print('Verified checkpoint',cursor,counts)
        return cursor

def migrate(root):
    cfg,snap,state=e.config((root/'config.json').resolve())
    dst=e.ROOT/'run'
    require(state!=dst and not dst.exists(),'Target run exists or overlaps. Use a new checkout.')
    require((state/'search.sqlite3').is_file(),'Missing source database')
    manifest=json.loads((snap/'manifest.json').read_text())
    require((snap/'OEIS-PROGRAMS-REV').read_text().strip()==manifest['program_revision'],'program revision mismatch')
    require((snap/'sources/oeis/.git').exists(),'missing pinned OEIS repository')
    subprocess.run(['git','-C',str(snap/'sources/oeis'),'cat-file','-e',manifest['oeis_revision']+'^{commit}'],check=True)
    with ExitStack() as stack:
        for name in ['control.lock','worker.lock','review.lock']:
            if name!='review.lock' or (state/name).exists():acquire(stack,state/name)
        with tempfile.TemporaryDirectory(dir=e.ROOT) as folder:
            tmp=Path(folder)
            new=tmp/'run'
            new.mkdir()
            next_cfg=json.loads((e.ROOT/'config.example.json').read_text())
            for k in ('seed','batch','audit_per_batch','max_steps','max_cells','max_address_mib','timeout_seconds','prefix','min_holdout','max_terms','dedup_limit'):
                next_cfg[k]=cfg[k]
            if (root/'VERSION').is_file():
                for key in next_cfg:
                    if key not in ('state_dir','snapshot') and key in cfg: next_cfg[key]=cfg[key]
            next_cfg['snapshot']=str(snap)
            if (e.ROOT/'snapshot').exists():require((e.ROOT/'snapshot').resolve()==snap,'different snapshot exists')
            copy(state/'search.sqlite3',new/'search.sqlite3',manifest,next_cfg,snap)
            if (state/'validation-cache').is_dir():
                cache=new/'validation-cache'
                cache.mkdir()
                for f in (state/'validation-cache').glob('*.txt'):
                    if not f.is_symlink() and f.stat().st_size<=16*2**20 and e.sha(f)==f.stem:shutil.copyfile(f,cache/f.name)
            if not (e.ROOT/'snapshot').exists(): (e.ROOT/'snapshot').symlink_to(snap,target_is_directory=True)
            (tmp/'config.json').write_text(json.dumps(next_cfg,indent=2)+'\n')
            if (e.ROOT/'config.json').exists():
                require(not (e.ROOT/'config.before.json').exists(),'configuration backup already exists')
                shutil.copyfile(e.ROOT/'config.json',e.ROOT/'config.before.json')
            os.replace(tmp/'config.json',e.ROOT/'config.json')
            new.rename(dst)
    print('Migration complete. Source retained.', next_cfg['backend'], 'online=',next_cfg['validation_online'])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('--rehearse-db',action='store_true')
    args=p.parse_args()
    if args.rehearse_db:
        with tempfile.TemporaryDirectory() as t:copy(args.source,Path(t)/'db')
    else:
        try:migrate(args.source.resolve())
        except BlockingIOError:raise SystemExit('Source busy. Stop the old release first.')
