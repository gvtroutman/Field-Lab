/* Keep selected snapshots stable when a worker changes the leaderboard. */
const comparison=(()=>{
 const box=$('comparison'), slots=[...box.querySelectorAll('select')]
 const pairs=new Map(), key=name=>'field-lab.pair.v1.'+name
 let name,rows,pair,signature='',saved=false
 const identity=r=>r.seed==null?r.a+'/'+r.b:r.seed+'/'+r.index
 const fmt=n=>Number(n.toPrecision(6)).toString()
 const delta=n=>(n>0?'+':'')+fmt(n)
 const title=r=>r.seed==null?r.a+' → '+r.b:r.seed+' / '+r.index
 function describe(r){
  if(name==='shape')return {Screen:r.passed?'Pass':'Review',Handles:r.handles,'Nearest reference':r.nearest,Distance:fmt(r.distance)}
  if(name==='color')return {'Hue range':r.bin+1,From:r.a,To:r.b}
  return r.params
 }
 function preview(side,r){
  const stage=$('preview'+side)
  if(name==='shape'){
   const img=new Image()
   img.src='/mesh/'+Number(r.seed)+'/'+Number(r.index)+'.png'
   img.alt='Shape with '+r.handles+' handles'
   stage.replaceChildren(img)
  }else{
   const canvas=document.createElement('canvas')
   canvas.width=480;canvas.height=320
   canvas.setAttribute('aria-label',name+' candidate '+title(r))
   stage.replaceChildren(canvas)
   draw(stage,r,name)
  }
 }
 // Tie simulation results to the exact snapshots, even during polling.
 let sweepKey='',report=null
 const sweepHints={
  thermal:'Vary surface conductance while keeping the fin geometry fixed.',
  water:'Change the flow limit at each channel step under uniform rainfall.',
  lattice:'Spread the load or apply it at one of four top sites, numbered left to right.',
  network:'Test every combination of failed sites at each count. Scores include the length penalty.',
  acoustic:'Vary resistance while keeping the 200–800 Hz frequency range fixed.',
  emergence:'Each seed generates three starting grids shared by A, B and the control.'
 }
 function resetSweep(){
  $('sweep').hidden=!sweepHints[name]
  const id=JSON.stringify([name,pair])
  if(id===sweepKey)return
  sweepKey=id
  report=null
  $('sweepResults').hidden=true
  $('newOnly').checked=false
  $('runSweep').disabled=false
  $('runSweep').textContent='Run sensitivity test'
  $('sweepStatus').textContent=sweepHints[name]||''
 }
 const gapOf=r=>Math.abs(r.B-r.A)<1e-12?0:r.B-r.A
 function drawSweep(){
  const subset=report.rows.filter(r=>!$('newOnly').checked||r.role==='additional')
  const wins=subset.filter(r=>gapOf(r)<0).length,losses=subset.filter(r=>gapOf(r)>0).length
  const ties=subset.length-wins-losses
  const scale=Math.max(...report.rows.map(r=>Math.abs(gapOf(r))))||1
  const beats=k=>subset.filter(r=>r[k]-r.control>1e-12).length
  $('sweepParameter').textContent=report.label
  $('sweepSummary').textContent='A leads in '+wins+' · B leads in '+losses+' · '+ties+' tied. A beats the control in '+beats('A')+' of '+subset.length+' settings. B beats it in '+beats('B')+'.'
  $('spread').replaceChildren()
  $('sweepScores').replaceChildren()
  for(const row of subset){
   const diff=gapOf(row),line=document.createElement('div')
   const label=document.createElement('span'),track=document.createElement('div'),value=document.createElement('strong')
   label.textContent=row.setting
   if(row.role!=='additional'){
    const tag=document.createElement('small')
    tag.textContent=row.role;label.append(tag)
   }
   track.className='track'
   const bar=document.createElement('i')
   bar.className=diff<0?'aheadA':'aheadB'
   bar.style.width=50*Math.abs(diff)/scale+'%'
   track.append(bar)
   value.textContent=diff?(diff<0?'A +':'B +')+Number(Math.abs(diff).toPrecision(3)):'Tie'
   line.append(label,track,value)
   $('spread').append(line)
   const tr=$('sweepScores').insertRow()
   const th=document.createElement('th')
   th.scope='row';th.textContent=row.setting;tr.append(th)
   for(const key of ['A','B','control']){
    const cell=tr.insertCell()
    cell.textContent=Number(row[key].toPrecision(5))
    cell.title=String(row[key])
   }
  }
  $('sweepNote').textContent='Bars show the score gap. The control is '+report.control+'. Win counts depend on the settings chosen in this model. The JSON download includes every setting.'
 }
 $('newOnly').onchange=drawSweep
 $('runSweep').onclick=async()=>{
  const id=sweepKey
  $('runSweep').disabled=true
  $('sweepStatus').textContent='Recomputing both designs and the control…'
  try{
   const res=await fetch('/sensitivity',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lab:name,A:pair[0],B:pair[1]})})
   if(!res.ok)throw Error()
   const data=await res.json()
   if(id!==sweepKey)return
   if(!data.ok)throw Error()
   report=data.result
   const matches=report.rows.every(r=>r.role==='additional'||pair.every((candidate,i)=>{
    const prior=r.role==='original'?candidate.score:candidate.check?.retest
    return Math.abs(prior-r[i?'B':'A'])<1e-9
   }))
   $('sweepStatus').textContent=matches?sweepHints[name]:'Recomputed scores differ from the saved pair. Check the model version before comparing.'
   $('sweepResults').hidden=false
   $('runSweep').textContent='Run again'
   drawSweep()
  }catch{
   if(id===sweepKey)$('sweepStatus').textContent='Could not run this test. Check the coordinator and try again.'
  }finally{
   if(id===sweepKey)$('runSweep').disabled=false
  }
 }
 function show(){
  resetSweep()
  box.style.setProperty('--tone',tones[name])
  const [a,b]=pair,ref=state[name].reference
  slots.forEach((select,i)=>{
   const current=pair[i], match=rows.findIndex(r=>identity(r)===identity(current))
   select.replaceChildren(...rows.map((r,j)=>new Option('#'+(j+1)+'  ·  '+fmt(r.score),j)))
   if(match<0)select.add(new Option('Earlier · '+fmt(current.score),-1))
   select.value=String(match)
   preview(i,current)
   $('source'+i).textContent=title(current)
  })
  const table=$('differences')
  table.replaceChildren()
  function line(label,x,y,metric=false){
   const tr=table.insertRow(),th=document.createElement('th')
   th.scope='row';th.textContent=label;tr.append(th)
   for(const v of [x,y]){
    const td=tr.insertCell()
    td.textContent=metric?fmt(v):Array.isArray(v)?v.join(', ')||'None':v??'—'
    if(metric&&v>Math.min(x,y))td.className='higher'
   }
   if(JSON.stringify(x)!==JSON.stringify(y))tr.className='changed'
  }
  line('Score',a.score,b.score,true)
  const checked=!!(ref&&a.check&&b.check)
  $('condition').hidden=!checked
  if(checked){
   line('Retest',a.check.retest,b.check.retest,true)
   line('Beat both controls',a.check.improved?'Yes':'No',b.check.improved?'Yes':'No')
   $('condition').textContent=ref.label+' · control '+fmt(a.check.baseline)+'. '+ref.condition+' · control '+fmt(a.check.control)+'. Both tests use the same model.'
  }
  const left=describe(a),right=describe(b)
  for(const k of new Set([...Object.keys(left),...Object.keys(right)]))line(k,left[k],right[k])
  $('gap').textContent='B − A   ·   Score '+delta(b.score-a.score)+(checked?'   ·   Retest '+delta(b.check.retest-a.check.retest):'')
  const canRestore=!saved&&!!readSaved()
  $('restorePair').hidden=!canRestore
  $('pinPair').textContent=saved?'Unsave pair':canRestore?'Replace saved pair':'Save pair'
  $('pairNote').textContent=saved?'Saved in this browser.':'Save to keep these two results after reloading.'
  $('bestTest').hidden=!checked
  $('bestTest').disabled=rows.filter(r=>r.check).length<2
  $('topPair').disabled=rows.length<2
 }
 function choose(next){
  pair=next
  pairs.set(name,pair)
  saved=false
  try{saved=localStorage.getItem(key(name))===JSON.stringify(pair)}catch{}
  show()
 }
 slots.forEach((select,i)=>select.onchange=()=>{
  const r=rows[Number(select.value)]
  if(!r)return
  const next=pair.slice()
  if(identity(r)===identity(next[1-i]))next[1-i]=next[i]
  next[i]=r
  choose(next)
 })
 $('topPair').onclick=()=>choose(rows.slice(0,2))
 $('bestTest').onclick=()=>{
  const ranked=rows.filter(r=>r.check).sort((a,b)=>b.check.retest-a.check.retest)
  choose([rows[0],ranked.find(r=>identity(r)!==identity(rows[0]))])
 }
 function readSaved(){
  try{
   const stored=JSON.parse(localStorage.getItem(key(name)))
   if(Array.isArray(stored)&&stored.length===2&&stored.every(r=>Number.isFinite(r?.score)))return stored
  }catch{}
 }
 $('restorePair').onclick=()=>{
  const stored=readSaved()
  if(stored)choose(stored)
  else show()
 }
 $('pinPair').onclick=()=>{
  try{
   if(saved)localStorage.removeItem(key(name))
   else localStorage.setItem(key(name),JSON.stringify(pair))
   saved=!saved
   show()
  }catch{$('pairNote').textContent='Browser storage unavailable. Download the pair to keep it.'}
 }
 $('exportPair').onclick=()=>{
  const data={lab:name,reference:state[name].reference,A:pair[0],B:pair[1]}
  if(report)data.sensitivity=report
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  a.download='qwxrk-lab-'+name+'-comparison.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),4000)
 }
 // A scan is a snapshot. Refresh only on request so a new batch cannot move
 // the plotted choices while the user is inspecting a trade-off.
 const archive=$('archiveLab'),limit=$('lossLimit'),plot=$('tradePlot')
 let archiveName,requestId=0,selected
 function setupArchive(){
  archive.hidden=!state[name].reference
  if(archiveName===name){
   if(!$('tradeSpace').hidden)syncLeader()
   return
  }
  archiveName=name
  requestId++
  archive.style.setProperty('--tone',tones[name])
  $('tradeSpace').hidden=true
  $('scanArchive').disabled=false
  $('archiveCount').textContent=num(state[name].jobs)+' completed batches'
  $('scanStatus').textContent=''
  if(archive.open&&!archive.hidden)scan()
 }
 archive.ontoggle=()=>{
  if(archive.open&&!archive.hidden&&$('tradeSpace').hidden)scan()
 }
 $('scanArchive').onclick=scan
 async function scan(){
  const id=++requestId
  $('tradeSpace').hidden=true
  $('scanArchive').disabled=true
  $('scanStatus').textContent='Reading saved batch results…'
  try{
   const response=await fetch('/frontier/'+name)
   if(!response.ok)throw Error()
   const data=await response.json()
   if(id!==requestId)return
   const {jobs,checked,skipped,points}=data
   $('archiveCount').textContent=num(jobs)+' batches scanned'
   $('scanStatus').textContent=num(checked)+' recorded retests · '+num(skipped)+' entries without usable scores · '+num(points.length)+' trade-off'+(points.length===1?'':'s')
   if(!points.length){
    $('scanStatus').textContent+=' · Waiting for a batch with both scores.'
    return
   }
   chart(points)
   $('tradeSpace').hidden=false
  }catch{
   if(id===requestId)$('scanStatus').textContent='Could not read the archive. Refresh to try again.'
  }finally{
   if(id===requestId)$('scanArchive').disabled=false
  }
 }
  function syncLeader(){
   const same=rows.length&&identity(rows[0])===identity(selected)
   $('useTrade').disabled=!rows.length||!!same
   $('useTrade').textContent=same?'Already the current leader':'Compare with current leader'
  }
 function chart(points){
  const first=points[0],last=points.at(-1)
  const loss=r=>100*(first.score-r.score)/(Math.abs(first.score)||1)
  const max=loss(last),low=first.check.retest,high=last.check.retest
  const percent=v=>Number(v.toPrecision(4))+'%'
  const x=r=>max?100*loss(r)/max:50
  const y=r=>high===low?50:100*(high-r.check.retest)/(high-low)
  limit.max=max||1;limit.value=max;limit.disabled=!max
  $('bestOriginal').textContent='0%'
  $('maxLoss').textContent=percent(max)
  $('tradeHelp').textContent=state[name].reference.condition+'. Each point gives the highest recorded retest at its score or better. Loss is relative to the best archived score with a retest. Selecting a point does not change the search.'
  plot.replaceChildren()
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
  svg.setAttribute('viewBox','0 0 100 100')
  svg.setAttribute('preserveAspectRatio','none')
  const path=document.createElementNS(svg.namespaceURI,'path')
  path.setAttribute('d','M'+x(first)+' '+y(first)+points.slice(1).map(r=>' H'+x(r)+' V'+y(r)).join(''))
  path.setAttribute('fill','none')
  path.setAttribute('stroke',tones[name])
  path.setAttribute('stroke-width','2')
  path.setAttribute('vector-effect','non-scaling-stroke')
  svg.append(path);plot.append(svg)
  for(const t of high===low?[50]:[0,50,100]){
   const tick=document.createElement('small')
   tick.style.top=t+'%';tick.textContent=Number((high-(high-low)*t/100).toPrecision(4))
   plot.append(tick)
  }
  const dots=points.map((r,i)=>{
   const dot=document.createElement('button')
   dot.title='Loss '+percent(loss(r))+' · retest '+fmt(r.check.retest)
   dot.setAttribute('aria-label',dot.title)
   dot.style.left=x(r)+'%';dot.style.top=y(r)+'%'
   dot.onclick=()=>pick(i)
   plot.append(dot)
   return dot
  })
  function pick(i,budget=loss(points[i])){
   selected=points[i]
   limit.value=budget
   limit.setAttribute('aria-valuetext',percent(budget))
   $('lossText').textContent=percent(budget)
   dots.forEach((dot,j)=>dot.setAttribute('aria-pressed',i===j))
   $('tradeVerdict').textContent='Score '+fmt(selected.score)+' ('+percent(loss(selected))+' loss) · Retest '+fmt(selected.check.retest)+' ('+delta(selected.check.retest-low)+' vs best score candidate).'
   syncLeader()
  }
  limit.oninput=()=>{
   const budget=Number(limit.value)
   pick(points.findLastIndex(r=>loss(r)<=budget+1e-12),budget)
  }
  $('noLoss').onclick=()=>pick(0)
  $('allLoss').onclick=()=>pick(points.length-1)
  pick(points.length-1)
 }
 $('useTrade').onclick=()=>{
  if(!rows.length||identity(rows[0])===identity(selected))return
  box.hidden=false
  choose([rows[0],selected])
  box.scrollIntoView({block:'start'})
  slots[1].focus({preventScroll:true})
 }
 // Each screen uses one fixed set of designs, independent of subsequent polls.
 const ranking=$('rankLab')
 let rankName,rankRequest=0,snapshot,active,ordered,picks
 function setupRanking(){
  ranking.hidden=!state[name].reference
  if(rankName===name)return
  rankName=name
  rankRequest++
  snapshot=null
  ranking.style.setProperty('--tone',tones[name])
  $('rankBody').hidden=true
  $('rankRun').disabled=false
  $('rankStatus').textContent=''
  if(ranking.open&&!ranking.hidden)loadRanks()
 }
 ranking.ontoggle=()=>{
  if(ranking.open&&!ranking.hidden&&!snapshot&&!$('rankRun').disabled)loadRanks()
 }
 $('rankRun').onclick=loadRanks
 async function loadRanks(){
  const id=++rankRequest
  $('rankRun').disabled=true
  $('rankBody').hidden=true
  $('rankStatus').textContent='Replaying shortlisted designs and archived trade-offs across all settings…'
  try{
   const response=await fetch('/screen/'+name)
   if(!response.ok)throw Error()
   const data=await response.json()
   if(id!==rankRequest)return
   snapshot=data
   const n=data.candidates.length
   if(!n){
    $('rankStatus').textContent='Waiting for the first completed candidates.'
    return
   }
   $('rankStatus').textContent=n+' distinct designs from '+data.shortlist+' shortlist entries and '+data.frontier+' archived trade-offs · '+num(data.jobs)+' batches scanned.'
   $('rankParameter').textContent=data.panel.label
   $('rankSettings').replaceChildren(...data.panel.rows.map((r,i)=>{
    const label=document.createElement('label'),input=document.createElement('input')
    input.type='checkbox'
    input.onchange=()=>setConditions(active.map((v,j)=>i===j?input.checked:v))
    label.append(input,r.setting+(r.role==='additional'?'':' · '+r.role))
    return label
   }))
   setConditions(data.panel.rows.map(()=>true))
   $('rankBody').hidden=false
  }catch{
   if(id===rankRequest)$('rankStatus').textContent='Could not rank the designs. Refresh results to retry.'
  }finally{
   if(id===rankRequest)$('rankRun').disabled=false
  }
 }
 function setConditions(flags){
  active=flags
  const single=flags.filter(Boolean).length===1
  $('rankSettings').querySelectorAll('input').forEach((input,i)=>{
   input.checked=flags[i]
   input.disabled=single&&flags[i]
  })
  rankDesigns()
 }
 $('rankAll').onclick=()=>setConditions(active.map(()=>true))
 $('rankExtra').onclick=()=>setConditions(snapshot.panel.rows.map(r=>r.role==='additional'))
 $('rankMode').onchange=rankDesigns
 function rankDesigns(){
  const mode=$('rankMode').value,group=snapshot.candidates
  const conditions=snapshot.panel.rows.filter((_,i)=>active[i])
  const best=conditions.map(r=>Math.max(...group.map(c=>r[c.code])))
  const low=conditions.map(r=>Math.min(...group.map(c=>r[c.code])))
  ordered=group.map(({code})=>{
   const scores=conditions.map(r=>r[code])
   const gaps=scores.map((s,i)=>best[i]-s)
   const gap=Math.max(...gaps)
   return {code,gap,limiting:conditions[gaps.indexOf(gap)].setting,
    mean:scores.reduce((a,b)=>a+b,0)/scores.length,floor:Math.min(...scores),
    beats:scores.filter((v,i)=>v>conditions[i].control+1e-12).length}
  }).sort((a,b)=>mode==='gap'?a.gap-b.gap:b[mode]-a[mode])
  const top=ordered[0],ties=ordered.filter(r=>r[mode]===top[mode]).length
  picks=[top.code,ordered.find(r=>r.code==='S1'&&r!==top)?.code||ordered[1]?.code]
  $('rankExplain').textContent={
   gap:'For each setting, subtract the design’s score from the best candidate score. Rank by the smallest of the resulting worst gaps.',
   mean:'Each selected setting contributes equally to the average. Higher is better.',
   floor:'Rank by the lowest score each design earns across the selected settings. Higher is better.'
  }[mode]
  const misses=conditions.filter(r=>r[top.code]<=r.control+1e-12).map(r=>r.setting)
  $('rankFinding').textContent=top.code+(ties>1?' ties for first with '+(ties-1)+' other design'+(ties===2?'':'s'):' ranks first')+'. Its largest gap is '+fmt(top.gap)+' at '+snapshot.panel.label.toLowerCase()+' '+top.limiting+'. It beats the control in '+top.beats+' of '+conditions.length+' settings.'+(misses.length?' It ties or falls below the control at '+misses.join(', ')+'.':'')
  $('rankHead').replaceChildren()
  const heading=$('rankHead').insertRow()
  for(const text of ['Compare', {gap:'Worst gap',mean:'Average',floor:'Minimum'}[mode],...conditions.map(r=>r.setting)]){
   const cell=document.createElement('th')
   cell.scope='col';cell.textContent=text;heading.append(cell)
  }
  $('rankRows').replaceChildren()
  for(const item of ordered){
   const tr=$('rankRows').insertRow(),th=document.createElement('th')
   th.scope='row'
   for(const [side,text] of ['A','B'].entries()){
    const button=document.createElement('button')
    button.textContent=text
    button.dataset.code=item.code;button.dataset.side=side
    button.setAttribute('aria-label','Set '+item.code+' as '+text)
    button.onclick=()=>{
     if(picks[1-side]===item.code)picks.reverse()
     else picks[side]=item.code
     markPicks()
    }
    button.disabled=group.length<2
    th.append(button)
   }
   th.append(' '+item.code)
   tr.append(th)
   const metric=tr.insertCell()
   metric.className='rankMetric';metric.textContent=fmt(item[mode])
   conditions.forEach((r,i)=>{
    const cell=tr.insertCell(),v=r[item.code]
    const intensity=best[i]===low[i]?1:(v-low[i])/(best[i]-low[i])
    cell.style.background='color-mix(in srgb,var(--tone) '+(4+25*intensity)+'%,transparent)'
    if(v===best[i])cell.className='bestCell'
    cell.textContent=fmt(v)
    cell.title=item.code+' · '+r.setting+' · '+v
    if(v<=r.control+1e-12){
     cell.classList.add('belowControl')
     cell.title+=' (at or below control)'
     cell.setAttribute('aria-label',cell.title)
    }
   })
  }
  const control=$('rankRows').insertRow()
  control.insertCell().textContent='Control'
  control.insertCell().textContent='—'
  for(const r of conditions)control.insertCell().textContent=fmt(r.control)
  $('rankLegend').textContent='S = shortlist rank. F = archived trade-off number. Brighter cells score higher within a column. Outlines mark the best designs. A dot marks scores at or below the control. The control ('+snapshot.panel.control+') is excluded from ranking.'
  $('rankScroll').scrollTo(0,0)
  markPicks()
 }
 function markPicks(){
  for(const b of $('rankRows').querySelectorAll('button'))b.setAttribute('aria-pressed',picks[b.dataset.side]===b.dataset.code)
  $('rankCompare').disabled=!picks[1]
  $('rankPick').textContent=picks[1]?'A = '+picks[0]+' · B = '+picks[1]+' · Comparison shows all settings':'Waiting for a second design'
 }
 $('rankCompare').onclick=()=>{
  const [a,b]=picks
  box.hidden=false
  choose(picks.map(code=>snapshot.candidates.find(c=>c.code===code).candidate))
  report={...snapshot.panel,rows:snapshot.panel.rows.map(r=>({
   setting:r.setting,value:r.value,role:r.role,A:r[a],B:r[b],control:r.control
  }))}
  $('newOnly').checked=false
  $('sweepResults').hidden=false
  $('sweepStatus').textContent=sweepHints[name]
  $('runSweep').textContent='Run again'
  drawSweep()
  box.scrollIntoView({block:'start'})
  slots[0].focus({preventScroll:true})
 }
 $('rankExport').onclick=()=>{
  const data={...snapshot,mode:$('rankMode').value,selectedSettings:snapshot.panel.rows.filter((_,i)=>active[i]).map(r=>r.value),ranking:ordered,picks}
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  link.download='qwxrk-lab-'+name+'-ranking.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),4000)
 }
 function update(lab,list){
  const id=lab+JSON.stringify(list.map(identity))
  if(signature===id)return
  signature=id;name=lab;rows=list
  setupRanking()
  setupArchive()
  const initial=pairs.get(name)||readSaved()
  box.hidden=!initial&&rows.length<2
  if(!box.hidden)choose(initial||rows.slice(0,2))
 }
 function compare(r){
  const other=rows.find(x=>identity(x)!==identity(r))
  if(!other)return
  choose([other,r])
  box.scrollIntoView({block:'start'})
  slots[1].focus({preventScroll:true})
 }
 function overview(){
  let count=0,changes=0
  for(const lab of names){
   const list=state[lab].top
   let button=$('retest-'+lab)
   if(list.length<2||!list.every(r=>r.check)){
    button?.remove()
    continue
   }
   count++
   const scores=list.map(r=>r.check.retest)
   const best=Math.max(...scores),winner=scores.indexOf(best)
   if(winner)changes++
   if(!button){
    button=document.createElement('button')
    button.id='retest-'+lab
    button.style.setProperty('--tone',tones[lab])
    button.innerHTML='<b></b><span aria-hidden="true"></span><small></small>'
    button.querySelector('b').textContent=lab[0].toUpperCase()+lab.slice(1)
    button.onclick=()=>{
     $(lab).click()
     $('bestTest').click()
     box.scrollIntoView({block:'start'})
     slots[1].focus({preventScroll:true})
    }
    $('retestLinks').append(button)
   }
   const signature=JSON.stringify(scores)
   if(button.dataset.scores===signature)continue
   button.dataset.scores=signature
   button.querySelector('small').textContent=winner?'#'+(winner+1)+' beats #1':scores.lastIndexOf(best)>0?'#1 ties for best':'#1 stays ahead'
   button.title=state[lab].reference.condition+' \u00b7 Retest scores in original rank order, scaled within this lab'
   const floor=Math.min(0,...scores),span=best-floor||1
   button.querySelector('span').replaceChildren(...scores.map((v,i)=>{
    const bar=document.createElement('i')
    bar.style.height=Math.max(4,100*(v-floor)/span)+'%'
    if(v===best)bar.className='best'
    bar.title='#'+(i+1)+' \u00b7 '+fmt(v)
    return bar
   }))
  }
  $('retests').hidden=!count
  $('retestSummary').textContent=changes+' of '+count+' leaders outscored'
 }
 return {update,compare,overview}
})()
