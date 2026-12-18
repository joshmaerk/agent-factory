"""Weekly local wall-clock recurrence, with explicit DST policy."""
from datetime import datetime,timedelta,timezone
import re
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
from .store import Conflict

def validate(rule):
    if not isinstance(rule,dict) or set(rule)!={"timezone","time","weekdays"}:
        raise Conflict("Invalid calendar rule")
    name=rule["timezone"];clock=rule["time"];days=rule["weekdays"]
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_+/-]{1,64}",name) or name.startswith("/") or ".." in name:
        raise Conflict("Use an IANA timezone")
    if not isinstance(clock,str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",clock):
        raise Conflict("Use local HH:MM")
    if not isinstance(days,list) or not days or any(type(d) is not int or d not in range(7) for d in days) or len(set(days))!=len(days):
        raise Conflict("Select distinct weekdays")
    try: return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError): raise Conflict("Unknown IANA timezone") from None

def next_due(rule,after):
    zone=validate(rule);local=datetime.fromtimestamp(after,zone)
    h,m=map(int,rule["time"].split(":"))
    for offset in range(15):
        d=local.date()+timedelta(days=offset)
        if d.weekday() not in rule["weekdays"]: continue
        naive=datetime(d.year,d.month,d.day,h,m)
        candidate=naive.replace(tzinfo=zone,fold=0)
        ts=candidate.timestamp()
        # Nonexistent local times: skip. Ambiguous times: only first occurrence.
        if datetime.fromtimestamp(ts,zone).replace(tzinfo=None)!=naive: continue
        if ts>after:return ts
    raise Conflict("No calendar occurrence found")
