#!/usr/bin/env python3
"""Check deployment metadata, local links, fragments and generated metadata."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
ROOT = Path(__file__).resolve().parent.parent
meta = json.loads((ROOT / 'book.json').read_text())
assert (ROOT / 'CNAME').read_text().strip() == meta['domain']
origin = 'https://' + meta['domain']
class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(); self.ids=set(); self.links=[]; self.canonical=[]; self.unnamed=[]; self.labels=[]; self.feed(text)
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if 'id' in a: self.ids.add(a['id'])
        # A <label> names its first labelable descendant. In <label><span>이름 <output></output></span><input></label>
        # that is the <output>, so the control needs for="…" to get the label's name.
        if tag=='label': self.labels.append({'for': a.get('for'), 'output': False})
        elif self.labels and tag=='output': self.labels[-1]['output']=True
        elif self.labels and tag in ('input','select','textarea') and a.get('type')!='hidden':
            label=self.labels[-1]
            if label['output'] and label['for']!=a.get('id') and not a.get('aria-label'):
                self.unnamed.append(f'<{tag} id="{a.get("id")}"> (label needs for="{a.get("id")}")')
        if tag=='canvas' and not (a.get('aria-label') or a.get('aria-labelledby') or a.get('aria-hidden')=='true'):
            self.unnamed.append(f'<canvas id="{a.get("id")}"> (needs role="img" aria-label="…")')
        if tag in ('a','link','script','img'):
            url=a.get('href') if tag in ('a','link') else a.get('src')
            if url: self.links.append(url)
        if tag=='link' and a.get('rel')=='canonical': self.canonical.append(a.get('href'))
    def handle_endtag(self, tag):
        if tag=='label' and self.labels: self.labels.pop()
paths = [ROOT/'index.html']
# Books with `meta` in book.json get canonical, Open Graph and KaTeX from tools/build.mjs instead of the source.
generated = {Path(e).parent.as_posix() for e in meta['books'] if 'meta' in json.loads((ROOT/e).read_text())}
for entry in meta['books']:
    book=json.loads((ROOT/entry).read_text()); slug=Path(entry).parent.as_posix()
    assert book['url']==f'{origin}/{slug}/'
    paths.extend(p for p in (ROOT/slug).rglob('*.html') if not {'tools', 'scripts'} & set(p.relative_to(ROOT/slug).parts))
    # The shelf serves one /robots.txt and one /sitemap.xml (written by tools/build.mjs).
    for leftover in ('robots.txt', 'sitemap.xml'):
        assert not (ROOT/slug/leftover).exists(), f'{slug}/{leftover}: remove it — the build writes the only robots.txt and sitemap.xml'
pages = {p.resolve():Page(p.read_text()) for p in paths}
errors=[]
for path,page in pages.items():
    rel=path.relative_to(ROOT).as_posix(); expected=origin+'/'+re.sub(r'^((?:[^/]+/)?)index\.html$',r'\1',rel)
    if rel.split('/')[0] in generated:
        text = path.read_text()
        stale = re.search(r'<link\b[^>]*rel=["\']canonical["\']|<meta\b[^>]*property=["\']og:|cdn\.jsdelivr\.net/npm/katex@', text)
        if stale: errors.append(f'{rel}: "{stale[0]}" is added by the build — remove it from the source')
        # The build renders math in static HTML only; math a script inserts would show as raw TeX.
        for script in re.findall(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', text, re.S):
            if re.search(r'\\\\[(\[]|\$\$', script): errors.append(f'{rel}: a script writes math (\\( \\[ $$) — the build only renders math in static HTML')
    elif page.canonical != [expected]: errors.append(f'{rel}: canonical {page.canonical}')
    errors.extend(f'{rel}: unnamed control {item}' for item in page.unnamed)
    # A lost backslash turns \times, \frac, \text… into a tab, form feed or backspace plus "imes", "rac", "ext".
    for bad in re.finditer(r'[\t\f\b\r](?:imes|rac|ext|heta|au|ight|ilde|riangle|eq|o)\b', path.read_text()):
        errors.append(f'{rel}: LaTeX command broken by a control character near {bad.group(0)!r}')
    for link in page.links:
        url=urlsplit(link)
        if url.scheme or url.netloc: continue
        target=(ROOT/unquote(url.path.lstrip('/')) if url.path.startswith('/') else path.parent/unquote(url.path)).resolve() if url.path else path
        if target.is_dir(): target=target/'index.html'
        if not target.exists(): errors.append(f'{rel}: missing {link}'); continue
        # Book engines create some chapter anchors dynamically. Check home deep links strictly.
        if path==ROOT/'index.html' and url.fragment and target in pages and unquote(url.fragment) not in pages[target].ids:
            errors.append(f'{rel}: missing fragment {link}')
# The shelf home's structured data lists every book (each book home declares <origin>/<slug>/#book).
home = (ROOT/'index.html').read_text()
for entry in meta['books']:
    if f'"@id":"{origin}/{Path(entry).parent.as_posix()}/#book"' not in home:
        errors.append(f'index.html: JSON-LD hasPart is missing {Path(entry).parent.as_posix()}/#book')
assert not errors, '\n'.join(errors)
print(f'Checked {len(pages)} pages, local assets, home deep links, control and canvas names, and metadata')
