"""Check indexable pages, internal links, structured data, redirects, UX copy, and catalog snapshots."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, unquote
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
origin = 'https://propiedadescollipulli.cl'


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.canon = []
        self.links = []
        self.h1 = 0
        self.title = 0
        self.title_text = ''
        self.intitle = False
        self.description = []
        self.og_image = []
        self.robots = []
        self.json = []
        self.inscript = False
        self.buffer = ''
        self.nav_depth = 0
        self.nav_links = []
        self.nav_text = []
        self.catalog_status_attrs = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'nav':
            self.nav_depth += 1
        if tag == 'link' and a.get('rel') == 'canonical':
            self.canon.append(a.get('href'))
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])
            if self.nav_depth > 0:
                self.nav_links.append(a['href'])
        if tag == 'h1':
            self.h1 += 1
        if tag == 'title':
            self.title += 1
            self.intitle = True
        if tag == 'meta' and a.get('name') == 'description':
            self.description.append(a.get('content'))
        if tag == 'meta' and a.get('property') == 'og:image':
            self.og_image.append(a.get('content'))
        if tag == 'meta' and a.get('name') == 'robots':
            self.robots.append(a.get('content'))
        if tag == 'p' and a.get('id') == 'catalog-status':
            self.catalog_status_attrs.append(a)
        if tag == 'script' and a.get('type') in ['application/json', 'application/ld+json']:
            self.inscript = True
            self.buffer = ''

    def handle_data(self, data):
        if self.intitle:
            self.title_text += data
        if self.nav_depth > 0:
            self.nav_text.append(data)
        if self.inscript:
            self.buffer += data

    def handle_endtag(self, tag):
        if tag == 'nav' and self.nav_depth > 0:
            self.nav_depth -= 1
        if tag == 'title':
            self.intitle = False
        if tag == 'script' and self.inscript:
            self.json.append(json.loads(self.buffer))
            self.inscript = False


urls = [el.text for el in ET.parse(root / 'sitemap.xml').iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
assert len(urls) == len(set(urls)), 'Duplicate URLs in sitemap.xml'

slugs_map = json.loads((root / 'seo-slugs.json').read_text(encoding='utf-8'))
numeric_stub_paths = {f'/propiedades/{pid}.html' for pid in slugs_map}

links = 0
for url in urls:
    relative = urlparse(url).path.lstrip('/') or 'index.html'
    f = root / relative
    assert f.exists(), f'Missing {relative}'
    text = f.read_text(encoding='utf-8')
    p = Page(text)
    assert p.canon == [url], (relative, p.canon)
    assert p.h1 == 1, (relative, 'h1', p.h1)
    assert p.title == 1 and len(p.description) == 1 and p.description[0], relative
    assert len(p.og_image) >= 1 and p.og_image[0], (relative, 'missing og:image')
    assert not any('noindex' in x.lower() for x in p.robots), relative
    assert 'cdn.tailwindcss.com' not in text, relative
    for bad in ['1 baños', '1 dormitorios', '0 dormitorios', '0 baños', 'Key Feature', 'Quick Win', 'As-Is', 'Off-Grid', 'loading=lazy']:
        assert bad not in text, (relative, f'Forbidden text/attribute: {bad}')
    for attrs in p.catalog_status_attrs:
        assert 'data-nosnippet' in attrs, (relative, 'catalog-status missing data-nosnippet')
    for href in p.links:
        u = urlparse(href)
        if u.scheme and not href.startswith(origin + '/'):
            continue
        if not u.path:
            continue
        assert u.path not in numeric_stub_paths, (relative, f'Internal link still points to numeric stub: {href}')
        destination = (root / unquote(u.path.lstrip('/'))) if u.path.startswith('/') else f.parent / unquote(u.path)
        if destination.is_dir():
            destination = destination / 'index.html'
        assert destination.exists(), (relative, href)
        links += 1

    if relative.startswith('propiedades/'):
        graph = [item for block in p.json if isinstance(block, dict) and '@graph' in block for item in block['@graph']]
        types = {item.get('@type') for item in graph}
        assert 'RealEstateListing' in types and 'BreadcrumbList' in types, (relative, types)
        listing = next(item for item in graph if item.get('@type') == 'RealEstateListing')
        assert listing.get('offers', {}).get('priceCurrency') == 'CLP', (relative, 'missing CLP offer')

for filename in ['admin.html', 'login.html', 'propiedad.html']:
    assert 'noindex' in (root / filename).read_text(encoding='utf-8'), filename

for empty_comuna in ['propiedades-victoria.html', 'propiedades-ercilla.html', 'propiedades-renaico.html']:
    page_text = (root / empty_comuna).read_text(encoding='utf-8')
    assert 'noindex' in page_text, empty_comuna
    assert f'{origin}/{empty_comuna}' not in urls, (empty_comuna, 'noindex page still in sitemap.xml')

for pid, slug in slugs_map.items():
    stub_file = root / 'propiedades' / f'{pid}.html'
    assert stub_file.exists(), f'Missing redirect stub for {pid}'
    stub_text = stub_file.read_text(encoding='utf-8')
    stub_page = Page(stub_text)
    assert any('noindex' in r.lower() for r in stub_page.robots), pid
    assert stub_page.canon == [f'{origin}/propiedades/{slug}.html'], (pid, stub_page.canon)
    assert f'url=/propiedades/{slug}.html' in stub_text, pid

index_text = (root / 'index.html').read_text(encoding='utf-8')
index_page = Page(index_text)
assert 'Cargando propiedades...' not in index_text
assert index_text.count('id="propiedades-container"') == 1
assert 'cargarPropiedades()' not in index_text
assert 'Acceso Admin' not in ''.join(index_page.nav_text), 'Acceso Admin still present in public nav'
assert 'login.html' not in index_page.nav_links, 'login.html still linked in public nav'
assert 'loadProperty()' not in (root / 'propiedad.html').read_text(encoding='utf-8')

pcol_page = Page((root / 'propiedades-collipulli.html').read_text(encoding='utf-8'))
assert index_page.title_text != pcol_page.title_text, 'index.html and propiedades-collipulli.html share title'
assert index_page.description != pcol_page.description, 'index.html and propiedades-collipulli.html share description'

parcelas_text = (root / 'parcelas-angol.html').read_text(encoding='utf-8')
parcelas_block = re.search(r'<!-- catalog-start -->([\s\S]*?)<!-- catalog-end -->', parcelas_text).group(1)
parcelas_links = re.findall(r'href="/propiedades/([^"]+)\.html"', parcelas_block)
assert set(parcelas_links) == {'parcela-0-7-hectareas-los-confines-angol'}, ('Unexpected listings in parcelas-angol.html', parcelas_links)

for faq_file in ['index.html', 'casas-collipulli.html', 'parcelas-angol.html', 'vender-propiedad-collipulli.html']:
    fp = Page((root / faq_file).read_text(encoding='utf-8'))
    faq_nodes = [
        item
        for block in fp.json
        if isinstance(block, dict)
        for item in (block.get('@graph') or [block])
        if item.get('@type') == 'FAQPage'
    ]
    assert faq_nodes and faq_nodes[0].get('mainEntity'), (faq_file, 'Missing FAQPage schema')

assert 'Sitemap: ' + origin + '/sitemap.xml' in (root / 'robots.txt').read_text(encoding='utf-8')
print(f'OK: {len(urls)} indexable URLs, {len(slugs_map)} redirect stubs, {links} internal links, JSON-LD and metadata valid.')
