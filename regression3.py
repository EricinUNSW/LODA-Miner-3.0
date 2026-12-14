"""Additional offline regression tests for the 3.0 decision paths."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sqlite3
from backend import Pool,ROOT
import engine,adjudicate as a,validation as v,migrate
from validation_test import regression

def main():
    regression()
    assert a.definition('A025483',0,65)[64]==19
    assert a.definition('A025484',0,126)[125]==29
    assert a.definition('A117707',0,65)[64]==11
    assert a.definition('A077806',1,81)[80]==336667
    assert a.definition('A275535',1,512)[-1]==1536
    assert a.definition('A092560',0,105)[104]==5
    assert a.definition('A365164',1,1000)[455:458]==[7,8,8]
    assert a.trivial('add $0,1','mov $1,$0\nadd $0,1')
    assert not a.trivial('add $0,1','mul $0,2\nadd $0,1')
    cfg=json.loads((ROOT/'config.example.json').read_text())
    with TemporaryDirectory() as folder, Pool(cfg,Path(folder)) as pool:
        db=sqlite3.connect(':memory:')
        db.executescript(engine.SCHEMA+v.SCHEMA+a.SCHEMA)
        w=pool.workers[0]
        row=dict(uid='A999991',code='mod $0,64')
        ev=dict(offset=0,terms=list(range(64)),reference={'code':'mov $0,$0'})
        entry=('%S A999991 '+','.join(map(str,range(65)))).encode()
        d={}
        assert a.inspect(db,w,row,ev,entry,d)[0]=='rejected' and d['n']==64
        assert a.inspect(db,w,row,ev,b'',{})[0]=='dispute'
        row['code'],ev['reference']['code']=ev['reference']['code'],row['code']
        assert a.inspect(db,w,row,ev,entry,{})[0]=='correction'
        assert a.inspect(db,w,row,ev,b'%S A999991 4,5',{})[0]=='conflict'
        db.execute("INSERT INTO witnesses VALUES('A999991',64,'64','fixture')")
        assert a.inspect(db,w,row,ev,b'',{})[0]=='correction'
        db.execute("INSERT INTO meta VALUES('cursor','12')")
        try:migrate.check(db)
        except ValueError:pass
        else: raise AssertionError('broken checkpoint accepted')
    print('PASS definitions / raw OEIS tail / dispute / correction / witness / broken checkpoint refusal')
if __name__=='__main__':main()
