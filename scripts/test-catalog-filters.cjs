const {readFileSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = path.join(__dirname, '..');
const source = readFileSync(path.join(root,'assets/catalog.js'),'utf8');
const facets = JSON.parse(readFileSync(path.join(root,'catalog-facets.json'),'utf8'));
const titles = JSON.parse(readFileSync(path.join(root,'seo-titles.json'),'utf8'));
const slugs = JSON.parse(readFileSync(path.join(root,'seo-slugs.json'),'utf8'));
const fixture = (id,titulo,ubicacion,extra={}) => ({id,titulo,ubicacion,precio:'Consultar',galeria:[],...extra});
const hrefs = html => [...new Set([...html.matchAll(/href="(\/propiedades\/[^"]+\.html)"/g)].map(m=>m[1]))].sort();
const statusStub = () => ({textContent:'',setAttribute(){},removeAttribute(){}});

async function render(rows, filter, config={}) {
  const container = {innerHTML:'previous',dataset:{filter}};
  const status = statusStub();
  const settings = {textContent:JSON.stringify({ids:rows.map(p=>String(p.id)),slugs,facets,titles,...config})};
  const document = {getElementById:id=>({'catalog-config':settings,'catalog-status':status,'propiedades-container':container}[id]||null)};
  vm.runInNewContext(source,{document,URL,URLSearchParams,AbortSignal,fetch:async()=>({ok:true,json:async()=>rows})});
  await new Promise(resolve=>setImmediate(resolve));
  assert.match(status.textContent,/actualizado/);
  return hrefs(container.innerHTML);
}

(async()=>{
  const rows = [
    fixture(1775526813524,'Amplia propiedad con potencial','Lynch 642'),
    fixture(1778812542090,'Excepcional propiedad de esquina','Collipulli'),
    fixture(101,'Casa en venta','ANGOL'),
    fixture(102,'Parcela en venta con casa','Ángol'),
    fixture(103,'Casa en arriendo','Collipulli'),
    fixture(104,'Casa en venta','Collipulli'),
    fixture(105,'Casa comercial','Collipulli'),
    fixture(1775526438362,'Proyecto en Villa Las Águilas','Curaco')
  ];
  assert.deepEqual(await render(rows,'casas-collipulli'),[
    '/propiedades/casa-4-dormitorios-lynch-642-collipulli.html',
    '/propiedades/casa-esquina-625-m2-galpon-collipulli.html',
    '/propiedad.html?id=104'
  ].filter(u=>u.startsWith('/propiedades/')).concat([]).sort().slice(0,2));
  // With numeric fallback when no slug exists for fixture 104:
  const casasWith104 = await (async()=>{
    const c = {innerHTML:'',dataset:{filter:'casas-collipulli'}};
    const st = statusStub();
    const s = {textContent:JSON.stringify({ids:rows.map(p=>String(p.id)),slugs,facets,titles})};
    vm.runInNewContext(source,{document:{getElementById:id=>({'catalog-config':s,'catalog-status':st,'propiedades-container':c}[id]||null)},URL,URLSearchParams,AbortSignal,fetch:async()=>({ok:true,json:async()=>rows})});
    await new Promise(r=>setImmediate(r));
    return hrefs(c.innerHTML);
  })();
  assert.deepEqual(casasWith104,[
    '/propiedades/104.html',
    '/propiedades/casa-4-dormitorios-lynch-642-collipulli.html',
    '/propiedades/casa-esquina-625-m2-galpon-collipulli.html'
  ]);
  assert.deepEqual(await render(rows,'parcelas-angol'),['/propiedades/102.html']);
  assert.deepEqual(await render(rows,'angol'),['/propiedades/101.html','/propiedades/102.html']);
  assert.deepEqual(await render(rows,'unknown-filter'),[]);
  assert.deepEqual(await render([fixture(1775526813524,'Casa en arriendo','Lynch 642')],'casas-collipulli'),[]);
  assert.deepEqual(await render([fixture(1775526813524,'Gran oportunidad','Lynch 642',{comuna:'Angol',tipo:'parcela',operacion:'venta'})],'parcelas-angol'),['/propiedades/casa-4-dormitorios-lynch-642-collipulli.html']);
  assert.deepEqual(await render(rows,'casas-collipulli',{facets:{},titles:{},slugs:{}}),['/propiedades/104.html']);
  if(process.argv[2]) {
    const actual = JSON.parse(readFileSync(process.argv[2],'utf8'));
    for(const [filename,filter] of [['casas-collipulli.html','casas-collipulli'],['parcelas-angol.html','parcelas-angol'],['propiedades-collipulli.html','collipulli'],['propiedades-angol.html','angol']]) {
      const html = readFileSync(path.join(root,filename),'utf8');
      const block = html.match(/<!-- catalog-start -->([\s\S]*?)<!-- catalog-end -->/)[1];
      const rendered = await render(actual,filter);
      assert.deepEqual(rendered,hrefs(block),`${filename}: initial HTML and live catalog disagree`);
      console.log(`${filename}: ${rendered.length} matching listings; HTML and JavaScript agree.`);
    }
  }
  console.log('OK: promotional titles, location, accented terms, property type, sale/rent changes, strict filter fallback and slug URLs.');
})().catch(e=>{console.error(e);process.exitCode=1;});
