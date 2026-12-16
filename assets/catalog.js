/* Public catalog enhancement. The initial HTML remains readable without JavaScript. */
(() => {
  'use strict';
  const origin = 'https://propiedadescollipulli.cl';
  const source = 'https://propiedades-collipulli-assets.s3.amazonaws.com/data/propiedades.json';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const safeURL = value => { try { const u = new URL(value); return u.protocol === 'https:' ? u.href : ''; } catch { return ''; } };
  const normalized = value => String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const config = JSON.parse(document.getElementById('catalog-config')?.textContent || '{}');
  const knownIds = config.ids || [];
  const slugs = config.slugs || {};
  const webpMap = config.webp || {};

  const path = id => {
    const key = String(id);
    if (slugs[key]) return `/propiedades/${encodeURIComponent(slugs[key])}.html`;
    if (knownIds.includes(key)) return `/propiedades/${encodeURIComponent(key)}.html`;
    return `/propiedad.html?id=${encodeURIComponent(key)}`;
  };
  const title = p => config.titles?.[String(p.id)] || p.titulo || 'Propiedad';
  const state = p => p.estado || (p.disponible === false ? 'vendida' : 'disponible');
  const photo = p => safeURL(p.imagenUrl) || (p.galeria || []).map(safeURL).find(Boolean) || '';
  const canVisit = p => normalized(state(p)) === 'disponible' && p.disponible !== false;
  const contact = p => `https://wa.me/56989296908?text=${encodeURIComponent(`Hola, quiero ${canVisit(p) ? 'agendar una visita para' : 'consultar por'} ${title(p)}. ${origin}${path(p.id)}`)}`;

  function classify(p) {
    const saved = config.facets?.[String(p.id)] || {};
    const text = normalized(`${p.titulo || ''} ${p.ubicacion || ''}`);
    const comuna = normalized(p.comuna || saved.comuna) || ['collipulli','angol','victoria','ercilla','renaico','cholchol'].find(c => new RegExp(`\\b${c}\\b`).test(text)) || '';
    const tipo = normalized(p.tipo || saved.tipo) || ['parcela','predio','terreno','casa'].find(t => new RegExp(`\\b${t}s?\\b`).test(text)) || '';
    const operacion = normalized(p.operacion) || (/\b(arriendo|arrendar|alquiler)\b/.test(text) ? 'arriendo' : normalized(saved.operacion)) || (/\b(venta|vender)\b/.test(text) ? 'venta' : '');
    return { comuna, tipo, operacion };
  }

  function matches(p, filter) {
    if (!filter) return true;
    const { comuna, tipo, operacion } = classify(p);
    if (filter === 'casas-collipulli') return comuna === 'collipulli' && tipo === 'casa' && operacion === 'venta';
    if (filter === 'parcelas-angol') return comuna === 'angol' && ['parcela','predio','terreno'].includes(tipo) && operacion === 'venta';
    if (filter === 'collipulli' || filter === 'angol') return comuna === filter;
    return false;
  }

  const toInt = value => {
    if (value === null || value === undefined || typeof value === 'boolean' || String(value).trim() === '') return null;
    const n = Number.parseInt(String(value).trim(), 10);
    return Number.isFinite(n) ? n : null;
  };

  function extractSurface(p) {
    const saved = config.facets?.[String(p.id)] || {};
    if (p.superficie) return String(p.superficie).trim();
    if (saved.superficie) return String(saved.superficie).trim();
    const haystack = `${p.titulo || ''} ${p.descripcion || ''}`;
    const m = haystack.match(/(\d[\d.,]*\s*(?:m²|m2|hectáreas|hectareas|ha)\b)/i);
    return m ? m[1].replace(/\bm2\b/i, 'm²') : '';
  }

  function isLandWithoutHouse(p) {
    const saved = config.facets?.[String(p.id)] || {};
    if (saved.sinCasa === true || p.sinCasa === true) return true;
    const dorms = toInt(p.dormitorios);
    const banos = toInt(p.banos);
    if (dorms !== null && dorms <= 0 && banos !== null && banos <= 0) return true;
    const { tipo } = classify(p);
    if (['terreno', 'parcela', 'predio'].includes(tipo) && dorms !== null && dorms <= 0) return true;
    return false;
  }

  const pluralEs = (n, singular, plural) => `${n} ${n === 1 ? singular : plural}`;

  function formatSpecs(p, separator = ' · ', forMeta = false) {
    if (isLandWithoutHouse(p)) {
      const surface = extractSurface(p);
      if (surface) return forMeta ? `Superficie: ${surface}` : `Terreno · Superficie: ${surface}`;
      return forMeta ? 'Terreno' : 'Terreno · Superficie por confirmar';
    }
    const parts = [];
    const dorms = toInt(p.dormitorios);
    const banos = toInt(p.banos);
    if (dorms !== null && dorms > 0) parts.push(pluralEs(dorms, 'dormitorio', 'dormitorios'));
    if (banos !== null && banos > 0) parts.push(pluralEs(banos, 'baño', 'baños'));
    if (parts.length) return parts.join(separator);
    return forMeta ? '' : 'Características por confirmar';
  }

  function cleanDescriptionText(raw) {
    const text = String(raw || '')
      .replace(/\r\n?/g, '\n')
      .replace(/\s*\(\s*Key\s+Feature\s*\)/gi, '')
      .replace(/EL\s+[“"]?QUICK\s+WIN[”"]?\s*:/gi, 'VENTAJA INMEDIATA:')
      .replace(/\bQuick\s+Win\b/gi, 'Ventaja inmediata')
      .replace(/\(\s*Estado\s+[“"]?As-Is[”"]?\s*\)/gi, '(Estado actual)')
      .replace(/\bAs-Is\b/gi, 'en su estado actual')
      .replace(/[“"]Off-Grid[”"]/gi, 'autosustentables')
      .replace(/\bOff-Grid\b/gi, 'autosustentables')
      .replace(/\$(\d[\d.]*\s*m2\b)/gi, '$1')
      .replace(/\bm2\b/g, 'm²')
      .replace(/\bPaisajismo\s+Maduros\b/g, 'Paisajismo Maduro');
    return text
      .split('\n')
      .map(l => l.trim())
      .filter(l => l && !/^_+$/.test(l) && !/^(?:#[^\s#]+\s*)+$/.test(l))
      .map(l => l.replace(/[ \t]+/g, ' '))
      .join('\n');
  }

  const stripLeadingDecor = line => line.replace(/^[\s•\*\-✅✔👉📍💧🍎🏡🏠🏗️💰✨📩]+/u, '').trim();
  const knownSubheadings = new Set([
    'caracteristicas principales de la propiedad',
    'infraestructura y areas verdes',
    'ubicacion y conectividad',
    'caracteristicas de la propiedad',
    '¿por que elegir esta propiedad?',
    '¿por que esta propiedad?',
  ]);

  function isSubheading(line) {
    const plain = stripLeadingDecor(line);
    if (!plain) return false;
    const norm = normalized(plain).replace(/:+$/, '');
    if (knownSubheadings.has(norm)) return true;
    if (
      plain.length <= 75 &&
      plain.endsWith(':') &&
      !/^(?:OPCI[ÓO]N\s+[AB]|PRECIO|VALOR|UBICACI[ÓO]N|TIPO|ROL|FORMA|SUPERFICIE|AGUA|ELECTRICIDAD|EXTRAS|CONECTIVIDAD|VIVIENDA|BODEGA|TERRENO|PISCINA|CAPACIDAD|RESIDENCIA|ESPACIOS|INDEPENDENCIA|CLIMATIZACI[ÓO]N|PAISAJISMO|INSTALACIONES)\b/i.test(plain) &&
      plain.split(/\s+/).length >= 2
    ) {
      return true;
    }
    return false;
  }

  function formatBulletItem(text) {
    const m = text.match(/^([^:]{2,55}):\s+(.+)$/);
    if (m && !m[1].trim().startsWith('¿')) {
      return `<li><strong class="font-bold text-gray-900">${esc(m[1].trim())}:</strong> ${esc(m[2].trim())}</li>`;
    }
    return `<li>${esc(text)}</li>`;
  }

  function formatDescriptionHtml(raw) {
    const cleaned = cleanDescriptionText(raw);
    if (!cleaned) {
      return '<p class="leading-7 text-gray-800 mb-4">Consulta los antecedentes de esta propiedad por WhatsApp.</p>';
    }
    const blocks = [];
    let bullets = [];
    const flushBullets = () => {
      if (bullets.length) {
        blocks.push(`<ul class="list-disc pl-6 space-y-3 mb-4 text-gray-800">${bullets.join('')}</ul>`);
        bullets = [];
      }
    };
    for (const line of cleaned.split('\n')) {
      const bulletMatch = line.match(/^(?:[•\*\-✅✔👉]+|\d+\.)\s*(.+)$/);
      if (bulletMatch) {
        const itemText = stripLeadingDecor(bulletMatch[1].trim()) || bulletMatch[1].trim();
        bullets.push(formatBulletItem(itemText));
        continue;
      }
      if (isSubheading(line)) {
        flushBullets();
        const heading = stripLeadingDecor(line).replace(/:+$/, '').trim();
        blocks.push(`<h3 class="text-lg font-bold text-blue-900 mt-6 mb-2">${esc(heading)}</h3>`);
        continue;
      }
      const labeledMatch = line.match(/^([^:¿?!]{2,52}):\s+(.+)$/);
      if (labeledMatch) {
        const labelClean = stripLeadingDecor(labeledMatch[1]);
        const valClean = labeledMatch[2].trim();
        if (labelClean && !/^(?:Si\s|Propiedades|Agenda|Contáctanos|Contactanos|Valor\s+de\s+inversión|Precio\s+de\s+venta|Valor\s+total)/i.test(labelClean)) {
          bullets.push(`<li><strong class="font-bold text-gray-900">${esc(labelClean)}:</strong> ${esc(valClean)}</li>`);
          continue;
        }
      }
      if (/^OPCI[ÓO]N\s+[AB]\b/i.test(line)) {
        bullets.push(formatBulletItem(line));
        continue;
      }
      flushBullets();
      blocks.push(`<p class="leading-7 text-gray-800 mb-4">${esc(line)}</p>`);
    }
    flushBullets();
    return blocks.join('');
  }

  function renderPicture(url, alt, attrs) {
    let stem = '';
    try {
      const parts = new URL(url).pathname.split('/');
      const file = parts[parts.length - 1] || '';
      stem = file.replace(/\.[^.]+$/, '');
    } catch { stem = ''; }
    const webp = stem && webpMap[stem] ? webpMap[stem] : '';
    const imgTag = `<img src="${esc(url)}" alt="${esc(alt)}" ${attrs}>`;
    return webp ? `<picture><source srcset="${esc(webp)}" type="image/webp">${imgTag}</picture>` : imgTag;
  }

  const card = p => {
    const cover = photo(p);
    const ubicacion = String(p.ubicacion || '').trim();
    const alt = ubicacion ? `${title(p)} — ${ubicacion}` : title(p);
    const pic = cover ? renderPicture(cover, alt, 'width="800" height="600" loading="lazy" decoding="async" class="w-full property-photo"') : '';
    return `<article class="bg-white rounded-2xl shadow-md overflow-hidden flex flex-col">
    ${pic ? `<a href="${path(p.id)}">${pic}</a>` : ''}
    <div class="p-5 flex flex-col flex-grow"><p class="text-sm font-bold text-blue-900 mb-2">${esc(state(p).toUpperCase())}</p>
    <h3 class="text-xl font-bold text-blue-900 mb-2"><a href="${path(p.id)}" class="underline decoration-1 underline-offset-4">${esc(title(p))}</a></h3>
    <p class="text-gray-700 text-sm mb-3">${esc(config.cardLocations?.[String(p.id)] || p.ubicacion)}</p><p class="text-sm mb-3">${esc(formatSpecs(p))}</p>
    <p class="text-2xl font-black text-blue-900 mt-auto">${esc(p.precio || 'Consultar precio')}</p>
    <div class="flex flex-wrap gap-3 mt-4"><a class="bg-blue-900 text-white px-4 py-2 rounded-lg font-bold" href="${path(p.id)}">Ver ficha</a><a class="bg-green-700 text-white px-4 py-2 rounded-lg font-bold" href="${contact(p)}" target="_blank" rel="noopener noreferrer">${canVisit(p) ? 'Agendar visita' : 'Consultar disponibilidad'}</a></div></div></article>`;
  };

  function updateMeta(p) {
    const canonical = origin + path(p.id);
    const ubicacion = String(p.ubicacion || '').trim();
    const specsMeta = formatSpecs(p, ', ', true);
    const parts = [p.precio || 'Precio a consultar', ubicacion, specsMeta, 'Consulta disponibilidad y coordina una visita'].filter(Boolean);
    const description = parts.map(s => s.replace(/\.+$/, '')).join('. ') + '.';
    document.title = `${title(p)} | Propiedades Collipulli`;
    const cover = photo(p);
    for (const [selector, value] of [
      ['meta[name="description"]', description],
      ['meta[property="og:title"]', document.title],
      ['meta[property="og:description"]', description],
      ['meta[property="og:image"]', cover],
      ['meta[property="og:url"]', canonical],
      ['meta[name="twitter:title"]', document.title],
      ['meta[name="twitter:description"]', description],
      ['meta[name="twitter:image"]', cover],
    ]) {
      document.querySelector(selector)?.setAttribute('content', value);
    }
    let canonicalLink = document.querySelector('link[rel="canonical"]');
    if (!canonicalLink) { canonicalLink = document.createElement('link'); canonicalLink.rel = 'canonical'; document.head.append(canonicalLink); }
    canonicalLink.href = canonical;
  }

  function mapSection(p) {
    const location = config.maps?.[String(p.id)];
    if (!location || !['address','area'].includes(location.kind) || !location.query || !location.match) return '';
    const evidence = normalized([p.titulo, p.ubicacion, p.descripcion].join(' ')).replace(/[^a-z0-9]+/g, ' ').trim();
    if (!(' ' + evidence + ' ').includes(' ' + location.match + ' ')) return '';
    const approx = location.kind === 'area';
    const heading = approx ? 'Ubicación aproximada' : 'Ubicación';
    const note = approx ? 'El mapa muestra el sector o un punto de referencia, no la entrada a la propiedad. Consulta cómo llegar antes de tu visita.' : 'Busca la dirección publicada. Confirma el punto exacto antes de tu visita.';
    const href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(location.query);
    return `<section class="mb-6" aria-label="${heading}"><p class="text-sm font-bold text-blue-900 mb-2">${heading}</p><a class="inline-block bg-blue-900 text-white px-5 py-3 rounded-xl font-bold" href="${esc(href)}" target="_blank" rel="noopener noreferrer">Ver en Google Maps</a><p class="text-sm text-gray-700 mt-4">${note}</p></section>`;
  }

  function parseClpPrice(priceStr) {
    const digits = String(priceStr || '').replace(/[^\d]/g, '');
    if (!digits) return null;
    const val = Number.parseInt(digits, 10);
    return Number.isFinite(val) && val > 0 ? val : null;
  }

  function schemaAvailability(p) {
    const st = normalized(state(p));
    if (st.includes('vendid')) return 'https://schema.org/SoldOut';
    if (st.includes('reserv')) return 'https://schema.org/LimitedAvailability';
    return 'https://schema.org/InStock';
  }

  function detail(p) {
    const gallery = [...new Set([photo(p), ...(p.galeria || []).map(safeURL)])].filter(Boolean);
    const ubicacion = String(p.ubicacion || '').trim();
    const locLabel = ubicacion ? ` en ${ubicacion}` : '';
    const totalImgs = gallery.length;
    return `<article class="bg-white rounded-3xl shadow-md p-5 md:p-8"><p class="text-blue-900 font-bold mb-3">${esc(state(p).toUpperCase())}</p>
      <h1 class="text-3xl md:text-4xl font-black text-blue-900 mb-4">${esc(title(p))}</h1><p class="text-gray-700 mb-3">${esc(p.ubicacion)}</p>
      <p class="text-3xl font-bold text-blue-900 mb-3">${esc(p.precio || 'Consultar precio')}</p><p class="mb-6">${esc(formatSpecs(p))}</p>
      <a class="inline-block bg-green-700 text-white px-5 py-3 rounded-xl font-bold mb-6" href="${contact(p)}" target="_blank" rel="noopener noreferrer">${canVisit(p) ? 'Agendar visita por WhatsApp' : 'Consultar disponibilidad por WhatsApp'}</a>
      ${mapSection(p)}
      <div class="grid md:grid-cols-2 gap-4 mb-8">${gallery.slice(0,1).map(u => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${renderPicture(u, `${title(p)}${locLabel} — vista principal`, 'width="1000" height="750" fetchpriority="high" decoding="async" class="w-full property-photo rounded-xl"')}</a>`).join('')}${gallery.length > 1 ? `<details class="md:col-span-2"><summary class="cursor-pointer font-bold text-blue-900 p-4 bg-gray-100 rounded-xl">Ver todas las fotografías (${gallery.length})</summary><div class="grid md:grid-cols-3 gap-4 mt-4">${gallery.slice(1).map((u,i) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${renderPicture(u, `${title(p)}${locLabel} — foto ${i+2} de ${totalImgs}`, 'width="1000" height="750" loading="lazy" decoding="async" class="w-full property-photo rounded-xl"')}</a>`).join('')}</div></details>` : ''}</div>
      <h2 class="text-2xl font-bold text-blue-900 mb-4">Características de la propiedad</h2><div class="property-description space-y-4">${formatDescriptionHtml(p.descripcion)}</div>
      ${(p.videos || []).map(safeURL).filter(Boolean).map(u => `<video controls preload="none" class="w-full rounded-xl mt-6"><source src="${esc(u)}" type="video/mp4">Tu navegador no puede reproducir este video.</video>`).join('')}
      <p class="text-sm text-gray-600 mt-8">Precio, disponibilidad y antecedentes sujetos a confirmación directa antes de coordinar una visita.</p>
      <nav class="flex flex-wrap gap-4 mt-6" aria-label="Compartir propiedad"><a class="underline text-blue-900" target="_blank" rel="noopener noreferrer" href="https://wa.me/?text=${encodeURIComponent(title(p)+' '+origin+path(p.id))}">Compartir por WhatsApp</a><a class="underline text-blue-900" target="_blank" rel="noopener noreferrer" href="https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(origin+path(p.id))}">Compartir en Facebook</a><a class="underline text-blue-900" href="/#propiedades">Volver al catálogo</a></nav></article>`;
  }

  async function refresh() {
    const status = document.getElementById('catalog-status');
    const container = document.getElementById('propiedades-container');
    const detailContainer = document.getElementById('property-detail');
    try {
      const response = await fetch(source, {signal: AbortSignal.timeout(12000), cache:'no-cache'});
      if (!response.ok) throw new Error('Catálogo no disponible');
      const rows = await response.json();
      if (!Array.isArray(rows) || rows.some(p => !p.id || typeof p.titulo !== 'string')) throw new Error('Catálogo inválido');
      if (container) {
        const filtered = rows.filter(p => matches(p, container.dataset.filter));
        container.innerHTML = filtered.length ? filtered.map(card).join('') : '<p class="col-span-full">No hay publicaciones que coincidan en este momento. Consulta alternativas por WhatsApp.</p>';
      }
      if (detailContainer) {
        const id = detailContainer.dataset.propertyId || new URLSearchParams(location.search).get('id');
        const property = rows.find(p => String(p.id) === String(id));
        if (property) {
          detailContainer.innerHTML = detail(property); updateMeta(property);
          document.querySelector('meta[name="robots"]')?.setAttribute('content','index,follow,max-image-preview:large');
          // The HTML snapshot contains structured data; update mutable facts from the source too.
          const structured = document.getElementById('property-schema');
          if (structured) {
            const graph = JSON.parse(structured.textContent);
            const listing = graph['@graph'].find(item => item['@type'] === 'RealEstateListing');
            if (listing) {
              listing.name = title(property);
              listing.description = cleanDescriptionText(property.descripcion || '');
              const priceNum = parseClpPrice(property.precio);
              if (priceNum !== null) {
                listing.offers = {
                  '@type': 'Offer',
                  price: priceNum,
                  priceCurrency: 'CLP',
                  availability: schemaAvailability(property),
                  url: origin + path(property.id),
                };
              } else {
                delete listing.offers;
              }
            }
            structured.textContent = JSON.stringify(graph);
          }
        } else {
          detailContainer.innerHTML = '<h1 class="text-3xl font-bold text-blue-900 mb-4">Publicación no disponible</h1><p>Esta publicación ya no figura en el catálogo actual.</p><a class="underline text-blue-900" href="/#propiedades">Ver propiedades actuales</a>';
          document.querySelector('meta[name="robots"]')?.setAttribute('content','noindex,follow');
          document.getElementById('property-schema')?.remove();
        }
      }
      if (status) {
        status.removeAttribute('data-offline-notice');
        status.removeAttribute('aria-label');
        status.setAttribute('data-nosnippet', '');
        status.textContent = 'Catálogo actualizado. Confirma precio y disponibilidad antes de coordinar una visita.';
      }
    } catch (error) {
      // Do not write offline warning text into DOM textContent so search snippets never index it.
      if (status) {
        const msg = 'No se pudo comprobar la última actualización. Se muestra la publicación guardada; confirma disponibilidad por WhatsApp.';
        status.textContent = '';
        status.setAttribute('data-nosnippet', '');
        status.setAttribute('data-offline-notice', msg);
        status.setAttribute('aria-label', msg);
      }
    }
  }
  refresh();
})();

