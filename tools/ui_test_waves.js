// Headless UI smoke test for the Waves studio page (and the program selector on both pages).
//   node tools/ui_test_waves.js docs/waves/index.html [docs/index.html]
// Needs puppeteer-core and /usr/bin/google-chrome. Exits 1 on any failure.
const puppeteer=require('puppeteer-core');
const path=require('path');
const wavesFile=path.resolve(process.argv[2]||'docs/waves/index.html');
const ditmFile=process.argv[3]?path.resolve(process.argv[3]):null;
(async()=>{
 const b=await puppeteer.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox','--disable-gpu'],headless:'new'});
 const errs=[],fails=[];const ok=(c,m)=>{console.log((c?'PASS ':'FAIL ')+m);if(!c)fails.push(m)};
 async function open(file,w,h,mobile){const p=await b.newPage();await p.setViewport({width:w,height:h,isMobile:!!mobile,hasTouch:!!mobile});
  p.on('pageerror',e=>errs.push(file+' pageerror '+e.message));p.on('console',m=>{if(m.type()==='error')errs.push(file+' console '+m.text())});
  await p.setRequestInterception(true);p.on('request',r=>{if(r.url().startsWith('file:')||r.url().startsWith('data:'))r.continue();else r.abort()});
  await p.goto('file://'+file);return p}
 for(const [w,h] of [[390,844],[768,1024],[1180,820],[1440,900]]){
  const p=await open(wavesFile,w,h,w<1000);
  const r=await p.evaluate(()=>({sw:document.documentElement.scrollWidth,iw:innerWidth}));
  ok(r.sw<=r.iw,`waves ${w}x${h} no horizontal scroll (${r.sw}/${r.iw})`);await p.close();
 }
 const p=await open(wavesFile,1180,820);
 const sel=await p.evaluate(()=>[...document.querySelectorAll('.mc-idw .progsel a')].map(a=>[a.textContent,a.getAttribute('href'),a.getAttribute('aria-current')]));
 ok(JSON.stringify(sel)===JSON.stringify([["Drew in the Morning","/",null],["Waves","/waves/","page"]]),'waves selector under logo: '+JSON.stringify(sel));
 const nsec=await p.evaluate(()=>[...document.querySelectorAll('details.sec')].map(d=>d.id+':'+d.open));
 ok(nsec.every(x=>x.endsWith(':false')),'all sections start collapsed');
 ok(await p.evaluate(()=>!document.querySelector('#obits,#chisme,#blk-B,#weather,#brk')),'no DITM-only blocks');
 await p.evaluate(()=>{document.getElementById('wireless').open=true});
 const rmid=await p.evaluate(()=>{const c=document.querySelector('#wireless .item[data-rmid]');c.querySelector('.rmx').click();return c.dataset.rmid});
 const ls1=await p.evaluate(()=>Object.keys(localStorage));
 ok(ls1.includes('waves-removed-v1')&&!ls1.some(k=>k.startsWith('ditm-')),'remove uses waves-removed-v1 only: '+ls1.join(','));
 ok(await p.evaluate(id=>document.querySelector('[data-rmid="'+id+'"]').classList.contains('rm-hide'),rmid),'removed card hidden');
 await p.evaluate(()=>document.getElementById('rm-restore').click());
 ok(await p.evaluate(id=>!document.querySelector('.item[data-rmid="'+id+'"]').classList.contains('rm-hide'),rmid),'restore all brings it back');
 await p.evaluate(()=>document.querySelector('#wireless .item .use').click());
 ok(await p.evaluate(()=>document.getElementById('ucount').textContent==='1'&&!!localStorage.getItem('waves-used-v1')),'used toggle counts and saves to waves-used-v1');
 await p.type('#q','spectrum');await new Promise(r=>setTimeout(r,400));
 ok(await p.evaluate(()=>/\d/.test(document.getElementById('q-n').textContent)),'search reports matches: '+await p.evaluate(()=>document.getElementById('q-n').textContent));
 await p.click('#q-x').catch(()=>{});
 await p.evaluate(()=>document.getElementById('showdone').click());await new Promise(r=>setTimeout(r,200));
 await p.evaluate(()=>document.getElementById('done-go').click());await new Promise(r=>setTimeout(r,300));
 const sd=await p.evaluate(()=>({a:Object.keys(JSON.parse(localStorage.getItem('waves-aired-v1')||'{}')).length,x:Object.keys(JSON.parse(localStorage.getItem('waves-expired-v1')||'{}')).length,ab:document.querySelectorAll('#aired-box .item').length}));
 ok(sd.a===1&&sd.x>5&&sd.ab===1,"Show's done: 1 aired, rest expired "+JSON.stringify(sd));
 await p.close();
 if(ditmFile){const d=await open(ditmFile,1180,820);
  const s2=await d.evaluate(()=>[...document.querySelectorAll('.mc-idw .progsel a')].map(a=>[a.textContent,a.getAttribute('href'),a.getAttribute('aria-current')]));
  ok(JSON.stringify(s2)===JSON.stringify([["Drew in the Morning","/","page"],["Waves","/waves/",null]]),'DITM selector under logo: '+JSON.stringify(s2));
  ok(await d.evaluate(()=>!!document.querySelector('.mc-idw .mc-id img')),'DITM logo still in place');
  await d.close();}
 const real=errs.filter(e=>!/net::ERR_FAILED|ERR_BLOCKED|Failed to load resource/.test(e));
 ok(real.length===0,'no page errors '+real.join(' | '));
 await b.close();process.exit(fails.length?1:0);
})();
