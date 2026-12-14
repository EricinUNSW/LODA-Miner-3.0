"""One stable checkout. Stage changes ahead of downtime, snapshot before activation."""
from contextlib import closing
from pathlib import Path
import fcntl,json,os,re,shutil,sqlite3,subprocess,sys,time,tempfile
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
B=ROOT/'backups'
B.mkdir(exist_ok=True)
LAST=B/'last'
MARK=B/'incomplete'
DB=ROOT/'run/search.sqlite3'

def run(*args,cwd=ROOT):
    subprocess.run(args,cwd=cwd,check=True)
def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()
def require(cond,msg):
    if not cond:raise SystemExit(msg)
def backup():
    dest=B/('release-'+str(time.time_ns()))
    dest.mkdir()
    (dest/'sha').write_text(git('rev-parse','HEAD'))
    shutil.copytree('bin',dest/'bin')
    shutil.copyfile('config.json',dest/'config.json')
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(dest/DB.name)) as dst:
        src.backup(dst)
        require(dst.execute('pragma quick_check').fetchone()[0]=='ok','Backup damaged')
    return dest

def restore(folder):
    run('./stop.sh')
    saved=backup() # retain any progress since last upgrade
    run('git','checkout','--detach',(folder/'sha').read_text())
    for ext in ('-wal','-shm'):
        side=Path(str(DB)+ext)
        if side.exists():side.rename(saved/('old'+ext))
    shutil.copyfile(folder/DB.name,saved/'restore.tmp')
    os.replace(saved/'restore.tmp',DB)
    shutil.copyfile(folder/'config.json','config.json')
    if Path('bin').exists():Path('bin').rename(saved/'old-bin')
    shutil.copytree(folder/'bin','bin')
    run('./start.sh')
    MARK.unlink(missing_ok=True)
    LAST.write_text(saved.name)

def activate(stage,rebuild,rev):
    run('./stop.sh')
    try:old=backup()
    except BaseException:
        run('./start.sh')
        raise
    MARK.write_text(old.name)
    try:
        run('git','checkout','--detach',rev)
        if rebuild:
            Path('bin').rename(old/'old-bin')
            shutil.copytree(stage/'bin','bin')
        run(sys.executable,'-c',"""import engine as e, migrate
cfg,snap,state=e.config(e.ROOT/'config.json')
db=e.disk_db(state)
with db:
    migrate.convert(db)
    e.init_session(db,snap,cfg)
""")
        run('./start.sh')
        with closing(sqlite3.connect(DB)) as db:
            def cursor():return int(db.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0])
            n=cursor()
            for _ in range(180):
                time.sleep(1)
                if cursor()>n:break
            else:raise RuntimeError('No checkpoint')
    except BaseException:
        restore(old)
        raise
    LAST.write_text(old.name)
    MARK.unlink()
    for d in sorted(B.glob('release-*'),reverse=True)[3:]:
        if re.fullmatch('release-[0-9]+',d.name) and (d/'sha').is_file() and not d.is_symlink():
            shutil.rmtree(d)
    print('Updated',rev)

def main():
    require(not git('status','--porcelain'),'保存本地改动后再升级')
    if sys.argv[1]=='rollback':
        restore(B/(MARK if MARK.exists() else LAST).read_text())
        return
    require(not MARK.exists(),'检测到中断，请执行 ./rollback.sh')
    run('git','fetch','origin','main')
    rev=sys.argv[2] if len(sys.argv)>2 else git('rev-parse','FETCH_HEAD')
    require(re.fullmatch('[a-f0-9]{40}',rev),'Invalid SHA')
    if rev==git('rev-parse','HEAD'):
        print('已是当前版本',rev)
        return
    run('git','merge-base','--is-ancestor','HEAD',rev)
    run('git','merge-base','--is-ancestor',rev,'FETCH_HEAD')
    changed=git('diff','--name-only','HEAD',rev).splitlines()
    rebuild=any(f.startswith('vendor/') or f.endswith(('.cpp','.h','.hpp')) or f=='install.sh' for f in changed)
    if all(f.endswith('.md') for f in changed):
        run('git','checkout','--detach',rev)
        return
    with tempfile.TemporaryDirectory(dir=B) as t:
        stage=Path(t)/'stage'
        run('git','worktree','add','--detach',stage,rev)
        try:
            shutil.copyfile(stage/'config.example.json',stage/'config.json')
            if rebuild:run('./install.sh',cwd=stage)
            else:shutil.copytree('bin',stage/'bin')
            run('./test.sh','--index',ROOT/'snapshot',cwd=stage)
            run(sys.executable,'migrate.py','--rehearse-db',DB,cwd=stage)
            activate(stage,rebuild,rev)
        finally:run('git','worktree','remove','--force',stage)

if __name__=='__main__':
    with open('.release.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
