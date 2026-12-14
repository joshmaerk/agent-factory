"""Offline repository checks. Not a complete security scanner; no cloud calls.
Run from any directory. --tracked includes all Git-tracked files in the workspace.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{35,255}\b"),
    re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
)
TEXT_SUFFIXES = {'.py', '.ps1', '.cs', '.csproj', '.cdsproj', '.json', '.xml', '.md', '.yaml', '.yml', '.txt', '.js', '.ts', '.fx', '.powerfx', '.toml', '.ini', '.config', '.csv', '.sh'}
EXCLUDED_DIRS = {'.git', '__pycache__', '.venv', 'node_modules', 'bin', 'obj', 'dist'}


def frontmatter(path: Path) -> dict[str, str]:
    """Check this package's simple generated YAML subset, not arbitrary YAML."""
    lines = path.read_text(encoding='utf-8').splitlines()
    if not lines or lines[0] != '---' or '---' not in lines[1:]:
        raise ValueError('missing YAML frontmatter')
    end = lines.index('---', 1)
    if not any(line.strip() for line in lines[end + 1:]):
        raise ValueError('missing instructions body')
    result = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(':')
        if not sep or not key or key in result or not value.strip():
            raise ValueError('invalid or duplicate frontmatter key')
        result[key] = value.strip()
    return result


def validate_profiles(root: Path) -> list[str]:
    inventory = json.loads((root / 'engineering/profile-inventory.json').read_text(encoding='utf-8'))
    errors = []
    specs = [('.github/agents', '*.agent.md', {k + '.agent.md' for k in inventory['agents']}),
             ('.github/instructions', '*.instructions.md', {k + '.instructions.md' for k in inventory['instructions']}),
             ('.github/skills', '*/SKILL.md', {k + '/SKILL.md' for k in inventory['skills']})]
    for directory, pattern, expected in specs:
        folder = root / directory
        actual = {p.relative_to(folder).as_posix() for p in folder.glob(pattern)}
        for name in sorted(expected - actual):
            errors.append(f'missing {directory}/{name}')
        # Allow extra enterprise profiles; validate the shipped inventory only.
        for name in sorted(expected & actual):
            path = folder / name
            try:
                fm = frontmatter(path)
                if not fm.get('name') or not fm.get('description'):
                    raise ValueError('name/description required')
                if directory.endswith('/agents'):
                    slug = name.removesuffix('.agent.md')
                    if fm.get('target') != 'github-copilot' or fm.get('disable-model-invocation') != 'true':
                        raise ValueError('unexpected target or invocation policy')
                    if json.loads(fm.get('tools', 'null')) != inventory['agents'][slug]:
                        raise ValueError('tool allowlist differs from inventory')
                    if 'model' in fm or 'handoffs' in fm:
                        raise ValueError('unexpected model pin or Local harness handoff')
                    if slug in {'security-reviewer','code-reviewer','dependency-auditor'} and set(json.loads(fm['tools'])) != {'read','search'}:
                        raise ValueError('reviewer must be read-only')
                elif directory.endswith('/instructions'):
                    if not json.loads(fm.get('applyTo', 'null')):
                        raise ValueError('missing applyTo glob')
                else:
                    if fm['name'] != path.parent.name:
                        raise ValueError('skill name must match directory')
            except (ValueError, KeyError, OSError) as exc:
                errors.append(f'{directory}/{name}: {type(exc).__name__}')
    return errors


def risky_filename(path: Path) -> bool:
    name = path.name.lower()
    return ((name == '.env' or name.startswith('.env.')) and name != '.env.example') or path.suffix.lower() in {'.pfx','.p12','.pem','.key'} or name.startswith('.token_cache')


def scan_text(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def candidate_paths(root: Path, tracked: bool) -> list[Path]:
    if tracked:
        raw = subprocess.check_output(['git','ls-files','-z'], cwd=root)
        return [root / os.fsdecode(s) for s in raw.split(b'\0') if s]
    return [p for p in root.rglob('*') if p.is_file() and not EXCLUDED_DIRS.intersection(p.relative_to(root).parts)]


def scan_repository(root: Path, tracked: bool) -> tuple[list[str], int]:
    errors, skipped = [], 0
    for path in candidate_paths(root, tracked):
        rel = path.relative_to(root).as_posix()
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            skipped += 1
            continue
        if risky_filename(path):
            # In local mode, legitimate untracked .env files may exist. Never read or flag them.
            if tracked:
                errors.append(f'Potential secret file tracked: {rel}')
            skipped += 1
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size > 2_000_000:
            skipped += 1
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (UnicodeError, OSError):
            skipped += 1
            continue
        if scan_text(text):
            errors.append(f'Potential secret pattern: {rel} (value withheld)')
    return errors, skipped


def readme_links(root: Path) -> list[str]:
    errors = []
    # Only root README links; not a comprehensive link checker.
    for link in re.findall(r'\[[^\]\n]+\]\(([^)\n]+)\)', (root/'README.md').read_text(encoding='utf-8')):
        if '://' in link or link.startswith('#'):
            continue
        target = link.split('#', 1)[0]
        if target and not (root/target).exists():
            errors.append(f'Broken README link: {target}')
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tracked', action='store_true', help='scan Git-tracked files (CI)')
    args = p.parse_args()
    failures = validate_profiles(ROOT) + readme_links(ROOT)
    security, skipped = scan_repository(ROOT, args.tracked)
    failures += security
    lines = ['## Offline repository checks', f'- Scope: {"Git-tracked files" if args.tracked else "local text files"}',
             f'- Profile inventory, README links and basic secret heuristics: {"FAIL" if failures else "PASS"}',
             f'- Files skipped by secret heuristic: {skipped}', '- NOT TESTED: live Dataverse, Solution Checker, CVEs, full secret scan, Copilot runtime and AI reviews.']
    # Report paths only, never matched secret values.
    for error in failures:
        print(error)
    report = '\n'.join(lines) + '\n'
    print(report)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as stream:
            stream.write(report)
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
