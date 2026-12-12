const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const script = readFileSync(require('node:path').join(__dirname,'../assets/catalog.js'),'utf8');

const fixtureHouse = {
  id: 42,
  titulo: 'Casa <b>real</b>',
  ubicacion: 'Collipulli',
  precio: '$10.000',
  dormitorios: 2,
  banos: 1,
  estado: 'reservada',
  imagenUrl: 'https://example.com/casa.jpg',
  galeria: [],
  descripcion: 'Independencia Hídrica (Key Feature): agua propia.\nTexto <script>alert(1)</script>'
};
const fixtureLand = {
  id: 88,
  titulo: 'Terreno de 5.000 m² en Collipulli',
  ubicacion: 'Collipulli',
  precio: '$40.000.000',
  dormitorios: 0,
  banos: 0,
  estado: 'disponible',
  imagenUrl: 'https://example.com/terreno.jpg',
  galeria: [],
  descripcion: '• Rol propio\n• Superficie 5.000 m2'
};

async function run({detail=false, id='42', missing=false, fail=false, unknown=false}={}) {
  const attrs = {'data-nosnippet': ''};
  const content = {innerHTML:'Snapshot original',dataset:detail ? {propertyId:missing?'99':id} : {}};
  const status = {
    textContent: '',
    setAttribute: (k, v) => { attrs[k] = v; },
    removeAttribute: k => { delete attrs[k]; },
    getAttribute: k => attrs[k] ?? null,
    attrs
  };
  const robots={setAttribute:(key,value)=>robots.value=value};
  const canonical={href:''}; const meta={setAttribute(){}};
  const structured={textContent:JSON.stringify({'@context':'https://schema.org','@graph':[{'@type':'RealEstateListing'}]}), removed:false, remove(){this.removed=true;}};
  const slugs = unknown ? {} : {'42': 'casa-real-collipulli', '88': 'terreno-5000-m2-collipulli'};
  const config={textContent:JSON.stringify({ids:unknown?[]:['42','88'], slugs})};
  const document={
    title:'',
    getElementById:elId=>({'catalog-config':config,'catalog-status':status,'propiedades-container':detail?null:content,'property-detail':detail?content:null,'property-schema':detail?structured:null}[elId]||null),
    querySelector:selector=>selector.includes('canonical')?canonical:selector.includes('robots')?robots:meta
  };
  const context={document,location:{search:''},URL,URLSearchParams,AbortSignal,fetch:async()=>{if(fail)throw Error('offline');return {ok:true,json:async()=>[fixtureHouse, fixtureLand]};}};
  vm.runInNewContext(script,context);
  await new Promise(resolve=>setImmediate(resolve));
  return {content,status,robots,canonical,document,structured};
}

(async()=>{
  let r=await run();
  assert.match(r.content.innerHTML,/href="\/propiedades\/casa-real-collipulli\.html"/);
  assert.match(r.content.innerHTML,/RESERVADA/);
  const cards = r.content.innerHTML.match(/<article\b[\s\S]*?<\/article>/g);
  const reserved = cards.find(card => card.includes('RESERVADA'));
  const available = cards.find(card => card.includes('DISPONIBLE'));
  assert.match(reserved,/>Consultar disponibilidad<\/a>/);
  assert.doesNotMatch(reserved,/Agendar visita/);
  assert.match(decodeURIComponent(reserved),/quiero consultar por Casa/);
  assert.match(available,/>Agendar visita<\/a>/);
  assert.match(decodeURIComponent(available),/quiero agendar una visita para Terreno/);
  assert.match(r.content.innerHTML,/2 dormitorios · 1 baño/);
  assert.doesNotMatch(r.content.innerHTML,/1 baños/);
  assert.match(r.content.innerHTML,/Terreno · Superficie: 5\.000 m²/);
  assert.doesNotMatch(r.content.innerHTML,/0 dormitorios/);
  assert.match(r.content.innerHTML,/&lt;b&gt;/);
  assert.match(r.status.textContent,/actualizado/);

  r=await run({fail:true});
  assert.equal(r.content.innerHTML,'Snapshot original');
  assert.equal(r.status.textContent,'');
  assert.match(r.status.getAttribute('data-offline-notice'),/No se pudo/);
  assert.equal(r.status.getAttribute('data-nosnippet'),'');

  r=await run({detail:true});
  assert.equal(r.canonical.href,'https://propiedadescollipulli.cl/propiedades/casa-real-collipulli.html');
  assert.match(r.content.innerHTML,/&lt;script&gt;/);
  assert.doesNotMatch(r.content.innerHTML,/Key Feature/);
  assert.match(r.content.innerHTML,/<ul class="list-disc/);
  assert.equal(r.robots.value,'index,follow,max-image-preview:large');
  assert.equal(JSON.parse(r.structured.textContent)['@graph'][0].offers.price, 10000);

  assert.match(r.content.innerHTML,/>Consultar disponibilidad por WhatsApp<\/a>/);
  r=await run({detail:true,id:'88'});
  assert.match(r.content.innerHTML,/>Agendar visita por WhatsApp<\/a>/);
  assert.match(decodeURIComponent(r.content.innerHTML),/quiero agendar una visita para Terreno/);

  r=await run({detail:true, missing:true});
  assert.match(r.content.innerHTML,/Publicación no disponible/);
  assert.equal(r.robots.value,'noindex,follow');
  assert.equal(r.structured.removed,true);

  r=await run({unknown:true});
  assert.match(r.content.innerHTML,/href="\/propiedad.html\?id=42"/);

  console.log('OK: slugs, singular/plural, land m2 display, bullet formatting, offline attribute notice, JSON-LD offers and XSS escaping.');
})().catch(error=>{console.error(error);process.exitCode=1;});

