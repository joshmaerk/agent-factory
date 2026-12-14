import logging
import time
from .settings import Settings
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
    usage={}
    try:
        result = generate(resolve_settings(settings,run["fingerprint"]),run,usage)
    except Exception as exc:
        # Never store upstream bodies, request details or secrets.
        store.finish(run,error=type(exc).__name__+": model output or connection failed",usage=usage or None)
    else:
        store.finish(run,output=result,usage=usage or None)
    return True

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
    while True:
        try:
            handled_schedule=workflow_scheduler.tick(store,settings,providers)
            workflows.advance(store,settings)
            handled_tool=gateway.tick(store,tools)
            handled_model=tick(store,settings)
            handled_quality=quality.tick(store,settings)
            if not handled_tool and not handled_model and not handled_quality and not handled_schedule:
                time.sleep(1)
        except Conflict:
            logging.warning("Stale worker result discarded")
        except Exception as exc:
            logging.error("Worker iteration failed: %s",type(exc).__name__)
            time.sleep(3)

if __name__=="__main__":
    main()
