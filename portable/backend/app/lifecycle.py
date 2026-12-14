"""Bounded text assets and deterministic evaluation. No code, scripts or YAML execution."""
import re
import hashlib

def parse_skill(markdown):
    if not isinstance(markdown,str) or len(markdown)>12000:
        raise ValueError("Skill exceeds text limit")
    lines=markdown.replace("\r\n","\n").split("\n")
    if len(lines)<5 or lines[0]!="---" or "---" not in lines[1:]:
        raise ValueError("Use SKILL.md with name and description frontmatter")
    end=lines.index("---",1)
    meta={}
    for line in lines[1:end]:
        key,sep,value=line.partition(":")
        if not sep or key not in {"name","description"} or key in meta:
            raise ValueError("Only simple name and description fields are supported")
        meta[key]=value.strip()
    if set(meta)!={"name","description"} or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}",meta["name"]):
        raise ValueError("Invalid skill name")
    body="\n".join(lines[end+1:]).strip()
    if not body or not 1<=len(meta["description"])<=500:
        raise ValueError("Skill description and body required")
    return meta["name"],meta["description"],body

def evaluate(output, criteria, mode):
    """Literal checks, not semantic or independent model evaluation."""
    haystack=output["summary"]+"\n"+output["content"]
    return [{"index":i,"operator":c["operator"],"text":c["text"],
             "passed":(c["text"].casefold() in haystack.casefold()) == (c["operator"]=="contains"),
             "method":"literal-casefold-v1","evidence_mode":mode}
            for i,c in enumerate(criteria)]

def asset_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()
