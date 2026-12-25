(()=>{
 const base='https://www.zooniverse.org/projects/'
 const projects={
  wise:['Backyard Worlds','marckuchner/backyard-worlds-planet-9','NEOWISE detections','Motion in W2 observations. The first field includes known brown dwarf WISE 0855−0714.'],
  tess:['Planet Hunters TESS','nora-dot-eisner/planet-hunters-tess','light curve samples','Strongest periodic dip per star. A period search also finds noise and stellar variability.'],
  galaxy:['Galaxy Zoo','zookeeper/galaxy-zoo','vote records','Galaxy Zoo 2 classifications with split votes. Images from SDSS DR18.'],
  roman:['Roman Galaxy Zoo','zookeeper/galaxy-zoo/classify/workflow/32526','catalog entries','Roman commissioning preview centered on a two-filter detection. White ticks mark the center.']
 }
 const cards={}, storage='fieldlab-reviews-v1'
 let reviews=JSON.parse(localStorage.getItem(storage)||'{}'),entries=[],last='',models={}
 $('citizenLink').onclick=()=>{$('overview').click()}
 function download(data,name){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  a.download=name+'.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),2000)
 }
 function evidence(e){
  return {project:projects[e.key][0],workflow:base+projects[e.key][1],source:e.row.source||e.batch.source,batch:e.batch.batch,
   processed:new Date(e.batch.created*1000).toISOString(),review:reviews[e.id]||{},measurement:e.row,
   model:models[e.key]?.model,forecast:models[e.key]?.predictions[e.id]}
 }
 function priority(e){
  const report=models[e.key],model=report?.model,p=report?.predictions[e.id]
  if(!p||!model||model.surrogate>=model.baseline)return 0
  // Adjust the review order locally using similar reviewed objects in the same project.
  let weight=0,votes=0
  for(const other of entries){
   if(other.key!==e.key)continue
   const status=reviews[other.id]?.status,q=report.predictions[other.id]
   if(!q||!['Follow up','Known object','Likely artifact'].includes(status))continue
   const w=1/(1+Math.abs(p.estimate-q.estimate)/model.baseline+Math.abs(p.priority-q.priority))
   votes+=w*(status==='Follow up'?1:-1)
   weight+=w
  }
  return p.priority+votes/(1+weight)
 }
 function queue(){
  const follow=entries.filter(e=>reviews[e.id]?.status==='Follow up')
  const pending=entries.filter(e=>!reviews[e.id]?.status).sort((a,b)=>priority(b)-priority(a))
  $('reviewCount').textContent=pending.length+' awaiting review · '+follow.length+' for follow-up · '+(entries.length-pending.length)+' reviewed'
  $('queue').replaceChildren(new Option('Jump to a review…',''))
  for(const e of [...follow,...pending])$('queue').add(new Option((reviews[e.id]?.status?'★ ':'')+projects[e.key][0]+' · '+e.row.title,e.id))
  $('packet').disabled=!entries.length
 }
 $('queue').onchange=()=>{
  const e=entries.find(v=>v.id===$('queue').value)
  if(e){cards[e.key].show(e.id);cards[e.key].card.scrollIntoView({block:'center'})}
 }
 $('packet').onclick=()=>download(entries.map(evidence),'Field-Lab-reviews')
 function graph(fig,key,r){
  fig.replaceChildren()
  if(r.image){
   const img=new Image();img.src='data:image/jpeg;base64,'+r.image;img.alt=r.title;img.height=215;fig.append(img);return
  }
  const canvas=document.createElement('canvas')
  canvas.width=800;canvas.height=400
  const c=canvas.getContext('2d')
  fig.append(canvas)
  if(r.preview){
   const img=new Image()
   img.onload=()=>{
    const w=img.width*.06
    c.drawImage(img,r.x*img.width-w/2,r.y*img.height-w/2,w,w,200,0,400,400)
    c.fillStyle='white';c.fillRect(400,158,2,22);c.fillRect(420,200,22,2)
   }
   img.src='/sky/'+r.preview
   canvas.setAttribute('aria-label','Roman WFI preview around '+r.title)
   return
  }
  const wise=key==='wise'
  const caption=wise?'East / north offsets (arcsec) · gold is latest':'Hours from dip center · relative flux (ppm)'
  canvas.setAttribute('aria-label',caption)
  const xy=r.points
  const xs=xy.map(p=>p[0]),ys=xy.map(p=>p[1])
  const x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys)
  const sx=630/(x1-x0||1),sy=wise?sx:268/(y1-y0||1)
  const X=x=>422+(x-(x0+x1)/2)*sx,Y=y=>161-(y-(y0+y1)/2)*sy
  c.font='21px system-ui';c.fillStyle='#bfd7d0';c.textAlign='center'
  for(let i=0;i<5;i++){
   const y=28+i*67
   c.fillStyle='#304849';c.fillRect(105,y,634,1)
   c.fillStyle='#bfd7d0';c.fillText(((161-y)/sy+(y0+y1)/2).toFixed(1),50,y+6)
   c.fillText((x0+i*(x1-x0)/4).toFixed(1),107+i*157.5,329)
  }
  c.fillText(caption,400,379)
  c.beginPath()
  for(const [x,y] of xy)c.lineTo(X(x),Y(y))
  c.lineWidth=2;c.strokeStyle='#609b92';c.stroke()
  xy.forEach(([x,y],i)=>{
   c.beginPath();c.arc(X(x),Y(y),wise?6:4,0,Math.PI*2)
   c.fillStyle=wise&&i===xy.length-1?'#ffd48b':'#9ceccd';c.fill()
  })
 }
 function create(key){
  const [title,url,unit,desc]=projects[key],card=document.createElement('article')
  card.id='project-'+key
  card.innerHTML='<div class=row><h2></h2><strong></strong></div><small></small><select aria-label="Observation"></select><div class=figure></div><p></p><p></p><code></code><div class="row actions"><a target=_blank rel=noopener>Project ↗</a><a target=_blank rel=noopener>Source ↗</a><a target=_blank rel=noopener>SIMBAD ↗</a><button>Evidence ↓</button></div><select aria-label="Review decision"><option value="">Unreviewed</option><option>Follow up</option><option>Known object</option><option>Likely artifact</option><option>Reviewed</option></select><input maxlength=500 placeholder="Local review notes" aria-label="Review notes">'
  const q=s=>card.querySelector(s),[picker,status]=card.querySelectorAll('select'),notes=q('input')
  const [project,source,lookup]=card.querySelectorAll('a')
  const summary=document.createElement('details')
  summary.className='audit'
  q('.actions').before(summary)
  project.href=base+url
  q('h2').textContent=title;q('p').textContent=desc
  picker.onchange=()=>show(picker.value)
  $('projects').append(card)
  function show(id){
   const e=entries.find(v=>v.id===id)
   if(!e)return
   const r=e.row
   const report=models[key]
   summary.hidden=!report?.model
   if(report?.model)modelSummary(summary,report.model,report.groups,report.predictions[id])
   picker.value=id
   q('strong').textContent=r.metric
   graph(q('.figure'),key,r)
   card.querySelectorAll('p')[1].textContent=r.note
   q('code').textContent='RA '+r.ra.toFixed(6)+'° · Dec '+r.dec.toFixed(6)+'°'
   source.href=r.source||e.batch.source
   lookup.href='https://simbad.cds.unistra.fr/simbad/sim-coo?Coord='+encodeURIComponent(r.ra+' '+r.dec)+'&Radius='+(key==='wise'?120:3)+'&Radius.unit=arcsec'
   q('button').onclick=()=>download(evidence(e),id)
   status.value=reviews[id]?.status||'';notes.value=reviews[id]?.notes||''
   status.onchange=notes.oninput=()=>{
    reviews[id]={status:status.value,notes:notes.value}
    localStorage.setItem(storage,JSON.stringify(reviews));queue()
   }
  }
  function refresh(batches){
   const id=picker.value,items=entries.filter(e=>e.key===key)
   picker.replaceChildren()
   for(const e of items)picker.add(new Option('B'+e.batch.batch+' · '+e.row.title,e.id))
   q('small').textContent=num(batches.reduce((n,b)=>n+b.count,0))+' '+unit+' · '+batches.length+(batches.length===1?' batch':' batches')
   for(const el of [status,notes,picker,q('button')])el.disabled=!items.length
   if(items.length)show(items.some(e=>e.id===id)?id:items[0].id)
   else q('.figure').textContent=batches.length?'No matches passed this screen':'Waiting for archive data'
  }
  return {card,show,refresh}
 }
 for(const key of Object.keys(projects))cards[key]=create(key)
 async function load(){
  try{
   const data=await(await fetch('/citizen.json')).json()
   const total=Object.values(data.reports).reduce((s,b)=>s+b.length,0)
   const complete=total===4*data.limit
   $('surveyToggle').disabled=complete||!data.enabled
   $('surveyToggle').textContent=complete?'Complete':data.paused?'Resume searches':'Pause searches'
   $('surveyState').textContent=total+' / '+4*data.limit+' archive searches · '+(complete?'Review ready':!data.enabled?'Archive environment unavailable':data.paused?'Paused after current batch':data.active?'Processing public data':data.failed?'Some sources unavailable. Retry scheduled.':'Next batch after a 20-minute break')
   models=data.models||{}
   const stamp=JSON.stringify([Object.values(data.reports).map(bs=>bs.map(b=>b.created)),models])
   if(stamp===last)return
   entries=Object.entries(data.reports).flatMap(([key,bs])=>bs.flatMap(batch=>batch.rows.map((row,i)=>({key,batch,row,id:key+'-'+batch.batch+'-'+i}))))
   updateRedLearning(models.red)
   for(const key in cards)cards[key].refresh(data.reports[key])
   queue()
   if(!last&&location.hash==='#citizen')$('citizen').scrollIntoView()
   last=stamp
  }catch(e){$('surveyState').textContent='Cannot load archive reports. Retrying…';console.error(e)}
 }
 $('surveyToggle').onclick=async()=>{await fetch('/citizen-toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});load()}
 load();setInterval(load,30000)
})()
