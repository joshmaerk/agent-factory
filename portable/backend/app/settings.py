import os
from dataclasses import dataclass
from urllib.parse import urlsplit
from hashlib import sha256

@dataclass(frozen=True)
class Settings:
    db: str
    mode: str
    model: str
    base_url: str
    api_key: str
    token: str
    profile_id: str = "default"
    key_required: bool = False

    @property
    def fingerprint(self):
        value=f"{self.mode}|{self.model}|{self.base_url}"
        if self.profile_id!="default":
            value=f"{self.profile_id}|{value}|{int(self.key_required)}"
        return sha256(value.encode()).hexdigest()

    @classmethod
    def load(cls):
        mode = os.getenv("FACTORY_PROVIDER", "mock")
        model = os.getenv("MODEL_NAME", "").strip()
        url = os.getenv("MODEL_BASE_URL", "").rstrip("/")
        key = os.getenv("MODEL_API_KEY", "")
        if mode not in {"mock", "openai-compatible"}:
            raise ValueError("Unsupported FACTORY_PROVIDER")
        if mode == "mock":
            model, url, key = "deterministic-demo", "", ""
        else:
            p = urlsplit(url)
            if p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password or p.query or p.fragment or not model:
                raise ValueError("Set a trusted MODEL_BASE_URL and MODEL_NAME")
            if key and p.scheme != "https":
                raise ValueError("API keys require HTTPS; use an empty key for local Ollama")
        return cls(os.getenv("FACTORY_POSTGRES_DSN") or os.getenv("FACTORY_DB", "/data/factory.sqlite3"), mode, model, url, key, os.getenv("FACTORY_TOKEN", ""))

def model_concurrency():
    raw=os.getenv("FACTORY_MODEL_CONCURRENCY","1")
    if raw not in {"1","2","3"}:
        raise ValueError("FACTORY_MODEL_CONCURRENCY must be 1, 2 or 3")
    return int(raw)
