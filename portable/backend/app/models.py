"""Operator-configured model profiles. API has metadata; only worker has credentials."""
from dataclasses import replace
import json
import os
import re
from urllib.parse import urlsplit
from .settings import Settings

class ModelRegistry:
    def __init__(self, default, profiles=()):
        self.default=default
        self.by_id={default.profile_id:default}
        for profile in profiles:
            if profile.profile_id in self.by_id:
                raise ValueError("Duplicate model profile")
            self.by_id[profile.profile_id]=profile
        self.by_hash={p.fingerprint:p for p in self.by_id.values()}
        if len(self.by_hash)!=len(self.by_id):
            raise ValueError("Duplicate model profile fingerprint")

    def get(self, profile_id=None):
        return self.by_id[profile_id or self.default.profile_id]

    def resolve(self, fingerprint):
        return self.by_hash.get(fingerprint)

    def metadata(self):
        return [{"id":p.profile_id,"mode":p.mode,"model":p.model,
                 "host":urlsplit(p.base_url).hostname if p.base_url else None,
                 "key_required":p.key_required,"default":p.profile_id==self.default.profile_id}
                for p in self.by_id.values()]

    @classmethod
    def load(cls, default=None, require_keys=False):
        default=default or Settings.load()
        try:
            rows=json.loads(os.getenv("MODEL_PROFILES_JSON","[]"))
            keys=json.loads((os.getenv("MODEL_PROFILE_KEYS_JSON") or "{}")) if require_keys else {}
        except (ValueError,TypeError):
            raise ValueError("Invalid model profile configuration") from None
        if not isinstance(rows,list) or len(rows)>20 or not isinstance(keys,dict):
            raise ValueError("Invalid model profile registry")
        profiles=[]
        for row in rows:
            if not isinstance(row,dict) or set(row)-{"id","mode","model","base_url","key_required"}:
                raise ValueError("Invalid model profile fields")
            pid=row.get("id")
            mode=row.get("mode")
            key_required=row.get("key_required",False)
            if not isinstance(pid,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}",pid) or pid=="default" or type(key_required) is not bool:
                raise ValueError("Invalid profile identifier or key policy")
            if mode=="mock":
                if key_required or row.get("base_url") or row.get("model") not in (None,"deterministic-demo"):
                    raise ValueError("Mock profile cannot have a remote endpoint")
                model,url,key="deterministic-demo","",""
            elif mode=="openai-compatible":
                model,url=row.get("model"),row.get("base_url")
                if not isinstance(model,str) or not model.strip() or len(model)>200 or not isinstance(url,str) or len(url)>1000:
                    raise ValueError("Invalid model endpoint")
                url=url.rstrip("/")
                p=urlsplit(url)
                if p.scheme not in {"https","http"} or not p.hostname or p.username or p.password or p.query or p.fragment:
                    raise ValueError("Invalid model endpoint")
                if key_required and p.scheme!="https":
                    raise ValueError("Credentials require HTTPS")
                key=keys.get(pid,"") if require_keys else ""
                if not isinstance(key,str) or (key_required and require_keys and not key) or (key and not key_required):
                    raise ValueError("Missing or unexpected worker credential")
            else:
                raise ValueError("Unsupported profile mode")
            profiles.append(replace(default,profile_id=pid,mode=mode,model=model,base_url=url,
                                    api_key=key,key_required=key_required))
        if require_keys and set(keys)-{p.profile_id for p in profiles if p.key_required}:
            raise ValueError("Unknown worker credential profile")
        return cls(default,profiles)

def resolve_settings(settings, fingerprint):
    if isinstance(settings,ModelRegistry):
        return settings.resolve(fingerprint)
    return settings if settings.fingerprint==fingerprint else None
