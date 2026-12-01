# Catálogo indexable de Propiedades Collipulli

Las publicaciones públicas de S3 siguen siendo la fuente de los datos. El administrador existente y los enlaces compartidos `propiedad.html?id=…` siguen funcionando.

Las fichas en `propiedades/` y los listados iniciales son HTML legible sin ejecutar JavaScript. Al abrirlos, `assets/catalog.js` consulta el catálogo público para actualizar datos y avisar si la publicación fue retirada. Si S3 falla, conserva la copia con su fecha y muestra el aviso offline mediante `data-offline-notice` + `data-nosnippet` sin escribirlo en el texto indexable del DOM. No se copian credenciales ni datos del administrador.

## Slugs descriptivos y redirecciones 301

- `seo-slugs.json` asigna una URL descriptiva estable (`/propiedades/<slug>.html`) a cada ID del catálogo. Si ingresa una propiedad nueva sin entrada manual en `seo-slugs.json`, `scripts/build-seo.py` genera un slug ASCII determinista terminado en su ID.
- Cada URL numérica antigua (`/propiedades/<id>.html`) conserva un archivo de redirección (`noindex,follow`, `<link rel="canonical">`, `meta refresh` y `location.replace`) para compatibilidad con GitHub Pages.
- Además, `scripts/build-seo.py` genera `_redirects` y `docs/cloudflare-301-redirects.csv` para configurar redirecciones HTTP `301` reales en Cloudflare Bulk Redirects.

## Después de agregar, modificar o retirar publicaciones

Regenerar y publicar las copias HTML para que también cambien los metadatos, las fichas nuevas, las redirecciones y el mapa del sitio:

```sh
python3 scripts/build-seo.py
npm ci
npm run build:css
python3 scripts/check-seo.py
```

Revisar los cambios y publicarlos por el mecanismo existente de GitHub Pages. No hay una sincronización programada ni una automatización que escriba en S3. `seo-titles.json` contiene títulos editoriales basados en los anuncios actuales; revisarlos si cambia el inmueble al que corresponde un identificador.

El sitemap contiene solo direcciones canónicas indexables (excluye páginas con `noindex`, stubs numéricos, `admin.html`, `login.html` y `propiedad.html`). No inventa fechas de última modificación. Si se retira una publicación, la siguiente generación retira su URL del sitemap y convierte su ficha antigua en un aviso no indexable que enlaza al catálogo.

## Clasificación, terrenos sin casa y optimización de imágenes

`catalog-facets.json` guarda comuna, tipo y operación revisados con las fichas públicas, además de `sinCasa` y `superficie` cuando corresponde (por ejemplo, predios o loteos sin vivienda construida). En propiedades sin casa, se ocultan dormitorios y baños y se muestra la superficie en m²/hectáreas tanto en las tarjetas como en la ficha y metadatos.

Al cambiar un inmueble o su operación, revisar `catalog-facets.json`, `seo-titles.json` y `seo-slugs.json`. La publicación de Villa Las Águilas indica Curaco, sin comuna explícita: no se asigna a Collipulli por suposición.

Las páginas comunales sin oferta publicada (`propiedades-victoria.html`, `propiedades-ercilla.html` y `propiedades-renaico.html`) mantienen `noindex,follow` hasta contar con stock activo para evitar indexar páginas sin inventario.

En `upload.js`, las fotografías nuevas subidas desde `admin.html` se redimensionan (máximo 1600 px) y se convierten automáticamente a formato **WebP** antes de subirse a S3. En `scripts/build-seo.py` y `assets/catalog.js`, si existen copias locales en `imagenes/webp/<stem>.webp`, se sirven mediante `<picture><source type="image/webp">`.

Comprobar además los filtros:

```sh
node scripts/test-catalog.cjs
node scripts/test-catalog-filters.cjs
```

## Ubicación pública en Google Maps

`property-maps.json` reúne referencias revisadas por ID. Agregar únicamente una dirección ya publicada o un sector/hito público y distinguir `address` de `area`. `match` es una frase en minúsculas sin acentos ni signos, presente en el título, ubicación o descripción públicos; si no coincide, no se muestra el enlace en la ficha actualizada. Después de cambiar una referencia, regenerar las fichas. El enlace abre una búsqueda de Google Maps, no certifica coordenadas ni usa una clave de API.
