import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const here=fileURLToPath(new URL('.',import.meta.url));
test('visual direction, coverage, keyword emphasis and matrix are derived from the same data',()=>{
 const tmp=mkdtempSync(join(tmpdir(),'outlook-style-'));
 try{
 const snapshot=JSON.parse(fs.readFileSync(join(here,'2027-01-02.json'),'utf8'));
 const source=join(tmp,'source.json'),report=join(tmp,'report.html');
 fs.writeFileSync(source,JSON.stringify(snapshot));
 execFileSync(process.execPath,[join(here,'render.mjs'),source,report]);
 const html=fs.readFileSync(report,'utf8'),summary=JSON.parse(fs.readFileSync(report+'.summary.json','utf8'));
 assert.equal(summary.view_count,snapshot.rows.reduce((n,r)=>n+r.views.length,0));
 assert.equal((html.match(/class="asset-card tone-/g)||[]).length,16);
 assert.equal((html.match(/class="strategy-card"/g)||[]).length,snapshot.executive.length);
 assert.equal((html.match(/class="house-logo"/g)||[]).length,30);
 assert.equal((html.match(/class="house-view /g)||[]).length,summary.view_count);
 assert.equal((html.match(/class="house-card"/g)||[]).length,30);
 assert.equal(summary.macro_case_count,18);assert.equal(summary.macro_topics,6);assert.equal(summary.macro_contributions,32);assert.ok(html.includes('id="macro"'));assert.equal((html.match(/class="macro-card tone-/g)||[]).length,6);
 assert.ok((html.match(/class="keyword"/g)||[]).length>20);
 for(const p of summary.profiles){
  const n=snapshot.rows.filter(r=>r.views.some(v=>v.asset===p.asset)).length;
  assert.equal(p.n,n); assert.equal(Object.values(p.counts).reduce((a,b)=>a+b),30);
  if(n<3)assert.equal(p.signal,'missing');
 }
 assert.ok(html.includes('EDIZIONE UFFICIALE')); assert.ok(!html.includes('NON SOSTITUISCE'));
 assert.ok(html.includes('role="img" aria-label='));
 assert.ok(!html.includes('class="segment missing"'));
 assert.ok(!html.includes('class="chip positive">+ '));
 assert.ok(!html.includes('class="chip negative">− '));
 assert.ok(html.includes('class="chip positive">↑ '));
 assert.ok(html.includes('class="chip negative">↓ '));
 assert.ok(html.includes('class="chip missing">n.d. '));
 const bars=[...html.matchAll(/<div class="distribution"[^>]*>(.*?)<\/div>/g)];
 const available=summary.profiles.filter(p=>p.n>0);
 assert.equal(bars.length,available.length*2);
 bars.forEach((b,i)=>assert.equal([...b[1].matchAll(/style="flex:(\d+)"/g)].reduce((sum,m)=>sum+Number(m[1]),0),available[i%available.length].n));
 assert.equal((html.match(/class="note no-indications"/g)||[]).length,2*summary.profiles.filter(p=>p.n===0).length);
 assert.ok(html.includes('Case contribuenti'));
 assert.ok(html.includes('matrice completa')||html.includes('Matrice completa'));
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
});

test('invalid optional macro attribution does not alter the analytical matrix or block a valid base report',()=>{
 const tmp=mkdtempSync(join(tmpdir(),'outlook-macro-'));
 try{ const x=JSON.parse(fs.readFileSync(join(here,'2027-01-02.json'),'utf8'));const m=JSON.parse(fs.readFileSync(join(here,'macro_2027-01-02.json'),'utf8'));m.themes[0].contributions[0].excerpt='NON DOCUMENTATO';x.macro=m;const p=join(tmp,'input.json'),o=join(tmp,'report.html');fs.writeFileSync(p,JSON.stringify(x));execFileSync(process.execPath,[join(here,'render.mjs'),p,o],{stdio:['ignore','ignore','pipe']});const r=JSON.parse(fs.readFileSync(o+'.summary.json','utf8'));assert.equal(r.macro_case_count,0);assert.equal(r.view_count,64);assert.ok(!fs.readFileSync(o,'utf8').includes('id="macro"'));}finally{fs.rmSync(tmp,{recursive:true,force:true})}
});
