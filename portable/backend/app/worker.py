import logging
import time
from .settings import Settings
from .store import Store, Conflict
from .provider import generate

def tick(store, settings):
    run = store.claim(settings)
    if run is None:
        return False
    try:
        result = generate(settings,run)
    except Exception as exc:
        # Never store upstream bodies, request details or secrets.
        store.finish(run,error=type(exc).__name__+": model output or connection failed")
    else:
        store.finish(run,output=result)
    return True

def main():
    logging.basicConfig(level=logging.INFO)
    settings=Settings.load()
    store=Store(settings.db)
    store.init()
    while True:
        try:
            if not tick(store,settings):
                time.sleep(1)
        except Conflict:
            logging.warning("Stale worker result discarded")
        except Exception as exc:
            logging.error("Worker iteration failed: %s",type(exc).__name__)
            time.sleep(3)

if __name__=="__main__":
    main()
