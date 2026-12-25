(()=>{
 let report,timer
 const fmt=v=>Array.isArray(v)?v.map(fmt).join(', '):Number(v.toPrecision(5)).toString()
 const interval=v=>v?v.map(fmt).join(' to '):'too few blocks'
 const labels={wise:'Backyard Worlds',tess:'Planet Hunters TESS',galaxy:'Galaxy Zoo',roman:'Roman Galaxy Zoo',red:'Roman red sources'}
 function displayStudy(){
  const study=report.studies[$('studyName').value],h=study.hypothesis
  $('question').textContent=h?.question||'More observations needed'
  $('comparisons').replaceChildren()
  if(h){
   const table=document.createElement('table')
   table.innerHTML='<tr><th>Sample</th><th>Above</th><th>At or below</th></tr>'
   const max=Math.max(1e-12,...[h.train,h.test,h.fresh].filter(Boolean).flatMap(r=>[Math.abs(r.high),Math.abs(r.low)]))
   for(const [title,r] of [['Selection',h.train],['Held out',h.test],['Fresh draws',h.fresh]]){
    if(!r)continue
    const row=table.insertRow()
    row.insertCell().textContent=title
    for(const [value,color] of [[r.high,tones.lattice],[r.low,tones.water]]){
     const cell=row.insertCell()
     cell.textContent=fmt(value)
     cell.className='cellBar'
     cell.style.setProperty('--length',100*Math.abs(value)/max+'%')
     cell.style.setProperty('--bar-color',color)
    }
   }
   $('comparisons').append(table)
   for(const [label,r,result] of [['Held out',h.test,h.verdict],['Fresh draws',h.fresh,h.freshVerdict]]){
    if(!result)continue
    const p=document.createElement('p')
    p.textContent=label+' · '+result+(r?' · Difference '+fmt(r.delta)+' (95% interval '+interval(r.interval)+')':'')
    if(result!=='Direction repeated')p.className='attention'
    $('comparisons').append(p)
   }
  }
  $('caution').textContent=study.note
  const n=study.checks.filter(c=>c.agrees).length
  $('agreement').textContent=n+' / '+study.checks.length+' agree'
  $('agreement').className=n===study.checks.length?'':'attention'
  $('caseName').replaceChildren()
  study.ids.forEach((id,i)=>$('caseName').add(new Option((study.checks[i].agrees?'✓ ':'Review · ')+id,i)))
  $('caseName').onchange=()=>{
   const r=study.checks[Number($('caseName').value)]
   $('method').textContent=r.method||'Check unavailable'
   $('checkNumbers').textContent=r.reason||'Original '+fmt(r.expected)+' · Second calculation '+fmt(r.computed)+' · Difference '+fmt(r.error)+' · Tolerance '+fmt(r.tolerance)
  }
  $('caseName').selectedIndex=Math.max(0,study.checks.findIndex(r=>!r.agrees))
  $('caseName').onchange()
  $('crossref').textContent='Crossref · '+study.refs.query+' · '+(study.refs.retrieved?.slice(0,10)||'Offline, no cached results')+' · '+(study.refs.comparison||'')
  $('papers').replaceChildren()
  for(const ref of study.refs.papers){
   const li=document.createElement('li'),a=document.createElement('a')
   a.href='https://doi.org/'+ref.doi;a.target='_blank';a.rel='noopener'
   a.textContent=ref.title
   const terms=ref.featureTerms?.length?ref.featureTerms:ref.shared?.length?ref.shared:ref.overlap
   li.append(a,' · '+(ref.year||'undated')+' · '+terms.join(', '))
   $('papers').append(li)
  }
 }
 async function load(){
  clearTimeout(timer)
  let wait=60000
  try{
   const response=await fetch('/research.json')
   if(!response.ok)throw Error('Report unavailable')
   const {running,error,report:latest}=await response.json()
   if(running)wait=3500
   $('rebuild').disabled=running
   $('rebuild').textContent=running?'Analyzing…':'Run analysis'
   $('paper').hidden=$('bundle').hidden=$('researchBody').hidden=!latest
   $('reportStatus').textContent=error||(latest?Object.keys(latest.studies).length+' workflows · '+new Date(latest.created).toLocaleString()+' · '+(running?'Updating in background':'Refreshes every six hours and after archive updates'):'Preparing first report…')
   if(!latest||report?.created===latest.created)return
   report=latest
   const t=report.transfer
   $('transferResult').textContent=t.verdict
   $('transferResult').className=t.verdict==='Direction repeated'?'':'attention'
   $('transferText').textContent='Does spreading connections across more nodes help both designs? Each field compares '+t.n+' pairs with the same amount of material.'
   $('transferStats').replaceChildren()
   for(const [key,label,value,range] of [['network','Network resilience',t.source,t.sourceCI],['lattice','Truss stiffness per length',t.target,t.targetCI]]){
    const item=document.createElement('div')
    item.style.setProperty('--tone',tones[key])
    item.innerHTML='<label>'+icon(key)+label+'</label><b></b><small></small>'
    item.querySelector('b').textContent=(value>0?'+':'')+fmt(value)
    item.querySelector('small').textContent=interval(range)
    $('transferStats').append(item)
   }
   const selected=$('studyName').value
   $('studyName').replaceChildren()
   for(const name of Object.keys(report.studies))$('studyName').add(new Option(labels[name]||name[0].toUpperCase()+name.slice(1)+' Field',name))
   if(report.studies[selected])$('studyName').value=selected
   displayStudy()
  }catch(e){$('reportStatus').textContent='Report temporarily unavailable. Retrying…';wait=6000}
  finally{if(tab==='research')timer=setTimeout(load,wait)}
 }
 $('studyName').onchange=displayStudy
 $('rebuild').onclick=async()=>{
  $('rebuild').disabled=true
  try{await fetch('/research-run',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})}
  finally{load()}
 }
 $('deskButton').onclick=()=>{
  tab='research'
  render()
  $('research').hidden=false
  load()
 }
 if(location.hash==='#research')$('deskButton').click()
})()
