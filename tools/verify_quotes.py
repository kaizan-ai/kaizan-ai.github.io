#!/usr/bin/env python3
"""Quote-freeze check for blog posts.

Every blockquote line and every inline quotation (text in "..." or curly quotes, 30+ chars)
in the baseline version of a post must still appear verbatim in the edited version.

Usage:
    python3 tools/verify_quotes.py <slug> [<edited-file>] [--baseline-ref REF]
    python3 tools/verify_quotes.py --all [--baseline-ref REF]

The baseline is the post's index.md at git REF (default HEAD), so no baseline file is kept.
Exit code 0 means every baseline quote is intact.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOG = ROOT / 'content' / 'blog'
INLINE = re.compile(r'[“"]([^"“”\n]{30,}?)[”"]')


def quotes(text: str) -> list:
    body = text.split('\n---\n', 1)[-1] if text.startswith('---') else text
    found = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith('>'):
            found.append(s)
        else:
            found.extend(m.group(0) for m in INLINE.finditer(line))
    return found


def baseline(slug: str, ref: str) -> str:
    rel = f'content/blog/{slug}/index.md'
    r = subprocess.run(['git', 'show', f'{ref}:{rel}'], cwd=ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ''


def check(slug: str, edited: Path, ref: str) -> bool:
    base = quotes(baseline(slug, ref))
    new_text = edited.read_text(encoding='utf-8')
    new_body = new_text.split('\n---\n', 1)[-1]
    missing = [q for q in base if q not in new_body]
    print(f'{slug}: {len(base)} quotes in baseline, {len(missing)} missing')
    for q in missing:
        print('   MISSING:', q[:140])
    return not missing


def main(argv):
    ref = 'HEAD'
    if '--baseline-ref' in argv:
        i = argv.index('--baseline-ref')
        ref = argv[i + 1]
        del argv[i:i + 2]
    if '--all' in argv:
        slugs = sorted(p.parent.name for p in BLOG.glob('*/index.md'))
        ok = all([check(s, BLOG / s / 'index.md', ref) for s in slugs])
    else:
        if not argv:
            print(__doc__)
            return 2
        slug = argv[0]
        edited = Path(argv[1]) if len(argv) > 1 else BLOG / slug / 'index.md'
        ok = check(slug, edited, ref)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
