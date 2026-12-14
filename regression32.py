"""No network, no user database."""
import sqlite3,tempfile
from pathlib import Path
import engine,evolution as ev

def main():
    db=sqlite3.connect(':memory:')
    engine.init_state(db)
    ref='lpb $0\nmov $4,$0\nmod $4,$2\nneq $4,0\nsub $0,$4\nlpe'
    ev.learn(db,'A999999',ref.replace('neq $4,0\n',''),ref)
    assert db.execute('select count(*) from patterns').fetchone()[0]==1
    dirty='mov $2,1\ndir $0,2\nmov $4,$0\nmul $4,8'
    assert ev.clean(dirty)=='dir $0,2\n'
    assert ev.clean(ref)==ref
    ev.propose(db,'A276234',dirty,512,2)
    repaired=db.execute('select code from repairs').fetchone()[0]
    cfg,_,_=engine.config(engine.ROOT/'config.example.json')
    with tempfile.TemporaryDirectory() as t,ev.Deep(cfg,Path(t)) as w:
        assert w.evaluate(repaired,512,1).values==(2,)
        w.begin()
        out=w.evaluate('lpb $0\nsub $0,1\nlpe\n',150000,1)
        assert w.tier==1 and out.values==(0,),out
    print('PASS deep retry, dead writes, transfer template and witness-based repair')
if __name__=='__main__':main()
