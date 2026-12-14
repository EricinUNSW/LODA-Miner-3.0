"""Reversible one-time relocation. Rename only recognized, idle sibling installations."""
import os,json,re,sys,fcntl,sqlite3
from contextlib import ExitStack
from pathlib import Path
from backend import ROOT
from migrate import acquire, require

archive=ROOT/'backups/legacy'
plan=archive/'move.json'
target=ROOT/'snapshot'
config=ROOT/'config.json'

def recognized(d):
    return (d!=ROOT and d.is_dir() and not d.is_symlink()
        and re.fullmatch(r'LODA-Miner-(?:2\.0|3\.0(?:-[a-f0-9]{12})*)',d.name)
        and all((d/f).is_file() for f in ['engine.py','worker.cpp','config.json','stop.sh','corpus.py','backend.py'])
        and 'eval/interpreter.hpp' in (d/'worker.cpp').read_text())

def info(d):
    cfg=json.loads((d/'config.json').read_text())
    require(cfg['state_dir']=='run' and not (d/'run').is_symlink(),str(d)+' nonstandard state')
    db=d/'run/search.sqlite3'
    n=0
    if db.exists():
        con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
        n=int(con.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0])
        con.close()
    return n

def restore():
    p=json.loads(plan.read_text())
    for name in p['names']:
        src=archive/name
        dst=ROOT.parent/name
        if src.exists():
            require(not os.path.lexists(dst),'restore destination exists: '+name)
            src.rename(dst)
    orig=Path(p['snap'])
    if target.is_dir() and not target.is_symlink() and orig!=target:
        require(not os.path.lexists(orig),'snapshot destination exists')
        target.rename(orig)
    if not os.path.lexists(target):target.symlink_to(orig,target_is_directory=True)
    config.write_text(p['config'])
    plan.rename(archive/'restored.json')

def move(old):
    dirs=[d for d in ROOT.parent.iterdir() if recognized(d)]
    require(old in dirs,'Expected a matching sibling LODA-Miner-3.0 release')
    require(target.is_symlink() and target.is_dir(),'Expected migrated snapshot link')
    snap=target.resolve()
    require(snap.parent in dirs and snap.name=='snapshot','Only a sibling miner snapshot can be relocated')
    require(not any(x.is_symlink() for x in (snap/'sources/oeis',snap/'oeis',snap/'index.sqlite3')),'external snapshot link')
    require(not archive.exists(),'Legacy backup already exists')
    with ExitStack() as stack:
        for d in sorted(dirs):
            if (d/'run').exists():
                for name in ['control.lock','worker.lock','review.lock']:
                    acquire(stack,d/'run'/name)
            require(info(d)<=info(ROOT),str(d)+' has a newer checkpoint')
            require(d.stat().st_dev==ROOT.stat().st_dev,'different filesystem')
        archive.mkdir(parents=True)
        p=dict(names=[d.name for d in dirs],snap=str(snap),config=config.read_text())
        plan.write_text(json.dumps(p,indent=2))
        target.unlink()
        snap.rename(target)
        cfg=json.loads(p['config'])
        cfg['snapshot']='snapshot'
        config.write_text(json.dumps(cfg,indent=2)+'\n')
        for d in dirs:
            d.rename(archive/d.name)
            print('Archived',d.name)
        print('Active snapshot',target)

if __name__=='__main__':
    if sys.argv[1]=='restore':restore()
    else:move(Path(sys.argv[1]).resolve())
