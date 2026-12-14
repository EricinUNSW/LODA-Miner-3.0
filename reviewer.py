"""Single writer for review decisions. A crash leaves the request pending."""
import fcntl, os, sys, time
from pathlib import Path
from evolution import Deep
import validation, engine

def main():
    cfg,snap,state=engine.config(Path(sys.argv[1]))
    parent=int(sys.argv[2])
    with (state/'review.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return
        db=engine.disk_db(state)
        with db:
            manifest=engine.init_session(db,snap,cfg)
        online=cfg.get('validation_online',False)
        with Deep(cfg,snap) as deep:
            while os.getppid()==parent and not (state/'stop').exists():
                with db:
                    outcome=validation.validate_one(db,deep,snap,state,manifest,online)
                if not outcome or online:
                    time.sleep(2)

if __name__=='__main__': main()
