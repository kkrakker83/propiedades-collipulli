"""Regenerate indexable snapshots from the existing public catalog, without changing S3.
Run: python3 scripts/build-seo.py && npm run build:css
Review and publish the changed files after updating properties in the existing admin.
"""
import argparse
import html
import json
import re
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlparse

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://propiedadescollipulli.cl'
SOURCE = 'https://propiedades-collipulli-assets.s3.amazonaws.com/data/propiedades.json'
WEBP_DIR = ROOT / 'imagenes' / 'webp'
esc = lambda value: html.escape(str(value if value is not None else ''), quote=True)


def dump(value):
    return json.dumps(value, ensure_ascii=False).replace('<', '\\u003c')


def normalized(value):
    return ''.join(
        c for c in unicodedata.normalize('NFD', str(value or ''))
        if not unicodedata.combining(c)
    ).lower().strip()


parser = argparse.ArgumentParser()
parser.add_argument('--catalog', type=Path)
args = parser.parse_args()
if args.catalog:
    properties = json.loads(args.catalog.read_text(encoding='utf-8'))
else:
    with urllib.request.urlopen(SOURCE, timeout=30) as response:
        properties = json.load(response)

assert isinstance(properties, list) and properties, 'Empty or invalid catalog; retain previous snapshot.'
assert all(str(p.get('id', '')).isdigit() and p.get('titulo') for p in properties)
assert len({p['id'] for p in properties}) == len(properties), 'Duplicate property ID'

titles = json.loads((ROOT / 'seo-titles.json').read_text(encoding='utf-8'))
slugs_map = json.loads((ROOT / 'seo-slugs.json').read_text(encoding='utf-8'))
facets = json.loads((ROOT / 'catalog-facets.json').read_text(encoding='utf-8'))
maps = json.loads((ROOT / 'property-maps.json').read_text(encoding='utf-8'))

ids = [str(p['id']) for p in properties]
today = date.today().isoformat()


def name(p):
    return titles.get(str(p['id']), p['titulo'])


def slug_for(p):
    key = str(p['id'])
    if key in slugs_map and slugs_map[key]:
        return slugs_map[key]
    base = re.sub(r'[^a-z0-9]+', '-', normalized(name(p))).strip('-')[:60].strip('-')
    return f'{base}-{key}' if base else key


slugs_by_id = {str(p['id']): slug_for(p) for p in properties}
assert len(set(slugs_by_id.values())) == len(slugs_by_id), 'Duplicate property slug'

webp_files = {f.stem: f'/imagenes/webp/{f.name}' for f in WEBP_DIR.glob('*.webp')} if WEBP_DIR.exists() else {}

config_data = {
    'ids': ids,
    'slugs': slugs_by_id,
    'titles': titles,
    'facets': {id_: facets[id_] for id_ in ids if id_ in facets},
}
if webp_files:
    config_data['webp'] = webp_files




def path(p):
    return '/propiedades/' + slug_for(p) + '.html'


def legacy_path(p):
    return '/propiedades/' + str(p['id']) + '.html'


def detail_config(selected):
    return (
        '<script type="application/json" id="catalog-config">'
        + dump({**config_data, 'maps': selected})
        + '</script><script src="/assets/catalog.js?v=maps-1" defer></script>'
    )


def map_for(p):
    info = maps.get(str(p['id']))
    if not info:
        return {}
    evidence = ' '.join(str(p.get(field) or '') for field in ('titulo', 'ubicacion', 'descripcion'))
    evidence = re.sub(r'[^a-z0-9]+', ' ', normalized(evidence)).strip()
    return info if ' ' + info['match'] + ' ' in ' ' + evidence + ' ' else {}


def map_section(info):
    if not info:
        return ''
    approx = info['kind'] == 'area'
    heading = 'Ubicación aproximada' if approx else 'Ubicación'
    note = (
        'El mapa muestra el sector o un punto de referencia, no la entrada a la propiedad. Consulta cómo llegar antes de tu visita.'
        if approx
        else 'Busca la dirección publicada. Confirma el punto exacto antes de tu visita.'
    )
    href = 'https://www.google.com/maps/search/?api=1&query=' + quote(info['query'], safe='')
    return (
        f'<section class="mb-6" aria-label="{heading}">'
        f'<p class="text-sm font-bold text-blue-900 mb-2">{heading}</p>'
        f'<a class="inline-block bg-blue-900 text-white px-5 py-3 rounded-xl font-bold" href="{esc(href)}" target="_blank" rel="noopener noreferrer">Ver en Google Maps</a>'
        f'<p class="text-sm text-gray-700 mt-4">{note}</p></section>'
    )


def classification(p):
    saved = facets.get(str(p['id']), {})
    text = normalized(p.get('titulo', '') + ' ' + p.get('ubicacion', ''))
    # Structured live fields take precedence; reviewed facts cover promotional titles.
    comuna = normalized(p.get('comuna') or saved.get('comuna'))
    if not comuna:
        comuna = next(
            (c for c in ['collipulli', 'angol', 'victoria', 'ercilla', 'renaico', 'cholchol'] if re.search(r'\b' + c + r'\b', text)),
            '',
        )
    tipo = normalized(p.get('tipo') or saved.get('tipo'))
    if not tipo:
        tipo = next(
            (t for t in ['parcela', 'predio', 'terreno', 'casa'] if re.search(r'\b' + t + r's?\b', text)),
            '',
        )
    operacion = normalized(p.get('operacion'))
    if not operacion:
        operacion = 'arriendo' if re.search(r'\b(arriendo|arrendar|alquiler)\b', text) else normalized(saved.get('operacion'))
    if not operacion and re.search(r'\b(venta|vender)\b', text):
        operacion = 'venta'
    return comuna, tipo, operacion


def matches(p, filter_name):
    if not filter_name:
        return True
    comuna, tipo, operacion = classification(p)
    if filter_name == 'casas-collipulli':
        return comuna == 'collipulli' and tipo == 'casa' and operacion == 'venta'
    if filter_name == 'parcelas-angol':
        return comuna == 'angol' and tipo in ['parcela', 'predio', 'terreno'] and operacion == 'venta'
    if filter_name in ['collipulli', 'angol']:
        return comuna == filter_name
    return False


def to_int(value):
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return None


def extract_surface(p):
    saved = facets.get(str(p['id']), {})
    if p.get('superficie'):
        return str(p['superficie']).strip()
    if saved.get('superficie'):
        return str(saved['superficie']).strip()
    haystack = f"{p.get('titulo', '')} {p.get('descripcion', '')}"
    m = re.search(r'(\d[\d.,]*\s*(?:m²|m2|hectáreas|hectareas|ha)\b)', haystack, re.IGNORECASE)
    if m:
        val = re.sub(r'\bm2\b', 'm²', m.group(1), flags=re.IGNORECASE)
        return val
    return ''


def is_land_without_house(p):
    saved = facets.get(str(p['id']), {})
    if saved.get('sinCasa') is True or p.get('sinCasa') is True:
        return True
    dorms = to_int(p.get('dormitorios'))
    banos = to_int(p.get('banos'))
    if dorms is not None and dorms <= 0 and banos is not None and banos <= 0:
        return True
    _, tipo, _ = classification(p)
    if tipo in ('terreno', 'parcela', 'predio') and (dorms is not None and dorms <= 0):
        return True
    return False


def plural_es(n, singular, plural):
    return f'{n} {singular if n == 1 else plural}'


def format_specs(p, separator=' · ', for_meta=False):
    if is_land_without_house(p):
        surface = extract_surface(p)
        if surface:
            return f'Superficie: {surface}' if for_meta else f'Terreno · Superficie: {surface}'
        return 'Terreno' if for_meta else 'Terreno · Superficie por confirmar'
    parts = []
    dorms = to_int(p.get('dormitorios'))
    banos = to_int(p.get('banos'))
    if dorms is not None and dorms > 0:
        parts.append(plural_es(dorms, 'dormitorio', 'dormitorios'))
    if banos is not None and banos > 0:
        parts.append(plural_es(banos, 'baño', 'baños'))
    if parts:
        return separator.join(parts)
    return '' if for_meta else 'Características por confirmar'


def clean_description_text(raw):
    text = str(raw or '').replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'\s*\(\s*Key\s+Feature\s*\)', '', text, flags=re.IGNORECASE)
    text = re.sub(r'EL\s+[“"]?QUICK\s+WIN[”"]?\s*:', 'VENTAJA INMEDIATA:', text, flags=re.IGNORECASE)
    text = re.sub(r'\bQuick\s+Win\b', 'Ventaja inmediata', text, flags=re.IGNORECASE)
    text = re.sub(r'\(\s*Estado\s+[“"]?As-Is[”"]?\s*\)', '(Estado actual)', text, flags=re.IGNORECASE)
    text = re.sub(r'\bAs-Is\b', 'en su estado actual', text, flags=re.IGNORECASE)
    text = re.sub(r'[“"]Off-Grid[”"]', 'autosustentables', text, flags=re.IGNORECASE)
    text = re.sub(r'\bOff-Grid\b', 'autosustentables', text, flags=re.IGNORECASE)
    text = re.sub(r'\$(\d[\d.]*\s*m2\b)', r'\1', text, flags=re.IGNORECASE)
    text = re.sub(r'\bm2\b', 'm²', text)
    text = re.sub(r'\bPaisajismo\s+Maduros\b', 'Paisajismo Maduro', text)
    cleaned_lines = []
    for line in text.split('\n'):
        stripped = line.strip()
        if not stripped:
            continue
        if re.fullmatch(r'_+', stripped):
            continue
        if re.fullmatch(r'(?:#[^\s#]+\s*)+', stripped):
            continue
        cleaned_lines.append(re.sub(r'[ \t]+', ' ', stripped))
    return '\n'.join(cleaned_lines)


def strip_leading_decor(line):
    return re.sub(r'^[^\w¿¡$+\(\*•\-]+', '', line, flags=re.UNICODE).strip()


def format_bullet_item(text):
    m = re.match(r'^([^:]{2,55}):\s+(.+)$', text)
    if m and not m.group(1).lstrip().startswith('¿'):
        return f'<li><strong class="font-bold text-gray-900">{esc(m.group(1).strip())}:</strong> {esc(m.group(2).strip())}</li>'
    return f'<li>{esc(text)}</li>'


KNOWN_SUBHEADINGS = {
    'caracteristicas principales de la propiedad',
    'infraestructura y areas verdes',
    'ubicacion y conectividad',
    'caracteristicas de la propiedad',
    '¿por que elegir esta propiedad?',
    '¿por que esta propiedad?',
}


def is_subheading(line):
    plain = strip_leading_decor(line)
    if not plain:
        return False
    norm = normalized(plain).rstrip(':')
    if norm in KNOWN_SUBHEADINGS:
        return True
    if len(plain) <= 75 and plain.endswith(':') and not re.match(r'^(?:OPCI[ÓO]N\s+[AB]|PRECIO|VALOR|UBICACI[ÓO]N|TIPO|ROL|FORMA|SUPERFICIE|AGUA|ELECTRICIDAD|EXTRAS|CONECTIVIDAD|VIVIENDA|BODEGA|TERRENO|PISCINA|CAPACIDAD|RESIDENCIA|ESPACIOS|INDEPENDENCIA|CLIMATIZACI[ÓO]N|PAISAJISMO|INSTALACIONES)\b', plain, re.IGNORECASE):
        if len(plain.split()) >= 2:
            return True
    return False


def format_description_html(raw):
    cleaned = clean_description_text(raw)
    if not cleaned:
        return '<p class="leading-7 text-gray-800 mb-4">Consulta los antecedentes de esta propiedad por WhatsApp.</p>'

    blocks = []
    bullets = []

    def flush_bullets():
        if bullets:
            blocks.append('<ul class="list-disc pl-6 space-y-3 mb-4 text-gray-800">' + ''.join(bullets) + '</ul>')
            bullets.clear()

    for raw_line in cleaned.split('\n'):
        line = raw_line.strip()
        if not line:
            continue

        bullet_match = re.match(r'^(?:[•\*\-✅✔👉]+|\d+\.)\s*(.+)$', line)
        if bullet_match:
            item_text = strip_leading_decor(bullet_match.group(1).strip()) or bullet_match.group(1).strip()
            bullets.append(format_bullet_item(item_text))
            continue

        if is_subheading(line):
            flush_bullets()
            heading = strip_leading_decor(line).rstrip(':').strip()
            blocks.append(f'<h3 class="text-lg font-bold text-blue-900 mt-6 mb-2">{esc(heading)}</h3>')
            continue

        labeled_match = re.match(r'^([^:¿?!]{2,52}):\s+(.+)$', line)
        if labeled_match:
            label_clean = strip_leading_decor(labeled_match.group(1))
            val_clean = labeled_match.group(2).strip()
            if label_clean and not re.match(r'^(?:Si\s|Propiedades|Agenda|Contáctanos|Contactanos|Valor\s+de\s+inversión|Precio\s+de\s+venta|Valor\s+total)', label_clean, re.IGNORECASE):
                bullets.append(f'<li><strong class="font-bold text-gray-900">{esc(label_clean)}:</strong> {esc(val_clean)}</li>')
                continue

        if re.match(r'^OPCI[ÓO]N\s+[AB]\b', line, re.IGNORECASE):
            bullets.append(format_bullet_item(line))
            continue

        flush_bullets()
        blocks.append(f'<p class="leading-7 text-gray-800 mb-4">{esc(line)}</p>')

    flush_bullets()
    return ''.join(blocks)


def parse_clp_price(price_str):
    digits = re.sub(r'[^\d]', '', str(price_str or ''))
    if not digits:
        return None
    val = int(digits)
    return val if val > 0 else None


def schema_availability(p):
    st = normalized(p.get('estado') or ('vendida' if p.get('disponible') is False else 'disponible'))
    if 'vendid' in st:
        return 'https://schema.org/SoldOut'
    if 'reserv' in st:
        return 'https://schema.org/LimitedAvailability'
    return 'https://schema.org/InStock'


def can_visit(p):
    return normalized(p.get('estado') or ('vendida' if p.get('disponible') is False else 'disponible')) == 'disponible' and p.get('disponible') is not False


def contact(p):
    action = 'agendar una visita para ' if can_visit(p) else 'consultar por '
    return 'https://wa.me/56989296908?text=' + quote('Hola, quiero ' + action + name(p) + '. ' + ORIGIN + path(p))


def images(p):
    return list(dict.fromkeys(u for u in [p.get('imagenUrl'), *p.get('galeria', [])] if u and u.startswith('https://')))


def render_picture(url, alt, attrs):
    stem = Path(urlparse(url).path).stem
    webp = webp_files.get(stem)
    img_tag = f'<img src="{esc(url)}" alt="{esc(alt)}" {attrs}>'
    if webp:
        return f'<picture><source srcset="{esc(webp)}" type="image/webp">{img_tag}</picture>'
    return img_tag


def card(p, locations):
    img = images(p)
    ubicacion = str(p.get('ubicacion') or '').strip()
    alt = f'{name(p)} — {ubicacion}' if ubicacion else name(p)
    image_inner = render_picture(img[0], alt, 'width="800" height="600" loading="lazy" decoding="async" class="w-full property-photo"') if img else ''
    image = f'<a href="{path(p)}">{image_inner}</a>' if img else ''
    specs_text = format_specs(p)
    return (
        f'<article class="bg-white rounded-2xl shadow-md overflow-hidden flex flex-col">{image}'
        f'<div class="p-5 flex flex-col flex-grow">'
        f'<p class="text-sm font-bold text-blue-900 mb-2">{esc(p.get("estado", "Consultar").upper())}</p>'
        f'<h3 class="text-xl font-bold text-blue-900 mb-2"><a class="underline decoration-1 underline-offset-4" href="{path(p)}">{esc(name(p))}</a></h3>'
        f'<p class="text-gray-700 text-sm mb-3">{esc(locations.get(str(p["id"]), p.get("ubicacion")))}</p>'
        f'<p class="text-sm mb-3">{esc(specs_text)}</p>'
        f'<p class="text-2xl font-black text-blue-900 mt-auto">{esc(p.get("precio", "Consultar"))}</p>'
        f'<div class="flex flex-wrap gap-3 mt-4">'
        f'<a class="bg-blue-900 text-white px-4 py-2 rounded-lg font-bold" href="{path(p)}">Ver ficha</a>'
        f'<a class="bg-green-700 text-white px-4 py-2 rounded-lg font-bold" href="{contact(p)}" target="_blank" rel="noopener noreferrer">{"Agendar visita" if can_visit(p) else "Consultar disponibilidad"}</a>'
        f'</div></div></article>'
    )


def catalog(rows, filter_name=''):
    locations = {'1794522377104': 'Parcelas a cerca de 1 km del límite urbano de Collipulli, camino a San Andrés'} if filter_name == 'collipulli' else {}
    page_config = {**config_data, 'cardLocations': locations} if locations else config_data
    return (
        f'<p id="catalog-status" class="catalog-status" role="status" data-nosnippet>Publicaciones consultadas el {today}. Confirma precio y disponibilidad directamente.</p>'
        f'<div id="propiedades-container" data-filter="{filter_name}" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">'
        + ''.join(card(p, locations) for p in rows)
        + '</div>'
        + '<script type="application/json" id="catalog-config">' + dump(page_config)
        + '</script><script src="/assets/catalog.js" defer></script>'
    )


def breadcrumb_for(p):
    comuna, tipo, _ = classification(p)
    items = [('Inicio', ORIGIN + '/')]
    if comuna == 'collipulli' and tipo == 'casa':
        items.append(('Casas en Collipulli', ORIGIN + '/casas-collipulli.html'))
    elif comuna == 'collipulli':
        items.append(('Propiedades en Collipulli', ORIGIN + '/propiedades-collipulli.html'))
    elif comuna == 'angol' and tipo in ('parcela', 'predio', 'terreno'):
        items.append(('Parcelas en Angol', ORIGIN + '/parcelas-angol.html'))
    elif comuna == 'angol':
        items.append(('Propiedades en Angol', ORIGIN + '/propiedades-angol.html'))
    items.append((name(p), ORIGIN + path(p)))
    return items


(ROOT / 'propiedades').mkdir(exist_ok=True)
active_stems = set(slugs_by_id.values()) | set(ids)
for previous in (ROOT / 'propiedades').glob('*.html'):
    if previous.stem not in active_stems:
        previous.write_text(
            '<!doctype html><html lang="es"><head><link rel="icon" type="image/jpeg" sizes="150x150" href="/assets/favicon.jpg"><link rel="shortcut icon" href="/favicon.ico"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,follow"><title>Publicación no disponible | Propiedades Collipulli</title><link rel="stylesheet" href="/assets/site.css"></head><body class="p-8 bg-gray-100"><h1 class="text-3xl font-bold mb-4">Publicación no disponible</h1><p>Esta publicación ya no figura en el catálogo.</p><a class="underline text-blue-900" href="/#propiedades">Ver propiedades actuales</a></body></html>',
            encoding='utf-8',
        )

redirect_lines = []
cf_csv_lines = ['source_url,target_url,status_code,preserve_query_string']

for p in properties:
    pid = str(p['id'])
    target_rel = path(p)
    url = ORIGIN + target_rel
    old_rel = legacy_path(p)
    old_url = ORIGIN + old_rel
    redirect_lines.append(f'{old_rel} {target_rel} 301!')
    cf_csv_lines.append(f'{old_url},{url},301,false')

    # HTML redirect stub at legacy numeric path for static hosts like GitHub Pages.
    stub_html = (
        f'<!doctype html><html lang="es-CL"><head>'
        f'<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="robots" content="noindex,follow">'
        f'<title>Redirigiendo a {esc(name(p))} | Propiedades Collipulli</title>'
        f'<link rel="canonical" href="{url}">'
        f'<meta http-equiv="refresh" content="0; url={target_rel}">'
        f'<script>window.location.replace({dump(target_rel)});</script>'
        f'</head><body>'
        f'<p>Esta propiedad ahora está en <a href="{target_rel}">{esc(name(p))}</a>.</p>'
        f'</body></html>'
    )
    (ROOT / old_rel.lstrip('/')).write_text(stub_html, encoding='utf-8')

    map_info = map_for(p)
    property_config = detail_config({pid: map_info} if map_info else {})
    specs_meta = format_specs(p, separator=', ', for_meta=True)
    specs_visible = format_specs(p)
    ubicacion_str = str(p.get('ubicacion') or '').strip()
    meta_parts = [p.get('precio', 'Consultar precio'), ubicacion_str, specs_meta, 'Consulta disponibilidad y coordina una visita.']
    description = '. '.join(part.rstrip('.') for part in meta_parts if part) + '.'

    cleaned_desc = clean_description_text(p.get('descripcion', ''))
    desc_html = format_description_html(p.get('descripcion', ''))
    gallery_urls = images(p)
    cover = gallery_urls[0] if gallery_urls else ''

    listing = {
        '@type': 'RealEstateListing',
        '@id': url + '#publicacion',
        'url': url,
        'name': name(p),
        'description': cleaned_desc,
        'inLanguage': 'es-CL',
        'publisher': {'@id': ORIGIN + '/#negocio'},
        'image': gallery_urls,
    }
    if ubicacion_str:
        listing['contentLocation'] = {'@type': 'Place', 'name': ubicacion_str}
    price_num = parse_clp_price(p.get('precio'))
    if price_num is not None:
        listing['offers'] = {
            '@type': 'Offer',
            'price': price_num,
            'priceCurrency': 'CLP',
            'availability': schema_availability(p),
            'url': url,
        }

    bc_items = breadcrumb_for(p)
    bc_schema = {
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': idx, 'name': label, 'item': item_url}
            for idx, (label, item_url) in enumerate(bc_items, 1)
        ],
    }
    bc_nav_links = []
    for idx, (label, item_url) in enumerate(bc_items):
        if idx < len(bc_items) - 1:
            rel_href = urlparse(item_url).path or '/'
            bc_nav_links.append(f'<a href="{esc(rel_href)}" class="underline text-blue-900">{esc(label)}</a>')
        else:
            bc_nav_links.append(f'<span>{esc(label)}</span>')
    bc_nav_html = ' / '.join(bc_nav_links)

    schema = {'@context': 'https://schema.org', '@graph': [listing, bc_schema]}
    total_imgs = len(gallery_urls)
    loc_label = f' en {ubicacion_str}' if ubicacion_str else ''
    gallery_items = []
    for i, u in enumerate(gallery_urls):
        alt_text = f'{name(p)}{loc_label} — vista principal' if i == 0 else f'{name(p)}{loc_label} — foto {i + 1} de {total_imgs}'
        load_attr = 'loading="lazy"' if i else 'fetchpriority="high"'
        pic = render_picture(u, alt_text, f'width="1000" height="750" {load_attr} decoding="async" class="w-full property-photo rounded-xl"')
        gallery_items.append(f'<a href="{esc(u)}" target="_blank" rel="noopener noreferrer">{pic}</a>')

    gallery = (gallery_items[0] if gallery_items else '') + (
        '<details class="md:col-span-2"><summary class="cursor-pointer font-bold text-blue-900 p-4 bg-gray-100 rounded-xl">Ver todas las fotografías ('
        + str(len(gallery_items))
        + ')</summary><div class="grid md:grid-cols-3 gap-4 mt-4">'
        + ''.join(gallery_items[1:])
        + '</div></details>'
        if len(gallery_items) > 1
        else ''
    )
    videos = ''.join(
        f'<video controls preload="none" class="w-full rounded-xl mt-6"><source src="{esc(u)}" type="video/mp4"></video>'
        for u in p.get('videos', [])
        if u.startswith('https://')
    )
    og_image_alt = f'<meta property="og:image:alt" content="{esc(name(p))}">' if cover else ''
    page = (
        f'<!doctype html><html lang="es-CL"><head>'
        f'<link rel="icon" type="image/jpeg" sizes="150x150" href="/assets/favicon.jpg">'
        f'<link rel="shortcut icon" href="/favicon.ico">'
        f'<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{esc(name(p))} | Propiedades Collipulli</title>'
        f'<meta name="description" content="{esc(description)}">'
        f'<meta name="robots" content="index,follow,max-image-preview:large">'
        f'<link rel="canonical" href="{url}">'
        f'<meta property="og:type" content="website">'
        f'<meta property="og:site_name" content="Propiedades Collipulli">'
        f'<meta property="og:title" content="{esc(name(p))} | Propiedades Collipulli">'
        f'<meta property="og:description" content="{esc(description)}">'
        f'<meta property="og:url" content="{url}">'
        f'<meta property="og:image" content="{esc(cover)}">{og_image_alt}'
        f'<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{esc(name(p))} | Propiedades Collipulli">'
        f'<meta name="twitter:description" content="{esc(description)}">'
        f'<meta name="twitter:image" content="{esc(cover)}">'
        f'<link rel="stylesheet" href="/assets/site.css">'
        f'<script type="application/ld+json" id="property-schema">{dump(schema)}</script>'
        f'</head><body class="bg-gray-100 text-gray-800">'
        f'<nav class="bg-blue-900 text-white p-4"><div class="max-w-6xl mx-auto flex flex-wrap justify-between gap-4"><a href="/" class="text-xl font-bold">Propiedades Collipulli</a><a class="underline" href="/#propiedades">Volver al catálogo</a></div></nav>'
        f'<main class="max-w-6xl mx-auto p-4 py-8">'
        f'<nav aria-label="Ruta de navegación" class="mb-4 text-sm">{bc_nav_html}</nav>'
        f'<p id="catalog-status" class="catalog-status" role="status" data-nosnippet>Publicación consultada el {today}. Confirma precio y disponibilidad directamente.</p>'
        f'<div id="property-detail" data-property-id="{pid}"><article class="bg-white rounded-3xl shadow-md p-5 md:p-8">'
        f'<p class="text-blue-900 font-bold mb-3">{esc(p.get("estado", "Consultar").upper())}</p>'
        f'<h1 class="text-3xl md:text-4xl font-black text-blue-900 mb-4">{esc(name(p))}</h1>'
        f'<p class="text-gray-700 mb-3">{esc(p.get("ubicacion"))}</p>'
        f'<p class="text-3xl font-bold text-blue-900 mb-3">{esc(p.get("precio", "Consultar"))}</p>'
        f'<p class="mb-6">{esc(specs_visible)}</p>'
        f'<a class="inline-block bg-green-700 text-white px-5 py-3 rounded-xl font-bold mb-6" href="{contact(p)}" target="_blank" rel="noopener noreferrer">{"Agendar visita por WhatsApp" if can_visit(p) else "Consultar disponibilidad por WhatsApp"}</a>'
        f'{map_section(map_info)}'
        f'<div class="grid md:grid-cols-2 gap-4 mb-8">{gallery}</div>'
        f'<h2 class="text-2xl font-bold text-blue-900 mb-4">Características de la propiedad</h2>'
        f'<div class="property-description space-y-4">{desc_html}</div>'
        f'{videos}'
        f'<p class="text-sm text-gray-600 mt-8">Precio, disponibilidad y antecedentes sujetos a confirmación directa antes de coordinar una visita.</p>'
        f'<nav class="flex flex-wrap gap-4 mt-6" aria-label="Compartir propiedad">'
        f'<a class="underline text-blue-900" href="https://wa.me/?text={quote(name(p) + " " + url)}" target="_blank" rel="noopener noreferrer">Compartir por WhatsApp</a>'
        f'<a class="underline text-blue-900" href="https://www.facebook.com/sharer/sharer.php?u={quote(url)}" target="_blank" rel="noopener noreferrer">Compartir en Facebook</a>'
        f'</nav></article></div>'
        f'<section class="mt-8"><h2 class="text-xl font-bold mb-3">Más propiedades y servicios</h2><div class="flex flex-wrap gap-4"><a href="/casas-collipulli.html" class="underline text-blue-900">Casas en Collipulli</a><a href="/parcelas-angol.html" class="underline text-blue-900">Parcelas en Angol</a><a href="/propiedades-collipulli.html" class="underline text-blue-900">Propiedades en Collipulli</a><a href="/vender-propiedad-collipulli.html" class="underline text-blue-900">Publicar una propiedad</a></div></section>'
        f'</main><footer class="bg-gray-800 text-gray-300 text-center p-6">Propiedades Collipulli · <a href="tel:+56989296908" class="underline">+56 9 8929 6908</a></footer>'
        f'{property_config}</body></html>'
    )
    (ROOT / target_rel.lstrip('/')).write_text(page, encoding='utf-8')

(ROOT / '_redirects').write_text('\n'.join(redirect_lines) + '\n', encoding='utf-8')
(ROOT / 'docs').mkdir(exist_ok=True)
(ROOT / 'docs' / 'cloudflare-301-redirects.csv').write_text('\n'.join(cf_csv_lines) + '\n', encoding='utf-8')

# Replace marker blocks only; repeated builds are deterministic for the same date/data.
index = ROOT / 'index.html'
text = index.read_text(encoding='utf-8')
if '<!-- catalog-start -->' in text:
    text = re.sub(r'<!-- catalog-start -->.*?<!-- catalog-end -->', '<!-- catalog-start -->' + catalog(properties) + '<!-- catalog-end -->', text, flags=re.S)
else:
    text = re.sub(r'<div id="propiedades-container".*?<\/div>\s*<\/div>', '<!-- catalog-start -->' + catalog(properties) + '<!-- catalog-end -->', text, count=1, flags=re.S)
index.write_text(text, encoding='utf-8')

for filename, filter_name in [('casas-collipulli.html', 'casas-collipulli'), ('parcelas-angol.html', 'parcelas-angol'), ('propiedades-angol.html', 'angol'), ('propiedades-collipulli.html', 'collipulli')]:
    rows = [p for p in properties if matches(p, filter_name)]
    file = ROOT / filename
    text = file.read_text(encoding='utf-8')
    block = '<section id="catalogo" class="mt-8" aria-label="Publicaciones del catálogo"><h2 class="text-2xl font-bold text-blue-900 mb-4">Publicaciones para consultar</h2>' + catalog(rows, filter_name) + '</section>'
    if '<!-- catalog-start -->' in text:
        text = re.sub(r'<!-- catalog-start -->.*?<!-- catalog-end -->', '<!-- catalog-start -->' + block + '<!-- catalog-end -->', text, flags=re.S)
    else:
        text = text.replace('</main>', '<!-- catalog-start -->' + block + '<!-- catalog-end --></main>')
    file.write_text(text, encoding='utf-8')

# Keep legacy shared links working and consolidate them onto the new indexable URL.
legacy = ROOT / 'propiedad.html'
text = legacy.read_text(encoding='utf-8')
text = re.sub(r'<!-- catalog-start -->.*?<!-- catalog-end -->', '', text, flags=re.S)
text = text.replace('</body>', '<!-- catalog-start -->' + detail_config({id_: maps[id_] for id_ in ids if id_ in maps}) + '<!-- catalog-end --></body>')
legacy.write_text(text, encoding='utf-8')

def is_indexable_root_page(filepath):
    if filepath.name in ['admin.html', 'login.html', 'propiedad.html', '404.html']:
        return False
    content = filepath.read_text(encoding='utf-8')
    robots_match = re.search(r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']*)["\']', content, re.IGNORECASE)
    if robots_match and 'noindex' in robots_match.group(1).lower():
        return False
    return True


pages = [f for f in ROOT.glob('*.html') if is_indexable_root_page(f)]
urls = [ORIGIN + ('/' if f.name == 'index.html' else '/' + f.name) for f in sorted(pages)] + [ORIGIN + path(p) for p in properties]
# Omit lastmod rather than invent a modification date for unchanged pages.
xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join('  <url><loc>' + esc(url) + '</loc></url>\n' for url in urls) + '</urlset>\n'
(ROOT / 'sitemap.xml').write_text(xml, encoding='utf-8')
print(f'Generated {len(properties)} property pages + {len(properties)} redirect stubs; sitemap contains {len(urls)} URLs.')

