// Six destinations share one editor, notebook and evidence journal.
;(()=>{
 const desktop=!window.publicLab
 const titles=desktop?
  {home:'Home',explore:'Explore',research:'Research',analyze:'Analyze',reproduce:'Reproduce',notebook:'Notebook',publish:'Publish'}:
  {home:'Home',explore:'Explore',research:'Research',analyze:'Analyze',notebook:'Notebook',publish:'Publish'}
 const hints={
  home:'Ask a question, try a study or pick up where you left off.',
  explore:'Search the experiment library. Inspect a recorded project before running it.',
  research:'Choose a method, review the inputs and run the experiment locally.',
  analyze:'Compare the calculation with its prediction and inspect the evidence.',
  reproduce:'Replay the same inputs and method. A match checks repeatability. Independent replication requires fresh evidence.',
  notebook:'Resume a saved study, record observations and plan follow-up experiments.',
  publish:'Prepare files for review. All downloads stay local until you share them.'
 }
 const experiments=[
  ['transit','Measure a star’s dip','Adjust the TESS time window','M1 8L10 7 19 10 30 7 38 12 44 30 53 34 61 30 67 12 76 7 85 9 99 7'],
  ['rain','Route the rain','Test a channel capacity','M5 4l26 17v14M22 4l9 8 12 12v11M39 4l11 10v21M61 4L50 14M78 4l-9 8-12 12v11M95 4L69 21v14'],
  ['grid','Avoid three in a line','Place points on a 6 × 6 grid','M20 5h1m25 0h1m25 0h1M32 17h1m25 0h1m25 0h1M20 30h1m37 0h1m13 0h1']
 ]
 const icons=[
  'M3 10 12 3l9 7v10h-6v-6H9v6H3Z',
  'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
  'M8 3h8m-6 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10',
  'M3 3v18h18M8 16v-4m5 4V6m5 10V9',
  'M5 3h15v18H5zM9 3v18m3-13h5m-5 4h4M3 7h3m-3 5h3m-3 5h3',
  'M12 15V3m-5 5 5-5 5 5M4 13v7h16v-7'
 ]
 const nav=document.querySelector('#sidebar nav')
 const stage=document.createElement('div')
 stage.id='workStage'
 stage.hidden=true
 stage.setAttribute('role','main')
 $('welcome').after(stage)
 const questionBox=$('notebook'),questionAnchor=document.createComment('question box')
 if(questionBox&&!window.publicLab)questionBox.before(questionAnchor)
 const host=$('portableLab'),anchor=document.createComment('project editor')
 host.before(anchor)
 const routes=Object.keys(titles)
 if(desktop)icons.splice(4,0,'M4 11a8 8 0 1 1 2 7M4 5v6h6m-1 2 2 2 5-6')
 nav.querySelector('.sectionLabel').textContent='Tools'
 nav.insertAdjacentHTML('afterbegin','<div class="sectionLabel">Workspace</div>'+routes.map((key,i)=>
  `<a href="#work/${key}" data-space-link="${key}"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[i]}"/></svg>${titles[key]}</a>`).join(''))
 const links=[...nav.querySelectorAll('[data-space-link]')]
 $('crumb').after(Object.assign(document.createElement('button'),{id:'commandKey',textContent:'Find  ·  Ctrl K',title:'Find a destination or experiment'}))
 stage.innerHTML=`<style>
 body[data-space] main,body[data-space] #export,body[data-space] #welcome{display:none!important}
 body[data-space] nav .active{background:transparent;color:#c9c8c1}
 nav a[aria-current=page]{background:#452825;color:#ffb29e;box-shadow:inset 3px 0 var(--brand)}
 #workStage{max-width:1210px;margin:auto;padding:clamp(22px,4vw,52px) var(--space) 80px;overflow-wrap:anywhere}
 #workStage h1{font-size:clamp(30px,3vw,42px);outline:0}
 #workStage p{line-height:1.6;color:#c9c8c1}
 #workStage h2{font-size:23px;text-wrap:balance}
 #workStage button,#commandKey{min-height:38px}
 #workStage button.primary,#workStage .forward{background:var(--oxide);color:var(--paper);border-color:transparent}
 #workStage button.primary:hover,#workStage .forward:hover{background:var(--oxide-hover)}
 #workStage .tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:18px 0}
 #workStage .tools:empty{display:none}
 #workStage .kicker{font:700 11px/1.4 Arial,sans-serif;text-transform:uppercase;letter-spacing:.13em;color:#ff9882;font-weight:650}
 #workStage .feature{border:1px solid #864538;border-radius:18px;background:radial-gradient(ellipse at 85% 20%,#452825,transparent 68%),#192023;display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:28px;padding:clamp(20px,3vw,38px);margin:26px 0}
 #workStage .feature h2{font-size:clamp(26px,2.6vw,36px);line-height:1.16;margin:14px 0}
 #workStage .feature p{color:#e5e2da;max-width:50ch}
 #workStage .feature svg{display:block;width:100%;height:auto}
 #workStage .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:12px;margin:14px 0 26px}
 #workStage .tile{display:flex;align-items:start;flex-direction:column;text-align:left;justify-content:flex-start;gap:10px;padding:19px;background:#192023;border:1px solid #384144;border-radius:14px;min-width:0}
 #workStage .tile:hover{border-color:#f3745f;background:#322322}
 #workStage .tile strong{color:#f7f4ec;font:400 19px/1.28 var(--display);letter-spacing:-.012em}
 #workStage .tile small{color:#c9c8c1;margin-top:auto}
 #workStage .tools input,#workStage .tools select,#quickFind input{background:#151c1f;border:1px solid #626969;border-radius:9px;padding:12px;color:#fff;font:inherit;max-width:100%}
 #searchStudies{flex:1;min-width:min(100%,230px)}
 #workStage #portableLab{margin:18px 0;padding:clamp(14px,2vw,24px);min-width:0}
 #workStage #portableLab :is(input,textarea,select){font-size:15px}
 #workStage #portableLab label{font-size:14px}
 #workStage #portableLab summary{cursor:pointer;color:#ffb29e;padding:10px 0}
 #workStage #pShelf{margin-bottom:12px}
 #workStage #pBook,#workStage #pEvidence{margin-top:0;padding-top:0;border:0}
 #workStage #pStatus:empty{display:none}
 #workStage #pStatus.warn{color:#ffd098}
 #workStage #pFinding{font-size:19px;color:#f7f4ec}
 #phaseChart svg{display:block;width:min(100%,510px);margin:auto}
 #workStage:not([data-view=analyze]) :is(#phaseChart,#runDetails){display:none}
 #workStage #pOutput{max-height:320px}
 #workStage #pForm{margin-top:15px}
 #workStage #pCollection{display:none}
 #workStage:not([data-view=research]) :is(#pSetup,#pAdvanced,#pForm),
 #workStage:not([data-view=notebook]) :is(#pJournal,#pShelf),
 #workStage:not([data-view=publish]) #pExports,
 #workStage:not([data-view=analyze]) :is(#pAdvice,#pFinding,#pOutput,#pPaired,#pDecision),
 #workStage:not([data-view=publish],[data-view=analyze]) #pEvidence,
 #workStage:not([data-view=notebook],[data-view=publish]) #pBook,
 #workStage:is([data-view=home],[data-view=explore]) #portableLab:has(#pStatus:empty){display:none}
 #workStage:is([data-view=home],[data-view=explore]) #portableLab:has(#pStatus:not(.warn)){display:none}
 #workStage #pTimeline pre,#workStage #portableLab pre{overflow:auto;max-width:100%}
 #workStage #pSetup>div:first-child,#workStage #pSetup>p{display:none}
 #workStage .context{background:#192023;padding:16px 18px;border-radius:12px;border:1px solid #384144}
 #workStage .context p{margin:6px 0}
 #quickFind{width:min(540px,94vw);padding:18px;border:1px solid #626969;border-radius:16px;background:#192023;color:white}
 #quickFind::backdrop{background:#05060bc9}
 #quickFind input{width:100%;margin:12px 0}
 #commands{max-height:50vh;overflow:auto}
 #commands button{width:100%;justify-content:flex-start;text-align:left;background:transparent;border:0;padding:12px}
 #commands button:is(:hover,:focus){background:#452825;outline-offset:-2px}
 @media(max-width:760px){#workStage .feature{grid-template-columns:1fr;gap:16px}#workStage .feature svg{max-height:185px}#commandKey{font-size:12px;padding:5px 8px}body:not([data-space]) #commandKey{display:none}}
 </style>
 <div class="row"><h1 id="workTitle" tabindex="-1"></h1><button class="forward" id="workNew">+ New project</button></div>
 <p id="workHint"></p>
 <div id="workHome">
  <div id="openWork" class="context" hidden>
   <div class="kicker">Open in this tab</div>
   <p id="openQuestion"></p>
   <p id="openProgress" role="status"></p>
   <div class="tools">
    <button id="returnProject" data-go="research">Continue project</button>
    <button id="returnResult" data-go="analyze">View result</button>
    <button id="returnBook" data-go="notebook">Open notebook</button>
   </div>
  </div>
  <div class="feature">
   <div><div class="kicker">Featured study &nbsp; / &nbsp; NASA TESS</div>
    <h2>Would the dip return six months later?</h2>
    <p>Check a prediction against three observed cycles of π Mensae. Find out why the missing fourth cycle matters.</p>
    <button id="tryForecast" class="forward" disabled>Inspect the forecast →</button>
   </div>
   <div id="skyPreview"></div>
  </div>
  <div class="row"><h2>Recent notebooks</h2><button data-go="notebook">View all →</button></div>
  <div id="recentWork" class="tiles"></div>
  <div class="tools"><button data-go="explore">Explore experiments</button><button id="firstLesson">First experiment · Compare shapes</button><button id="workOverview">Running labs →</button></div>
 </div>
 <div id="workExplore" hidden>
 <div class="tools"><input id="searchStudies" type="search" placeholder="Search questions, methods or topics" aria-label="Search experiments"><select id="studyGroup" aria-label="Discipline"><option value="">All disciplines</option></select></div>
 <p id="foundStudies" role="status">Loading experiments…</p><div id="studyTiles" class="tiles"></div>
 </div>
 <div class="context" id="workContext" hidden><strong id="workQuestion"></strong><p id="workState"></p><div id="workActions" class="tools"></div></div>
 <div id="editorSlot"></div>
 <div class="tools" id="workNext"></div>`
 document.body.insertAdjacentHTML('beforeend',`<dialog id="quickFind" aria-label="Find in qwxrk lab"><div class="row"><strong>Go to a workspace or experiment</strong><button id="closeFind">Close</button></div><input type="search" id="queryWork" aria-label="Find" placeholder="Type to find…"><div id="commands"></div></dialog>`)


 const chart=document.createElement('div'),details=document.createElement('details')
 chart.id='phaseChart'
 details.id='runDetails'
 details.hidden=true
 details.innerHTML='<summary>Calculation details</summary><pre></pre>'
 $('editorSlot').before(chart)
 $('editorSlot').after(details)
 let current='',catalog=[],last=null,lesson=null
 const label=()=>titles[current]||''
 function go(key,push=true){
  if(desktop&&key==='discover')key='explore'
  if(desktop&&key==='investigate')key='research'
  if(!routes.includes(key))return
  if(!$('welcome').hidden)$('overview').click()
  $('shade').click()
  const path=window.publicLab?.path(key)||'#work/'+key
  if(push&&location.hash!==path)history.pushState(null,'',path)
  current=key
  document.body.dataset.space=stage.dataset.view=key
  stage.hidden=false
  if(host.parentNode!==$('editorSlot'))$('editorSlot').append(host)
  for(const a of links){
   if(a.dataset.spaceLink===key)a.setAttribute('aria-current','page')
   else a.removeAttribute('aria-current')
  }
  $('locationName').textContent=$('workTitle').textContent=label()
  if(desktop){
   for(const item of $('studySteps').children){
    if(item.dataset.go===key)item.setAttribute('aria-current','step')
    else item.removeAttribute('aria-current')
   }
   $('stagePicker').value=key
  }
  $('workHint').textContent=hints[key]
  if(questionAnchor.parentNode){
   if(key==='home'||key==='research')$('workHome').before(questionBox)
   else questionAnchor.after(questionBox)
   notebook.update()
  }
  $('workHome').hidden=key!=='home'
  $('workExplore').hidden=key!=='explore'
  $('workNew').hidden=key==='research'
  sync()
  window.scrollTo(0,0)
  $('workTitle').focus({preventScroll:true})
 }
 function leave(){
  if(!current)return
  current=''
  delete document.body.dataset.space
  stage.hidden=true
  anchor.after(host)
  if(questionAnchor.parentNode)questionAnchor.after(questionBox)
  links.forEach(a=>a.removeAttribute('aria-current'))
  if(state)render()
 }
 function route(){
  const hash=location.hash.slice(1)
  if(!hash||hash==='work/home')go('home',false)
  else if(hash.startsWith('work/'))go(window.publicLab?.route(hash)||hash.slice(5),false)
  else leave()
 }
 nav.addEventListener('click',e=>{
  const a=e.target.closest('a,button')
  if(!a||a.target==='_blank')return
  if(a.dataset.spaceLink){
   e.preventDefault()
   go(a.dataset.spaceLink)
  }else leave()
 },true)
 $('controlLink').addEventListener('click',leave)
 window.addEventListener('hashchange',route)
 const button=(text,action)=>{
  const b=document.createElement('button')
  b.textContent=text
  b.onclick=action
  return b
 }
 function sync(){
  if(!current)return
  if(window.publicLab)return window.publicLab.render(current,catalog,go,preview,tile,experimentTiles)
  const editing=!$('pForm').hidden, saved=!$('pBook').hidden, evidence=!$('pEvidence').hidden
  updateLesson()
  $('comparisonPanel').hidden=true
  $('workNew').disabled=$('pGuide').disabled
  const box=$('workContext'),actions=$('workActions'),next=$('workNext')
  box.hidden=['home','explore','research'].includes(current)
  actions.replaceChildren();next.replaceChildren()
  $('workQuestion').textContent=editing?$('pQuestion').value:'No project selected'
  if(current==='home'){
   $('openWork').hidden=!editing
   $('openQuestion').textContent=$('pQuestion').value||'Untitled project'
   $('returnResult').hidden=!last
   $('returnBook').hidden=!saved
   $('openProgress').textContent=saved&&!$('pCycle').hidden?$('cProgress').textContent.split('\n')[0]:''
  }
  const add=(title,fn,target=actions)=>target.append(button(title,fn))
  const jump=(key,text,target)=>add(text||titles[key],()=>go(key),target)
  const save=()=>{if(editing&&!$('pSave').hidden)add($('pSave').textContent,()=>$('pSave').click())}
  const start=()=>{jump('research',editing?'Return to project':'Start a project');jump('explore','Browse studies')}
  let note=''
  if(current==='research'&&editing){
   if(last)jump('analyze','Analyze result →',next)
   if(saved)jump('notebook','Open notebook',next)
  }else if(current==='analyze'){
   if(last){
    note=last.status==='match'?'Replay matched the recorded result.':last.status==='mismatch'?'Replay differs. Inspect the recorded and observed results.':'Calculated locally.'
    save()
    jump('research','Inspect inputs')
    if(saved)jump('notebook','Add observation →')
    jump('reproduce','Check reproducibility',next)
    jump('publish','Prepare exports',next)
   }else{
    note=editing?'Run or replay this project to see results here.':'Choose a study to inspect its inputs before running it.'
    start()
   }
  }else if(current==='notebook'){
   note=saved?'Notes and runs are kept on this coordinator.':'Resume a notebook below or enable recording in Research and run a project.'
   if(!saved)start()
   else{jump('research','Review project');jump('publish','Prepare exports →')}
  }else if(current==='reproduce'){
   const baseline=editing&&window.projectReplayBaseline()
   const ready=!!baseline
   const checked=ready&&['match','mismatch'].includes(last?.status)
   note=!ready?'Open a recorded project or calculate a baseline in Research.':
    checked?(last.status==='match'?'Matched the recorded result.':'Mismatch. Keep the original and investigate the differences.'):'Ready to compare with the recorded result.'
   if(ready){
    add($('pRecord').checked?'Replay and record locally':'Replay without notebook',()=>$('pRun').click())
    actions.lastChild.disabled=$('pRun').disabled
    jump('research','Inspect inputs and recording')
    if(last)jump('analyze','Analyze result')
    if(checked)jump('publish','Prepare exports')
    $('comparisonPanel').hidden=false
    if(checked&&last.status==='mismatch'&&last.receipt?.firstDifferences?.length){
     note+='\nChanged fields · '+last.receipt.firstDifferences.join(', ')
    }
    $('comparisonBase').textContent=baseline
    $('comparisonObserved').textContent=checked?JSON.stringify(last.result,null,2):'Awaiting replay'
   }else start()
   add('Open .qwxrk',()=>$('pOpen').click())
   actions.lastChild.disabled=$('pOpen').disabled
  }else if(current==='publish'){
   note=saved?'Exports use the last recorded run. Check every revision and note for private information.':'Record a run for notebook exports or resume a saved notebook.'
   save()
   if(!saved||!evidence)jump('notebook','Open notebooks')
   if(!saved)jump('research','Review project')
   if(evidence&&!$('pExchange').hidden)add('Exchange peer review',()=>{
    $('pExchange').open=true
    $('pExchange').scrollIntoView({block:'center'})
   })
  }
  $('workState').textContent=note
 }
 function tile(tag,title,description,action){
  const el=button('',action)
  el.className='tile'
  for(const [name,value] of [['span',tag],['strong',title],['small',description]]){
   const child=document.createElement(name)
   child.textContent=value
   if(name==='span')child.className='kicker'
   el.append(child)
  }
  return el
 }
 // The public site and the desktop lab open the same three studies differently.
 function experimentTiles(action){
  return experiments.map(([key,title,description,d])=>{
   const card=tile({rain:'Water',grid:'Geometry',transit:'Astronomy'}[key],title,description+' →',()=>action(key))
   card.id='run-'+key
   card.firstChild.insertAdjacentHTML('afterend','<svg width="100%" height="62" viewBox="0 0 100 40" aria-hidden="true"><path d="'+d+'" stroke="#ff9882" stroke-width="'+(key==='grid'?5:1.7)+'" stroke-linecap="round" fill="none"/></svg>')
   return card
  })
 }
 function recent(list){
  const area=$('recentWork')
  area.replaceChildren()
  if(!list.length)area.append(tile('First run','Create your first notebook','Record a project to save the inputs and results. →',()=>go('research')))
  for(const entry of list.slice(0,3)){
   area.append(tile(entry.created.slice(0,10),entry.title,'Resume notebook →',()=>{
    if($('pResume').disabled)return
    $('pBooks').value=entry.id
    $('pResume').click()
   }))
  }
 }
 function inspect(entry){
  if(window.publicLab)return window.publicLab.open(entry)
  if(!$('pOpen').disabled)window.inspectStudy(entry)
 }
 function source(plugin){
  const method=plugin.split('@')[0]
  if(['forecast','sector','transit','holdout'].includes(method))return 'TESS observations'
  if(['simulation','catchment','rain','ribs'].includes(method))return 'Simulation'
  if(method==='paired')return 'Paired data'
  return method
 }
 function filter(){
  const query=$('searchStudies').value.toLowerCase().trim(),group=$('studyGroup').value
  const found=catalog.filter(e=>(!group||e.group===group)&&e.search.includes(query))
  $('foundStudies').textContent=found.length?found.length+' of '+catalog.length+' experiments':'No results. Try another term or select all disciplines.'
  $('studyTiles').replaceChildren(...found.map(e=>tile(e.group,e.question,(window.publicLab?.evidence(e)||source(e.plugin))+(e.interactive?'  ·  Interactive →':'  ·  Inspect →'),()=>inspect(e))))
 }
 function preview(p,target=$('skyPreview')){
  const peak=Math.max(1,...p.phases.map(v=>Math.abs(v.median)))
  const predicted=p.primary.predicted
  const bars=p.phases.map(({median,step})=>{
   const h=Math.max(1,Math.abs(median)*76/peak)
   return `<rect x="${13+step*22}" y="${median>=0?102-h:102}" width="13" height="${h}" rx="2" fill="${step===0?'#f7f4ec':step===4?'#efbb78':'#f3745f'}"/>`
  }).join('')
  target.innerHTML=`<svg viewBox="0 0 374 216" role="img" aria-label="Sector 8 median dip depth by phase. Predicted phase median ${predicted} parts per million.">
  <path d="M8 36H366 M8 69H366 M8 135H366 M8 168H366" stroke="#ffffff18"/>
  <path d="M8 102H366" stroke="#afb4b2"/>${bars}
  <g font-size="12" fill="#c9c8c1"><text x="12" y="15" fill="#f7f4ec">${predicted} ppm</text><text x="12" y="191">Predicted</text><text x="100" y="191" fill="#efbb78">Control</text><text x="364" y="191" text-anchor="end">16 phase offsets</text></g></svg>`
 }
 $('searchStudies').oninput=$('studyGroup').onchange=filter
 if(!window.publicLab){
  stage.querySelector('.feature').insertAdjacentHTML('afterend','<div class="row"><h2>Try an experiment</h2><button id="allStudies">View all →</button></div><div class="tiles" id="localStudies"></div>')
  $('allStudies').onclick=()=>go('explore')
  const physical=document.createElement('button')
  physical.textContent='Physical experiments ↗'
  physical.onclick=()=>window.open('/physical','_blank','noopener')
  $('workOverview').before(physical)
  const board=document.createElement('a')
  board.href='/community.html'
  board.target='_blank'
  board.rel='noopener'
  board.textContent='Research questions and reproduction challenges ↗'
  $('workExplore').prepend(board)
 }
 $('workOverview').onclick=()=>$('overview').click()
 $('firstLesson').onclick=()=>$('startHere').click()
 $('workNew').onclick=()=>{go('research');$('pGuide').click()}
 stage.querySelectorAll('[data-go]').forEach(el=>el.onclick=()=>go(el.dataset.go))
 const dialog=$('quickFind')
 function search(){
  const q=$('queryWork').value.trim().toLowerCase()
  const results=$('commands')
  results.replaceChildren()
  const item=(title,action)=>results.append(button(title,()=>{dialog.close();action()}))
  for(const key of routes)if((key+' '+titles[key]+' '+hints[key]).toLowerCase().includes(q))item(titles[key],()=>go(key))
  for(const entry of catalog)if(entry.search.includes(q))item(entry.group+' · '+entry.question,()=>{go('explore');inspect(entry)})
  if(!results.childElementCount)results.textContent='No matching destinations or studies.'
 }
 $('commandKey').onclick=()=>{
  $('queryWork').value=''
  search()
  dialog.showModal()
  $('queryWork').focus()
 }
 $('closeFind').onclick=()=>dialog.close()
 $('queryWork').oninput=search
 dialog.onkeydown=e=>{
  const items=[...$('commands').children],i=items.indexOf(document.activeElement)
  if(e.key==='Enter'&&i===-1&&e.target===$('queryWork'))items[0]?.click()
  if(['ArrowDown','ArrowUp'].includes(e.key)&&items.length){
   e.preventDefault()
   items[(i+(e.key==='ArrowDown'?1:i<0?0:-1)+items.length)%items.length].focus()
  }
 }
 document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]')){
   e.preventDefault();$('commandKey').click()
  }
 })
 window.labSpace={label,go,sync,recent,progress(text){
  if(!desktop)return
  $('runProgress').hidden=!text
  $('runProgressText').textContent=text
 },clear(){
  last=null
  lesson=null
  chart.replaceChildren()
  details.hidden=true
  details.lastElementChild.textContent=''
  sync()
 },result(info,project){
  chart.replaceChildren()
  details.open=false
  details.hidden=info.status!=='match'
  details.lastElementChild.textContent=details.hidden?'':$('pOutput').textContent
  if(project.plugin==='forecast@1'&&info.result?.matched){
   const r=info.result,[low,high]=r.matched.percentiles
   preview(r,chart)
   const caption=document.createElement('p')
   caption.textContent='TESS observations from cycles '+r.cycles.join(', ')+'. Predicted phase '+r.primary.predicted+' ppm, control '+r.primary.control+' ppm. The bootstrap range is '+low+' to '+high+' ppm.'+
    (low<=0&&high>=0?' It includes zero, so these observations are consistent with no difference.':'')
   chart.append(caption)
  }
  last=info
  if(lesson)showOutcome(info)
  if(current==='research')go('analyze')
  else sync()
 }}
 const starters={
  'paired-outlier':['Field trials','Can one large gain outweigh three losses?','Four sites start at 10 mL each. They finish at 8, 9, 8 and 18 mL. Predict whether the average rises.','Mean rises','Mean stays flat or falls',r=>[r.mean_change>0,'The mean changed by '+r.mean_change+' mL. Count how many sites moved in each direction.',[['Increases',r.higher],['Declines',r.lower]]]],
  rain:['Water collection','Will a gutter capture at least 70% of the rain?','A simulation routes 130 units of rain across a fixed roof. Some water is lost along the way.','At least 70%','Below 70%',r=>[r.capture_basis_points>=7000,'Capture measures the share of inflow reaching the outlet. This is a model, not a field measurement.',[['Captured %',r.capture_basis_points/100],['Target %',70]]]],
  cubes:['Geometry','Can equal surface areas enclose different volumes?','Compare five cubes in a line with six in a two-by-three layer. Shared faces are hidden.','Yes','No',r=>[r.counterexample,'The shapes expose '+r.A.area+' and '+r.B.area+' faces. Volume counts all the cubes, including hidden ones.',[['Line · cubes',r.A.volume],['Layer · cubes',r.B.volume]]]],
  forecast:['Astronomy','Will the predicted dip be deeper than a shifted control?','Compare a star’s brightness at predicted times and a quarter cycle later. The control helps check whether timing matters.','Deeper','Same or shallower',r=>[r.primary.difference>0,'Depth is measured in parts per million (ppm). Three cycles cannot establish a new planet.',[['Predicted ppm',r.primary.predicted],['Control ppm',r.primary.control]]]],
  ribs:['Thermal engineering','Do ribs help at every tested conductance?','Conductance describes how easily heat flows. Compare the modeled gain over a flat surface at five settings.','Always help','Not always',r=>[Object.values(r).every(x=>x.gain_pct>0),'Positive gain means the ribbed design removes more heat per nominal volume. Negative gain favors the flat design.',Object.entries(r).map(([h,v])=>['h = '+h,v.gain_pct,'%'])]]
 }
 if(desktop){
  const steps=['explore','research','analyze','reproduce','publish']
  const bar=document.createElement('div')
  bar.id='studySteps'
  bar.setAttribute('role','navigation')
  bar.setAttribute('aria-label','Research stages')
  const picker=document.createElement('select')
  picker.id='stagePicker'
  picker.setAttribute('aria-label','Switch workspace')
  for(const key of routes)picker.add(new Option(titles[key],key))
  picker.onchange=()=>go(picker.value)
  steps.forEach((key,i)=>{
   const step=button((i+1)+'  '+titles[key],()=>go(key))
   step.dataset.go=key
   bar.append(step)
  })
  $('workTitle').parentNode.before(bar,picker)
  $('workHint').insertAdjacentHTML('afterend',`
   <style>
   #studySteps{display:flex;gap:6px;margin-bottom:22px;border-bottom:1px solid #384144}
   #studySteps button{background:transparent;color:#c9c8c1;flex:1;padding:10px 4px;border:0;border-bottom:3px solid transparent;border-radius:0}
   #studySteps button:hover,#studySteps button[aria-current]{border-color:#ff9882;color:#ffb29e}
   #stagePicker{display:none;width:100%;margin-bottom:16px;background:#192023;color:white;font:inherit;border:1px solid #626969;border-radius:8px;padding:10px}
   @media(max-width:1100px){#studySteps{display:none}#stagePicker{display:block}}
   #workStage[data-view=home] :is(#studySteps,#stagePicker){display:none}
   #workStage h1:focus-visible{outline:0}
   #firstStudy{margin:22px 0 28px;border:1px solid #535b58;background:#192023;border-radius:16px;padding:clamp(16px,3vw,30px)}
   #firstStudy h2{margin:12px 0 6px;font-size:clamp(23px,2.6vw,32px);line-height:1.22}
   #firstStudy p{margin:8px 0;max-width:68ch}
   #firstStudy .tools{margin:12px 0 0}
   #firstStudy button,#comparisonPanel button{white-space:normal;min-height:44px}
   #firstStudy select{min-width:0;width:min(100%,250px)}
   #firstStudy label{color:#e5e2da}
   #firstStudy .measure{display:grid;grid-template-columns:minmax(6em,1fr) 2fr auto;gap:10px;align-items:center;margin:8px 0;font-size:14px;font-variant-numeric:tabular-nums}
   #firstStudy .track{background:#344144;height:10px;border-radius:3px;position:relative}
   #firstStudy .track span{position:absolute;top:0;bottom:0;background:#85d5be;border-radius:3px}
   #firstStudy .track.signed{background:linear-gradient(to right,#344144 49.6%,#eee 49.6% 50.4%,#344144 50.4%)}
   #comparisonPanel pre{max-height:340px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
   #workStage #comparisonPanel>div{min-width:0}
   #workStage :focus-visible{outline:2px solid #ffb29e;outline-offset:3px}
   #workState{white-space:pre-line}
   </style>
   <div id="runProgress" class="context" hidden><progress aria-label="Calculation in progress"></progress> <span role="status" id="runProgressText"></span></div>
   <section id="firstStudy" aria-labelledby="lessonTitle" hidden>
    <div class="kicker" id="lessonStep"></div>
    <div class="tools" id="lessonChoice"><label for="discipline">Your field</label><select id="discipline"></select></div>
    <h2 id="lessonTitle"></h2><p id="lessonText"></p>
    <div id="lessonChart"></div><p id="lessonProgress" role="status"></p>
    <div id="lessonButtons" class="tools"></div>
   </section>`)
  $('workContext').insertAdjacentHTML('afterend','<section id="comparisonPanel" class="tiles" hidden><div class="context"><strong>Recorded result</strong><pre id="comparisonBase"></pre></div><div class="context"><strong>This replay</strong><pre id="comparisonObserved"></pre></div></section>')
  for(const [key,[name]] of Object.entries(starters))$('discipline').add(new Option(name,key))
  try{
   const pref=localStorage.getItem('qwxrk.discipline')
   if(Object.hasOwn(starters,pref))$('discipline').value=pref
  }catch{}
  $('discipline').onchange=()=>{
   try{localStorage.setItem('qwxrk.discipline',$('discipline').value)}catch{}
   selectLesson()
  }
  $('pRecord').addEventListener('change',sync)
  $('workState').setAttribute('role','status')
  $('studyGroup').addEventListener('change',()=>{
   try{localStorage.setItem('qwxrk.studyGroup',$('studyGroup').value)}catch{}
  })
 }
 function selectLesson(){
  if(current==='home')updateLesson()
 }
 function showOutcome(info){
  const [correct,explanation,rows]=starters[lesson.key][5](info.result)
  lesson.result={right:correct===lesson.answer,explanation,rows,matched:info.status==='match'}
 }
 function drawRows(rows){
  const signed=rows.some(([,v])=>v<0),max=Math.max(...rows.map(([,v])=>Math.abs(v)),1)
  for(const [name,v,unit=''] of rows){
   const row=document.createElement('div'),track=document.createElement('div'),bar=document.createElement('span')
   row.className='measure'
   track.className='track'+(signed?' signed':'')
   track.setAttribute('aria-hidden','true')
   const width=Math.abs(v)/max*(signed?50:100)
   bar.style.width=width+'%'
   bar.style.left=(signed?50-(v<0?width:0):0)+'%'
   if(v<0)bar.style.background='#ff9882'
   track.append(bar)
   row.append(name,track,String(v)+unit)
   $('lessonChart').append(row)
  }
 }
 function updateLesson(){
  const home=current==='home'&&$('pForm').hidden
  const review=current==='research'&&lesson
  const outcome=current==='analyze'&&lesson?.result
  if(home)$('localStudies').after($('firstStudy'))
  else $('workHint').after($('firstStudy'))
  $('firstStudy').hidden=!(home||review||outcome)
  if($('firstStudy').hidden)return
  const key=home?$('discipline').value:lesson.key
  const [field,title,context,yes,no]=starters[key]
  const actions=$('lessonButtons'),status=$('lessonProgress')
  actions.replaceChildren()
  $('lessonChart').replaceChildren()
  $('lessonChoice').hidden=!home
  $('lessonTitle').textContent=title
  $('lessonText').textContent=context
  const add=(name,fn,disabled=false)=>{
   const b=button(name,fn)
   b.disabled=disabled||$('pOpen').disabled
   actions.append(b)
  }
  if(home){
   $('lessonStep').textContent='First experiment · 1 / 3 · Predict'
   const entry=catalog.find(e=>e.path==='examples/'+key+'.qwxrk')
   status.textContent=entry?'Choose a prediction to inspect the study. Nothing runs yet.':catalog.length?'This study is unavailable. Select a different field.':'Loading studies…'
   for(const answer of [true,false])add(answer?yes:no,()=>window.inspectStudy(entry,()=>{
    lesson={key,answer}
   }),!entry)
  }else if(review){
   $('lessonStep').textContent=field+' · 2 / 3 · Research'
   status.textContent='Your prediction · '+(lesson.answer?yes:no)+'. '+($('pRecord').checked?'The run and full inputs will be saved to a local notebook.':'Notebook recording is off. Download your project after replay.')
   add('Replay locally',()=>$('pRun').click(),$('pRun').disabled)
   add('Inspect inputs',()=>$('pInputs').focus())
   add('Recording settings',()=>$('pRecord').focus())
   add('Change study',()=>{if(!$('pClose').disabled){$('pClose').click();if($('pForm').hidden)go('home')}})
  }else{
   $('lessonStep').textContent=field+' · 3 / 3 · Analyze'
   $('lessonTitle').textContent=!outcome.matched?'The replay differs from the record':outcome.right?'Your prediction matched':'The result differed from your prediction'
   $('lessonText').textContent='You chose “'+(lesson.answer?yes:no)+'”. '+outcome.explanation
   drawRows(outcome.rows)
   status.textContent=(last?.book?'Saved in your local notebook. ':'No notebook entry saved. ')+(outcome.matched?'The project file includes the recorded result.':'Inspect the difference before sharing.')
   if(outcome.matched)add('Download .qwxrk',()=>$('pSave').click())
   add('Compare results',()=>go('reproduce'))
   if(last?.book)add('Add a note',()=>go('notebook'))
  }
  actions.firstChild.className='forward'
 }
 route()
 fetch(window.publicLab?'/studies.json':'/project-library').then(r=>r.json()).then(entries=>{
  catalog=entries.map(e=>{
   const p=window.publicLab?e:JSON.parse(e.file)
   return {...e,search:[e.question,e.group,e.plugin,source(e.plugin),p.method,p.sources,e.key,e.interactive?'interactive':'',window.publicLab?.evidence(e)].join(' ').toLowerCase()}
  })
  for(const group of new Set(catalog.map(e=>e.group)))$('studyGroup').add(new Option(group,group))
  if(desktop)try{
   const group=localStorage.getItem('qwxrk.studyGroup')
   if(catalog.some(entry=>entry.group===group))$('studyGroup').value=group
  }catch{}
  const forecast=catalog.find(e=>e.plugin==='forecast@1')
  if(forecast){
   preview(window.publicLab?forecast.expected:JSON.parse(forecast.file).expected)
   $('tryForecast').disabled=false
   $('tryForecast').onclick=()=>inspect(forecast)
  }
  if(desktop)$('localStudies').replaceChildren(...experimentTiles(key=>inspect(catalog.find(e=>e.path==='examples/'+key+'.qwxrk'))))
  filter()
  if(desktop)selectLesson()
  if(window.publicLab)sync()
 }).catch(()=>{
  $('foundStudies').textContent='Library unavailable. Reload to retry.'
  if(desktop)$('lessonProgress').textContent=$('foundStudies').textContent
 })
})()
