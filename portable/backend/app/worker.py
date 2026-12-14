import logging
import time
from .settings import Settings,model_concurrency
from concurrent.futures import ThreadPoolExecutor
from .models import ModelRegistry, resolve_settings
from .store import Store, Conflict
from .provider import generate
from .fleet import enqueue_due
from . import tools_gateway as gateway
from . import workflows,knowledge,quality,provider_profiles,workflow_scheduler,websearch

def tick(store, settings):
    enqueue_due(store,settings)
    run = store.claim(settings)
    if run is None:
        return False
    execute_claim(store,settings,run)
    return True

def execute_claim(store,settings,run):
    usage={}
    try:
        result = generate(resolve_settings(settings,run["fingerprint"]),run,usage)
    except Exception as exc:
        # Never store upstream bodies, request details or secrets.
        store.finish(run,error=type(exc).__name__+": model output or connection failed",usage=usage or None)
    else:
        store.finish(run,output=result,usage=usage or None)
    return True

def fill_slots(store,settings,pool,pending,limit):
    """Claim and submit only available slots. DB transactions bound global reservations."""
    for future in list(pending):
        if future.done():
            pending.remove(future)
            try: future.result()
            except Conflict: logging.warning("Stale worker result discarded")
            except Exception as exc: logging.error("Model task failed: %s",type(exc).__name__)
    while len(pending)<limit:
        run=store.claim(settings,max_active=limit)
        if run is None: break
        pending.add(pool.submit(execute_claim,store,settings,run))
    return bool(pending)

def main():
    logging.basicConfig(level=logging.INFO)
    settings=ModelRegistry.load(require_keys=True)
    store=Store(settings.default.db)
    store.init()
    gateway.init(store)
    workflows.init(store)
    knowledge.init(store)
    quality.init(store)
    provider_profiles.init(store)
    websearch.init(store)
    workflow_scheduler.init(store)
    providers=provider_profiles.Profiles()
    tools=gateway.ToolRegistry.load(worker=True)
    limit=model_concurrency()
    pending=set()
    # One worker process with bounded threads; scheduler, tool and evaluator remain serial.
    with ThreadPoolExecutor(max_workers=limit,thread_name_prefix="model") as pool:
        while True:
            try:
                # Reap completions before advancing so failed siblings are stopped.
                for future in list(pending):
                    if future.done():
                        pending.remove(future)
                        try: future.result()
                        except Conflict: logging.warning("Stale worker result discarded")
                        except Exception as exc: logging.error("Model task failed: %s",type(exc).__name__)
                workflows.advance(store,settings)
                enqueue_due(store,settings)
                # Do not begin external research/tool/judge work alongside model threads.
                if not pending:
                    workflow_scheduler.tick(store,settings,providers)
                    workflows.advance(store,settings)
                    gateway.tick(store,tools)
                    quality.tick(store,settings)
                fill_slots(store,settings,pool,pending,limit)
                time.sleep(0.25 if pending else 1)
            except Conflict:
                logging.warning("Stale worker result discarded")
            except Exception as exc:
                logging.error("Worker iteration failed: %s",type(exc).__name__)
                time.sleep(3)

if __name__=="__main__":
    main()
