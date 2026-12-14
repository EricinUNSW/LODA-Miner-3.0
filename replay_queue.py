"""Replay a private review export in an ephemeral database, never promote to production."""
from pathlib import Path
import json,tempfile,argparse
import engine,validation
from backend import Pool

def replay(path,snap):
    cfg=json.loads((engine.ROOT/'config.example.json').read_text())
    manifest=json.loads((snap/'manifest.json').read_text())
    with tempfile.TemporaryDirectory() as tmp, Pool(dict(cfg,workers=1),snap) as pool:
        state=Path(tmp)
        db=engine.disk_db(state)
        engine.init_state(db)
        for row in json.loads(path.read_text()):
            ev=row['evidence']
            old=ev['snapshot']
            if any(old[k]!=manifest[k] for k in ('oeis_revision','program_revision')):
                raise ValueError('Source revisions differ')
            with engine.corpus_db(snap) as data:
                base=data.execute('SELECT * FROM data WHERE uid=?',(row['uid'],)).fetchone()
                if engine.terms(base)!=tuple(map(int,ev['terms'])) or base['off']!=ev['offset']:
                    raise ValueError('indexed inputs differ')
            ev['snapshot']=manifest
            row.update(evidence=json.dumps(ev),status='pending',reason='',retry_after=0)
            with db:
                db.execute('INSERT INTO review_queue VALUES(:uid,:hash,:ticket,:category,:length,:steps,:ns,:utc,:code,:evidence,:status,:reason,:retry_after)',row)
                key,status,reason=validation.validate_one(db,pool.workers[0],snap,state,manifest)
                detail=json.loads(db.execute('SELECT detail FROM reviews WHERE uid=? AND hash=?',key).fetchone()[0])
                print(key[0],status,reason,detail.get('n'),detail.get('extra_checked'),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path)
    p.add_argument('--snapshot',type=Path,default=Path('snapshot'))
    a=p.parse_args()
    replay(a.file,a.snapshot.resolve())
