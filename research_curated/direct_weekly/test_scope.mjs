import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const here=fileURLToPath(new URL('.',import.meta.url));
const read=x=>JSON.parse(fs.readFileSync(join(here,x),'utf8'));
test('new scope keeps 30x16, 97 unique documented observations, all legacy cells and full logo coverage',()=>{
 const old=read('2027-01-02.json'),d=read('scope-test-2027-01-02.json'),cfg=read('scope-current.json'),logos=read('logos-inline.json');
 assert.deepEqual(d.scope,cfg.scope);assert.deepEqual(d.assets,cfg.assets);assert.equal(d.scope.length,30);
 assert.equal(new Set(d.scope).size,30);assert.equal(d.assets.length,16);
 assert.equal(d.rows.filter(r=>r.views.length).length,22);
 assert.equal(d.rows.filter(r=>r.kind!=='context').length,29);
 const cells=x=>x.rows.flatMap(r=>r.views.map(v=>[r.house,v.asset,v.stance].join('|')));
 const a=cells(old),b=cells(d);assert.equal(a.length,64);assert.equal(b.length,97);assert.equal(new Set(b).size,b.length);
 assert.ok(a.every(x=>b.includes(x)));
 for(const h of d.scope)assert.ok(logos[h]?.src.startsWith('data:image/webp;base64,'));
 for(const h of ['Candriam','Generali Asset Management','Anima SGR'])assert.ok(d.scope.includes(h));
 for(const h of ['Wellington Management','PGIM','Nomura Asset Management'])assert.ok(!d.scope.includes(h));
 const tmp=mkdtempSync(join(tmpdir(),'outlook-scope-'));
 try{
 const o=join(tmp,'report.html');execFileSync(process.execPath,[join(here,'render.mjs'),join(here,'scope-test-2027-01-02.json'),o]);
 const html=fs.readFileSync(o,'utf8'),s=JSON.parse(fs.readFileSync(o+'.summary.json','utf8'));
 assert.equal(s.view_count,97);assert.equal(s.matrix_manager_count,22);assert.equal(s.macro_topics,6);
 assert.equal((html.match(/class="house-logo"/g)||[]).length,30);
 assert.equal((html.match(/class="house-expansion"/g)||[]).length,30);
 const expected=[...d.rows].sort((a,b)=>(b.publication_date||"").localeCompare(a.publication_date||"")||a.house.localeCompare(b.house,"it")).map(x=>x.house.replaceAll("&","&amp;"));
 assert.deepEqual([...html.matchAll(/class="house-logo"[^>]+ alt="([^"]+)"/g)].map(m=>m[1]),expected);
 for(const row of d.rows)assert.ok(row.description.length>220);
 assert.ok(html.includes("Pubblicazione: 2026-12-18"));assert.ok(html.includes("Riferimento view: 2026-12-11"));
 assert.equal(s.independent_evidence_houses,10);assert.equal(s.independent_matrix_houses,6);assert.equal(s.independent_view_count,16);
 assert.ok(html.includes('id="independent"'));assert.ok(html.indexOf('id="case"')<html.indexOf('id="independent"'));assert.ok(html.indexOf('id="independent"')<html.indexOf('id="confronto"'));assert.ok(html.indexOf('href="#case">Case di gestione')<html.indexOf('href="#independent">Independent Research'));assert.ok(html.includes('class="report-nav"'));assert.ok(html.includes('position:sticky;top:0'));
 assert.ok(html.includes('6.500'));assert.ok(html.includes('8.500'));assert.ok(html.includes('ESCLUSO: fuori finestra'));assert.ok(html.includes('Lettura delle 12 società'));assert.equal((html.match(/class="rep-weight rep-3"/g)||[]).length,12);assert.equal((html.match(/class="rep-weight rep-2"/g)||[]).length,12);assert.ok(html.includes('Peso reputazionale 3/3'));assert.ok(html.includes('Alpine Macro / Oxford Economics'));assert.ok(html.includes('The Conference Board'));
 assert.ok(html.includes('NON UFFICIALE'));assert.ok(html.includes('id="macro"'));
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
});

test('invalid optional independent evidence cannot block or change manager report',()=>{const tmp=mkdtempSync(join(tmpdir(),'outlook-independent-'));try{const d=read('scope-test-2027-01-02.json');d.independent.rows[0].views[0].source='refold';const p=join(tmp,'data.json'),o=join(tmp,'report.html');fs.writeFileSync(p,JSON.stringify(d));execFileSync(process.execPath,[join(here,'render.mjs'),p,o],{stdio:['ignore','ignore','pipe']});const s=JSON.parse(fs.readFileSync(o+'.summary.json','utf8'));assert.equal(s.view_count,97);assert.equal(s.independent_view_count,0);assert.ok(fs.readFileSync(o,'utf8').includes('Nessuna evidenza indipendente recente validata'));}finally{fs.rmSync(tmp,{recursive:true,force:true})}});
