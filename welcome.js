// The area/volume counterexample in voxel-evidence.json, rotated for display.
;(()=>{
 const shapes=[5,6].map((n,i)=>Array.from({length:n},(_,j)=>[j%(i?3:5),Math.floor(j/(i?3:5)),0]))
 function measure(cells){
  const filled=new Set(cells.map(String))
  let area=0
  for(const cell of cells)for(let axis=0;axis<3;axis++)for(const step of [-1,1]){
   const next=cell.slice()
   next[axis]+=step
   if(!filled.has(String(next)))area++
  }
  return {cells,volume:cells.length,area,joins:(6*cells.length-area)/2}
 }
 const results=shapes.map(measure)
 if(typeof document==='undefined'){module.exports={measure,results};return}
 const root=$('welcome')
 function drawing(cells,i){
  const colors=i?['#a1f5df','#4abeaa','#278679']:['#ffb29e','#f3745f','#864538']
  const blocks=cells.map(([x,y])=>`<g transform="translate(${(x-y)*32} ${(x+y)*17})">
    <path fill="${colors[2]}" d="M0 0 32 -17V20L0 37Z"/>
    <path fill="${colors[1]}" d="M0 0 -32 -17V20L0 37Z"/>
    <path fill="${colors[0]}" d="M0 0 -32 -17 0 -34 32 -17Z"/></g>`).join('')
  return `<g transform="translate(${i?359:66} ${i?93:84})" stroke="#151c1f" stroke-width="1.5" stroke-linejoin="round">${blocks}</g>`
 }
 const routes=[
  ['Explore','Browse running labs and their leading results.','overview','M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z'],
  ['Investigate','Type a question to start a research run.','askNew','M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10'],
  ['Verify','Check a study against its saved inputs.','deskButton','M12 3 4 6v6q0 5 8 10 8-5 8-10V6ZM8 12l3 3 5-6'],
  ['Contribute','Find citizen science projects looking for help.','citizenLink','M3 20v-2a6 6 0 0 1 12 0v2M9 4a3 3 0 1 0 .01 0M16 5a3 3 0 0 1 0 6m1 2q4 1 4 7']
 ]
 root.innerHTML=`<style>
 body.starting main,body.starting #export{display:none}
 body.starting nav .active:not(#startHere){background:none;color:#c9c8c1}
 #welcome{max-width:1240px;margin:auto;padding:clamp(24px,4vw,58px) var(--space)}
 #welcome p{font-size:15px;color:#c9c8c1;line-height:1.55;margin:8px 0 0}
 #welcome h1{font-size:clamp(28px,3vw,44px);letter-spacing:-.025em}
 #welcome h2{margin:0;font-size:clamp(22px,2vw,30px);line-height:1.2}
 #welcome button{border-radius:9px}
 #welcome .w-intro{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
 #wSkip{background:none;border:0;color:var(--brand);padding:6px 0}
 #welcome .w-demo{display:grid;grid-template-columns:1fr 1.05fr;margin:28px 0 32px;border:1px solid #384144;border-radius:17px;overflow:hidden;background:#192023}
 #welcome .w-art{display:grid;place-items:center;background:radial-gradient(ellipse at center,#45282566,transparent 75%),radial-gradient(#626969 1px,transparent 1px) 0 0/17px 17px,#151c1f}
 #welcome .w-art svg{width:100%;max-width:530px;display:block}
 #welcome .w-copy{padding:clamp(22px,3vw,44px);align-self:center}
 #welcome .w-label{display:block;text-transform:uppercase;font-size:11px;letter-spacing:.13em;font-weight:650;color:var(--brand);margin-bottom:14px}
 #welcome .w-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
 #welcome .w-actions button{flex:1 0 auto;padding:11px 12px}
 #welcome .w-actions button:hover,#welcome .w-route:hover{border-color:#f3745f;background:#322322}
 #welcome .w-routes{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:15px 0 22px}
 #welcome .w-route{display:block;text-align:left;background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:19px;white-space:normal}
 #welcome .w-route svg{width:22px;height:22px;color:var(--accent)}
 #welcome .w-route b{display:block;font-size:17px;font-weight:600;margin:15px 0 5px}
 #welcome .w-route small{display:block;color:#afb4b2;font-size:13px}
 #welcome .w-route span{float:right;color:#afb4b2;font-size:18px}
 #welcome .w-jobs{display:flex;align-items:center;gap:10px;flex-wrap:wrap;color:var(--muted);font-size:13px}
 #welcome .w-jobs button{background:none;border:0;padding:0;color:var(--brand)}
 #welcome #wFeedback{font-size:13px;color:#8ce7c9}
 #welcome #wPaths{font-size:20px}
 @media(max-width:1120px){#welcome .w-routes{grid-template-columns:repeat(2,1fr)}}
 @media(max-width:720px){#welcome .w-demo{grid-template-columns:1fr;margin:18px 0 24px}#welcome .w-art svg{max-width:365px}#welcome .w-route{padding:14px}#welcome .w-copy{padding:19px}#welcome .w-intro{gap:6px}#welcome .w-actions button{padding:10px 8px}}
 </style>
 <div class="w-intro"><div><h1 tabindex="-1" id="wTitle">Welcome to qwxrk lab</h1>
 <p>Try a short experiment, then choose where to take your research.</p></div>
 <div class="w-actions"><button class="primary" id="wGuide">New research project</button><button id="wSkip">Go to overview →</button></div></div>
 <div class="w-demo">
 <div class="w-art"><svg viewBox="0 0 520 260" role="img" aria-label="A is a row of five unit cubes. B is a rectangle of three by two unit cubes, one layer high.">
 ${shapes.map(drawing).join('')}
 <g text-anchor="middle" font-size="16" font-weight="600"><text id="wA" x="130" y="226" fill="#ff9882">A · 5 cubes</text><text id="wB" x="375" y="226" fill="#89e6cc">B · 6 cubes</text></g></svg></div>
 <div class="w-copy"><span class="w-label" id="wStep">First experiment · 1 minute</span>
 <div id="wPredict"><h2>Which shape has more exposed faces?</h2>
 <p>Count every outer face, including the bottom. Faces where two cubes touch are hidden. Pick your prediction.</p>
 <div class="w-actions"><button>Shape A</button><button>Shape B</button><button>Same number</button></div></div>
 <div id="wResult" hidden><h2 tabindex="-1" id="wAnswer"></h2><p id="wFeedback"></p><p id="wMath"></p>
  <p>The volumes are 5 and 6 cubic units. This pair shows why surface area alone cannot tell us volume.</p>
 <div class="w-actions"><button class="primary" id="wNext">Open Conjectures →</button><button id="wSave">Save evidence</button><button id="wProject">Replay in Research desk</button><button id="wAgain">Retry</button></div></div>
 </div></div>
 <h2 id="wPaths">What would you like to do?</h2>
 <div class="w-routes">${routes.map(([title,desc,id,path],i)=>`<button class="w-route" style="--accent:${['#ff9882','#7ce3c4','#8ec7ff','#ffc08e'][i]}" data-go="${id}"><span aria-hidden="true">↗</span><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg><b>${title}</b><small>${desc}</small></button>`).join('')}</div>
 <div class="w-jobs"><span id="wJobs">Connecting to the local lab…</span><button id="wControls">Progress and controls →</button></div>`

 let prediction
 const choices=[...$('wPredict').querySelectorAll('button')]
 choices.forEach((button,i)=>button.onclick=()=>{
  prediction=button.textContent
  $('wPredict').hidden=true
  $('wResult').hidden=false
  $('wStep').textContent='Result · Surface area'
  $('wAnswer').textContent='Both have '+results[0].area+' exposed faces.'
  $('wFeedback').textContent=i===2?'Your prediction matches the count.':'You picked '+prediction+'. Each join hides two faces.'
  $('wMath').textContent=results.map(({volume,joins,area},j)=>
   (j?'B':'A')+' has '+joins+' joins. '+volume+' × 6 − '+joins+' × 2 = '+area+'.').join(' ')
  $('wAnswer').focus()
 })
 $('wAgain').onclick=()=>{
  $('wResult').hidden=true
  $('wPredict').hidden=false
  $('wStep').textContent='First experiment · 1 minute'
  choices[0].focus()
 }
 $('wSave').onclick=()=>{
  const evidence={question:$('wPredict').querySelector('h2').textContent,prediction,
   method:'For each unit cube, count unoccupied neighbors along the six axis directions, including below.',A:results[0],B:results[1]}
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(evidence,null,2)],{type:'application/json'}))
  a.download='qwxrk-exposed-faces.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 function show(visible){
  root.hidden=!visible
  document.body.classList.toggle('starting',visible)
  $('startHere').classList.toggle('active',visible)
  if(visible)$('locationName').textContent='Start here'
  else{

   if(state)render()
  }
 }
 $('sidebar').addEventListener('click',event=>{
  const link=event.target.closest('button,a')
  if(!link||link.target==='_blank')return
  if(link.id==='startHere'){show(true);$('wTitle').focus();return}
  if(!root.hidden)show(false)
 },true)
 addEventListener('hashchange',()=>{
  if(location.hash==='#startHere')show(true)
  else if(!root.hidden)show(false)
 })
 $('wSkip').onclick=()=>$('overview').click()
 $('wGuide').onclick=()=>{
  $('deskButton').click()
  $('portableLab').scrollIntoView({block:'start'})
  $('pGuide').click()
 }
 $('wNext').onclick=()=>$('conjecture').click()
 $('wProject').onclick=()=>{
  const [A,B]=results.map(({area,volume})=>({area,volume}))
  window.openCubeReplay({A,B,counterexample:A.area===B.area&&A.volume!==B.volume},prediction)
 }
 $('wControls').onclick=()=>{$('overview').click();$('controlLink').click()}
 for(const button of root.querySelectorAll('[data-go]'))button.onclick=()=>{
  const id=button.dataset.go
  if(id==='askNew'){
   $('overview').click()
   if(!$('quickResearch').hidden){
    $('quickQuestion').focus()
    return
   }
  }
  $(id).click()
 }
 const tasks={
  shape:'generating shapes',color:'comparing color pairs',thermal:'modeling heat loss',
  water:'testing rain collectors',lattice:'testing truss stiffness',acoustic:'modeling sound absorption',
  network:'simulating network outages',emergence:'searching for patterns',conjecture:'checking rules about cubes',
  cavities:'checking cavities',no3:'testing point arrangements',heilbronn:'comparing triangle areas'
 }
 window.updateWelcome=data=>{
  if(root.hidden)return
  const active=[...new Set(data.workers.map(([,job])=>job.split(' ')[0]).filter(k=>k!=='Idle'))]
  $('wJobs').textContent=active.length
   ?'Workers are '+active.map(k=>tasks[k]||'running experiments').join(', ')+'.'
   :data.workers.length?'Workers are waiting for a batch.':'No workers connected. This experiment still runs in your browser.'
 }

 if(location.hash==='#startHere')show(true)
 if(state)window.updateWelcome(state)
})()
