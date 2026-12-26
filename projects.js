// The coordinator validates the original bytes before the UI displays a file.
;(()=>{
 const root=$('portableLab')
 root.innerHTML=`<style>
 #portableLab{padding:20px;margin:16px 0;border:1px solid #48405e;background:linear-gradient(115deg,#201e30,#18191f 60%);border-radius:14px}
 #portableLab p{color:#b9bbcb}
 #portableLab .p-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
 #portableLab .p-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:18px;margin:15px 0}
 #portableLab label{display:block;margin:10px 0;color:#c7cada;font-size:13px}
 #portableLab :is(input,textarea,select){background:#111218;border:1px solid #393948;color:var(--type);padding:10px;border-radius:8px;max-width:100%;font-size:14px}
 #portableLab :is(input,textarea){display:block;box-sizing:border-box;width:100%;margin:5px 0;font-family:inherit;resize:vertical}
 #portableLab :is(pre,#pInputs){font:13px/1.5 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
 #portableLab pre{max-height:260px;overflow:auto;padding:12px;background:#101118;border-radius:8px}
 #portableLab summary{cursor:pointer;color:var(--brand)}
 #portableLab #pStatus{color:#92e5cb;margin-bottom:0}
 #portableLab #pStatus.warn{color:#ffc891}
 #portableLab #pForm{border-top:1px solid #393748;margin-top:16px}
 #pEvidence{border-top:1px solid #423c56;margin-top:18px;padding-top:14px}
 #pEvidence .p-stats{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
 #pEvidence .p-stats span{border-radius:8px;background:#2c293d;padding:7px 12px;font-size:13px}
 #pEvidence .p-stats .warn,#portableLab #pCaution{color:#ffc891}
 #pTimeline details{padding:10px 0;border-bottom:1px solid #373545}
 #pTimeline summary{overflow-wrap:anywhere}
 #pEvidence #pReview{margin-top:15px}
 #pEvidence #pReview .p-grid{margin:0}
 #portableLab input[type=checkbox]{display:inline;width:auto;accent-color:#bba9ff}
 #pBook{border-top:1px solid #494359;margin:18px 0;padding-top:16px}
 #pBook iframe{border:none;border-radius:10px;background:white;width:100%;height:min(58vh,580px);margin-top:14px}
 #pBooks{max-width:min(100%,420px)}
 #pCycle{padding:16px;margin:14px 0;background:#212332;border:1px solid #484a66;border-radius:12px}
 #pCycle h4{font-size:17px;margin:0}
 #pCycle label{flex:1;min-width:130px}
 #pCycle #cProgress{white-space:pre-line;overflow-wrap:anywhere;color:#a4ead9;line-height:1.55}
 </style>
 <div id="pSetup"><div class="row"><h2 id="portableTitle">Portable projects</h2><small>.qwxrk · Version 1</small></div>
 <p>Choose a guided experiment, compare your own CSV or JSON measurements, or replay a shared study.</p>
 <div class="p-actions"><button id="pGuide" class="primary" disabled>New research project</button><button id="pAssistant" disabled>Plan with assistant</button><button id="pImport" disabled>Import measurements</button><button id="pOpen">Open .qwxrk</button>
 <input hidden type="file" id="pFile" accept=".qwxrk,application/json"></div>
 <label><input id="pRecord" type="checkbox" checked> Keep a local research notebook with full inputs, results and failed runs</label>
 </div><div class="p-actions" id="pShelf"><select id="pBooks" aria-label="Saved notebooks"></select><button id="pResume">Resume notebook</button></div>
 <dialog id="guide" aria-labelledby="gTitle"></dialog>
 <details id="pCollection"><summary>Experiment library</summary>
 <p>Inspect a recorded example, replay it locally or create a revision to test your own prediction.</p>
 <div class="p-actions"><select id="pExample" aria-label="Library experiment"></select>
 <button id="pInspectExample" disabled>Inspect example</button></div></details>
 <details id="pAdvanced"><summary>Advanced templates</summary><select id="pPlugin" aria-label="Project template"></select>
 <button id="pNew" disabled>New project</button></details>
 <div id="pForm" hidden>
 <div class="p-grid"><div><h3 id="pName"></h3><p id="pMethod"></p><p id="pRequirements"></p>
 <label>Research question<textarea id="pQuestion" rows="2" maxlength="4000"></textarea></label>
 <label>Hypothesis<textarea id="pHypothesis" rows="2" maxlength="4000"></textarea></label>
 <label>Contributor credit<input id="pCredit" maxlength="4000"></label></div>
 <div><label>Inputs · JSON object<textarea id="pInputs" rows="9" spellcheck="false"></textarea></label>
 <label>Sources and reuse terms<textarea id="pSources" rows="2" maxlength="4000"></textarea></label>
 <label>Notes, limitations and failed attempts<textarea id="pNotes" rows="2" maxlength="4000"></textarea></label></div></div>
 <p id="pBaseline"></p><details id="pRecorded"><summary>Recorded result · JSON</summary><pre id="pExpected"></pre></details>
 <div class="p-actions"><button id="pRun" class="primary">Run locally</button><button id="pSave">Save draft</button>
 <button id="pFork">Create revision</button><button id="pClose">Close</button></div>
 </div><p id="pStatus" role="status"></p><p hidden id="pFinding"></p><p hidden id="pAdvice"></p><div id="pPaired" hidden></div><pre hidden id="pOutput"></pre>
 <section id="pDecision" hidden><h3>Review the prediction</h3>
 <label>Draft conclusion<textarea rows="5" id="pConclusion" maxlength="3000"></textarea></label>
 <button id="pToNote">Edit in notebook</button>
 <button id="pFollow" hidden>Review follow-up budget</button></section>
 <section id="pBook" hidden>
 <div id="pJournal"><div class="row"><h3>Research notebook</h3><small>Stored on this coordinator</small></div>
 <div id="pCycle" hidden>
 <h4>Research cycle</h4>
 <p id="cGoal"></p>
 <div id="cSettings" class="p-actions">
 <label>Total runs including baseline<input id="cBudget" type="number" min="2" max="12" value="8"></label>
 <label id="cRain">Target capture (%)<input id="cTarget" type="number" min="0.01" max="100" step="0.01" value="60"></label>
 </div>
 <p id="cProgress" role="status"></p>
 <details id="cReasoning" hidden><summary>Evidence and decision</summary><dl id="cReasons"></dl></details>
 <p id="cWarning" role="status" hidden></p>
 <label id="cNote">Decision rationale<input id="cRationale" maxlength="600" placeholder="Optional · saved with this decision"></label>
 <div class="p-actions"><button id="cStep" class="primary">Check baseline</button>
 <button id="cAuto">Approve remaining runs</button><button id="cStop">Stop cycle</button></div>
 </div>
 <label>Entry type <select id="pEntryKind"><option>Observation</option><option>Assumption</option><option>Conclusion</option><option>Open question</option><option>Failed attempt</option></select></label>
 <label>Researcher's note<textarea id="pEntry" rows="2" maxlength="4000" placeholder="What changed, and what remains uncertain?"></textarea></label>
 <button id="pAppend">Append entry</button>
 <iframe id="pPages" title="Notebook entries" sandbox="allow-same-origin allow-modals"></iframe>
 </div><div id="pExports"><details id="pPaper" hidden>
 <summary>Prepare a paired-trial manuscript</summary>
 <p id="pPaperScope"></p>
 <label>Manuscript title<input id="pPaperTitle" maxlength="180" placeholder="Paired measurement comparison"></label>
 <label>Byline (optional)<input id="pAuthor" maxlength="200"></label>
 <label>Data citation, credit and reuse terms<textarea id="pSourceCitation" rows="3" maxlength="2000"></textarea></label>
 <label>Figure color <select id="pPalette"><option value="teal">Teal</option><option value="blue">Blue</option><option value="mono">Monochrome</option></select></label>
 <label><input id="pOffice" type="checkbox"> Add Word, PDF and 400 dpi PNG (requires manuscript dependencies)</label>
 <p>Includes the recorded question, prediction, units, aggregate results and text entered above. Review for sensitive information. Raw data, site IDs and notebook notes are omitted.</p>
 <button id="pDraft">Download draft ZIP</button>
 <p id="pPaperStatus" role="status"></p>
 </details>
 <p>Exports include every recorded revision, dataset and note in this notebook. Check for private information before sharing. The ZIP includes replay instructions, file checksums and reusable data for completed paired trials.</p>
 <div class="p-actions"><button id="pMarkdown">Markdown</button><button id="pHtml">HTML</button><button id="pPrint">Print / Save PDF</button><button id="pPackage" class="primary">Research ZIP ↓</button></div></div>
 </section>
 <div id="pEvidence" hidden>
 <div class="row"><h3>Evidence history</h3><button id="pExportHistory">Download history</button></div>
 <div id="pStats" class="p-stats"></div><p id="pCaution"></p><p id="pLineage"></p>
 <details id="pExchange" hidden>
 <summary>Exchange peer review</summary>
 <p>Files stay local. The review ZIP contains this project’s full inputs, notes and credit. Check permissions and remove sensitive information before sharing.</p>
 <button id="peerKit">Download review ZIP</button>
 <details><summary>Write a review</summary>
 <p>Replay the project first. The return includes your latest local replay outcome and result hashes. Your text will appear in the recipient’s history downloads.</p>
 <div class="p-grid"><label>Reviewer or team<input id="peerReviewer" maxlength="120"></label>
 <label>Recommendation<select id="peerDecision"><option value="">Choose a recommendation</option><option>No change requested</option><option>Request revision</option><option>Unable to assess</option></select></label></div>
 <label>Relationship to the work and conflicts<input id="peerDisclosure" maxlength="500"></label>
 <label>Evidence reference or method checked<input id="peerReference" maxlength="500"></label>
 <label>Findings, objections and limitations<textarea id="peerAssessment" maxlength="2000" rows="3"></textarea></label>
 <label>Proposed revision or reason to retain the current approach<textarea id="peerProposal" maxlength="1500" rows="2"></textarea></label>
 <button id="peerWrite">Download review JSON</button></details>
 <details><summary>Import a returned review</summary>
 <label>Choose review JSON to preview<input type="file" id="peerFile" accept=".json"></label>
 <pre id="peerPreview" hidden></pre>
 <button id="peerImport" hidden>Append to local history</button></details>
 <p id="peerStatus" role="status"></p>
 </details>
 <details id="pReview" hidden><summary>Add a cited review</summary>
 <p>Reviews are attributed reports. The lab cannot verify a reviewer’s identity or the independence of a study. Review text is included in history downloads.</p>
 <div class="p-grid"><label>Evidence type<select id="pKind"><option value="">Choose a type</option><option>independent replication</option><option>physical test</option><option>dispute</option><option>refutation</option><option>correction</option></select></label>
 <label>Reviewer or team<input id="pReviewer" maxlength="120"></label></div>
 <label>Evidence reference · DOI, record ID or dataset<input id="pCitation" maxlength="500"></label>
 <label>What changed? Include protocol differences and limitations.<textarea id="pNote" maxlength="2000" rows="3"></textarea></label>
 <button id="pSubmitReview">Append review</button></details>
 <p id="pEventCount"></p><button id="pAllEvents" hidden>Show older events</button><div id="pTimeline"></div>
 </div>`
 const fields=['question','hypothesis','credit','sources','notes']
 const field=k=>$('p'+k[0].toUpperCase()+k.slice(1))
 let templates=[],project,original,recorded,dirty=false,busy=false,available=false
 let fingerprint
 let book,report
 let collection=[]
 $('pCollection').ontoggle=async()=>{
  if(!$('pCollection').open||collection.length)return
  try{
   const response=await fetch('/project-library')
   if(!response.ok)throw Error('Library unavailable. Restart the updated coordinator.')
   collection=await response.json()
   const groups=new Map()
   for(const [index,item] of collection.entries()){
    if(!groups.has(item.group)){
     const group=document.createElement('optgroup')
     group.label=item.group
     groups.set(item.group,group)
     $('pExample').append(group)
    }
    groups.get(item.group).append(new Option(item.question,index))
   }
   $('pInspectExample').disabled=false
  }catch(e){message(e.message,true)}
 }
 $('pInspectExample').onclick=()=>task(async()=>{
  if(!discard())return
  const info=await request(collection[$('pExample').value].file,'inspect')
  display(JSON.parse(info.file),info)
  $('pForm').scrollIntoView({block:'start'})
 })
 try{$('pRecord').checked=localStorage.getItem('qwxrk.record')!=='off'}catch{}
 $('pRecord').onchange=()=>{
  try{localStorage.setItem('qwxrk.record',$('pRecord').checked?'on':'off')}catch{}
 }
 function clearBook(){
  book=report=null
  $('cRationale').value=''
  $('pBook').hidden=true
  $('pPages').srcdoc=''
  $('pEntry').value=''
 }
 async function library(){
  const list=await request('{}','books')
  $('pBooks').replaceChildren(...list.map(b=>new Option(b.created.slice(0,16).replace('T',' ')+' · '+b.title+' · '+b.id.slice(0,6),b.id)))
  $('pBooks').parentElement.hidden=!list.length
  if(book)$('pBooks').value=book
  window.labSpace?.recent(list)
 }
 function pages(data){
  const refresh=!report||report.file!==data.file
  report=data
  $('pPaper').hidden=!data.manuscript
  if(refresh){
   const snapshot=JSON.parse(data.file)
   $('pPaper').open=false
   $('pPaperTitle').value=$('pAuthor').value=''
   $('pSourceCitation').value=data.manuscript?snapshot.sources:''
   $('pPaperScope').textContent='Latest recorded trial · revision '+snapshot.revision+' · '+snapshot.question
   $('pPaperStatus').textContent=''
  }
  cycleView(data)
  $('pBook').hidden=false
  window.labSpace?.sync()
  $('pPages').onload=()=>{
   const doc=$('pPages').contentDocument
   if(doc)frameScroll(doc)
  }
  $('pPages').srcdoc=data.page
 }
 function frameScroll(doc){
  doc.defaultView.scrollTo(0,doc.querySelector('h2:last-of-type')?.offsetTop||0)
 }
 async function resumeBook(key){
  const data=await request(JSON.stringify({book:key}),'book')
  const info=await request(data.file,'inspect')
  display(JSON.parse(info.file),info)
  if(book!==key)$('cRationale').value=''
  book=key
  pages(data)
 }
 $('pResume').onclick=()=>task(async()=>{
  if(!discard())return
  await resumeBook($('pBooks').value)
  if(window.labSpace?.label())window.labSpace.go('notebook')
  else $('pBook').scrollIntoView({block:'start'})
 })
 let stopping=false,runningCycle=false
 function cycleView(data){
  const base=JSON.parse(data.file),state=data.cycle
  const rain=base.plugin==='rain@1'
  $('pCycle').hidden=!state&&(!['computed','match'].includes(data.status)||
    !(rain||base.plugin==='paired@1'&&new Set(base.inputs.pairs.map(r=>r[0])).size>1))
  $('cSettings').hidden=!!state
  $('cRain').hidden=!rain
  $('cGoal').textContent=state?.goal||((rain?
   'Find the lowest capacity from 5 to 50 that meets a capture target on the same layout.':
   'Check whether removing one site changes the direction of mean B minus A.')+
   ' Start a separate local notebook by replaying the last recorded run. Review each proposal or approve the entire budget.')
  $('cProgress').textContent=state?[
   state.used+' / '+state.budget+' runs · '+(state.done?'Finished':runningCycle?'Running':'Awaiting approval'),
   ...state.trials.map(([x,y])=>rain?'Capacity '+x+' → '+(y/100).toFixed(2)+'%':
    (x===null?'All sites':'Without '+x)+' → '+Number(y.toPrecision(6))+' '+base.inputs.unit),
   state.message].join('\n'):''
  const decision=state?.decision
  $('cReasoning').hidden=!decision
  $('cReasons').replaceChildren()
  for(const [label,value] of decision?.explanation||[]){
   const term=document.createElement('dt'),detail=document.createElement('dd')
   term.textContent=label
   detail.textContent=value
   detail.style.overflowWrap='anywhere'
   $('cReasons').append(term,detail)
  }
  $('cWarning').hidden=!decision?.review
  $('cWarning').textContent=decision?.review?decision.prior.warning+' Explain why to retry or stop the cycle.':''
  $('cNote').hidden=!!state?.done
  $('cStep').textContent=decision?.review?'Approve reviewed run':state?'Approve next run':'Check baseline'
  $('cAuto').textContent=state?'Approve remaining runs':'Approve full cycle'
  $('cStep').hidden=!!state?.done
  $('cAuto').hidden=!!state?.done||!!decision?.review
  $('cStop').hidden=!state||state.done
  window.labSpace?.sync()
 }
 async function cycle(action,automatic){
  if(action!=='stop'&&!$('pRecord').checked)throw Error('Enable local notebook recording to run a research cycle.')
  if($('pEntry').value.trim()||dirty&&!recorded)throw Error('Save pending changes before switching to the cycle notebook.')
  if(!report.cycle&&(!$('cBudget').value||!$('cBudget').validity.valid||
    !$('cRain').hidden&&(!$('cTarget').value||!$('cTarget').validity.valid)))
   throw Error('Choose 2–12 runs and a capture target between 0.01% and 100%.')
  let key=book,version=report.version
  stopping=false
  runningCycle=true
  $('cStop').hidden=false
  $('cStop').disabled=false
  try{
   while(true){
    const result=await request(JSON.stringify({book:key,version,action,automatic,rationale:$('cRationale').value,
     budget:Number($('cBudget').value),target:Math.round(Number($('cTarget').value)*100)}),'cycle')
    $('cRationale').value=''
    key=result.book
    version=result.version
    cycleView({...report,cycle:result.cycle})
    window.labSpace?.progress('Research cycle · '+result.cycle.used+' of '+result.cycle.budget+' runs. Open Notebook for details.')
    if(result.cycle.done||result.cycle.decision?.review&&!stopping)break
    if(automatic)await new Promise(resolve=>setTimeout(resolve,350))
    if(!automatic&&!stopping)break
    action=stopping?'stop':'next'
   }
   await resumeBook(key)
   await library()
   message('Cycle saved. Review the notebook before interpreting the result.')
  }finally{runningCycle=false;cycleView(report);window.labSpace?.progress('')}
 }
 $('cStep').onclick=()=>task(()=>cycle(report.cycle?'next':'start',false))
 $('cAuto').onclick=()=>task(()=>cycle(report.cycle?'next':'start',true))
 $('cStop').onclick=()=>{
  if(runningCycle){stopping=true;$('cStop').disabled=true}
  else task(()=>cycle('stop',false))
 }
 $('pAppend').onclick=()=>task(async()=>{
  pages(await request(JSON.stringify({book,kind:$('pEntryKind').value,text:$('pEntry').value}),'note'))
  $('pEntry').value=''
  await library()
 })
 function downloadBook(data,ext){
  const link=document.createElement('a')
  link.download='notebook-'+book.slice(0,8)+'.'+ext
  link.href=URL.createObjectURL(new Blob([data]))
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 $('pHtml').onclick=()=>downloadBook(report.page,'html')
 $('pMarkdown').onclick=()=>downloadBook(report.markdown,'md')
 $('pPrint').onclick=()=>{
  const frame=$('pPages')
  frame.contentDocument.querySelectorAll('details').forEach(d=>d.open=true)
  frame.contentWindow.print()
 }
 $('pDraft').onclick=()=>task(async()=>{
  const status=$('pPaperStatus')
  status.textContent='Preparing local draft…'
  try{
   const payload={book,version:report.version,title:$('pPaperTitle').value,author:$('pAuthor').value,
    source:$('pSourceCitation').value,palette:$('pPalette').value,office:$('pOffice').checked}
   const response=await fetch('/project-manuscript',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
   if(!response.ok)throw Error('Manuscript request failed.')
   if(response.headers.get('Content-Type')!=='application/zip')throw Error((await response.json()).error||'Cannot prepare draft.')
   downloadBook(await response.blob(),'manuscript.zip')
   status.textContent='Draft prepared. Check the methods and citations before sharing.'
  }catch(e){status.textContent=e.message}
 })
 $('pPackage').onclick=()=>task(async()=>{
  const response=await fetch('/project-package',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({book})})
  if(response.headers.get('Content-Type')!=='application/zip')throw Error('Could not export notebook. Try again.')
  downloadBook(await response.blob(),'zip')
 })
 const kinds={computed:'Calculation',match:'Replay matched',mismatch:'Replay differed'}
 function evidence(log){
  fingerprint=log.project
  $('pEvidence').hidden=false
  $('pStats').replaceChildren()
  const add=(label,warn=false)=>{
   const badge=document.createElement('span')
   badge.textContent=label
   badge.classList.toggle('warn',warn)
   $('pStats').append(badge)
  }
  const counts=log.counts
  const runs=(counts.computed||0)+(counts.match||0)+(counts.mismatch||0)
  add(!runs?(project.expected?'Imported result · unchecked':'Hypothesis'):
   ['simulation@1','rain@1'].includes(project.plugin)?'Simulation':'Calculation')
  add((counts.match||0)+(counts.match===1?' matching replay':' matching replays'))
  if(counts.mismatch)add(counts.mismatch+(counts.mismatch===1?' mismatch':' mismatches'),true)
  const peers=(counts['peer concern']||0)+(counts['peer review']||0)
  const replies=counts['author response']||0
  const cited=log.total-runs-peers-replies
  add(cited+(cited===1?' cited review':' cited reviews'))
  if(peers)add(peers+(peers===1?' peer review':' peer reviews'))
  if(replies)add(replies+(replies===1?' response':' responses'))
  $('pExchange').hidden=!runs
  $('pCaution').textContent=log.needsReview?
   'Review needed. This history includes a mismatch, peer concern, dispute or reported refutation. Later matches do not erase it.':
   'Replay checks the same inputs. Reviewers must document independent observations separately.'
  $('pLineage').textContent='Project SHA-256 '+fingerprint+(project.parent?' · Parent '+project.parent:'')
  $('pReview').hidden=!runs
  $('pExportHistory').disabled=!log.total
  $('pEventCount').textContent=log.total?'Latest '+log.events.length+' of '+log.total+' local events':'No local events for this revision.'
  $('pAllEvents').hidden=log.events.length>=log.total
  $('pTimeline').replaceChildren()
  for(const e of log.events){
   const entry=document.createElement('details'),summary=document.createElement('summary')
   if(e.format==='qwxrk-peer/1'||e.format==='qwxrk-response/1'){
    const r=e.report
    summary.textContent='#'+e.id+' · '+(r?r.decision+' · '+r.reviewer:'Response · '+e.author)+' · '+e.review.slice(0,12)
    const detail=document.createElement('pre')
    detail.textContent=r?peerText(r):e.response
    entry.append(summary,detail)
    entry.open=true
    if(r)replyForm(entry,e.review)
    $('pTimeline').append(entry)
    continue
   }
   const review=e.format==='qwxrk-review/1'
   summary.textContent='#'+e.id+' · '+(review?'Reported '+e.kind+' · '+e.reviewer:kinds[e.kind])+' · '+new Date(e.created).toLocaleString()
   entry.append(summary)
   if(review||e.differenceCount){
    const text=document.createElement('p')
    text.textContent=review?e.note+' · Reference: '+e.citation:
     e.differenceCount+(e.differenceCount===1?' differing field · ':' differing fields · ')+e.firstDifferences.join(', ')
    entry.append(text)
    entry.open=true
   }
   if(!review){
    const details=document.createElement('pre')
    details.textContent=pretty(e)
    entry.append(details)
   }
   $('pTimeline').append(entry)
  }
 }
 const pretty=x=>JSON.stringify(x,null,2)
 function finding(result){
  if(project.plugin==='holdout@1'&&Number.isInteger(result.eligible))
   return 'Sector 11 · '+result.decision+'. Eligible cycles: '+result.eligible+' (minimum 3). A matched replay verifies the calculation only.'
  if(project.plugin==='forecast@1'&&Number.isFinite(result.primary?.difference))
   return 'Sector 8 median difference '+result.primary.difference+' parts per million (ppm).'
  if(project.plugin==='sector@1'&&result['4']?.predicted&&result['4']?.control)
   return 'Sector 4 median dip '+result['4'].predicted.median_ppm+' ppm · Shifted control '+result['4'].control.median_ppm+' ppm. Timing recovery alone cannot establish the cause.'
  if(project.plugin==='catchment@1'&&Array.isArray(result.inward_rows_from_top))
   return 'Selected inward rows '+result.inward_rows_from_top.join(', ')+' of ten. This model does not measure material cost.'
  if(project.plugin==='ribs@1'&&result['0.08']&&result['0.24'])
   return 'Modeled gain per volume at nominal conductance '+result['0.08'].gain_pct+'%. At 0.24 the change is '+result['0.24'].gain_pct+'%. Physical measurements are pending.'
  if(project.plugin==='rain@1'&&Number.isFinite(result.capture_basis_points))return 'Modeled capture '+(result.capture_basis_points/100).toFixed(2)+'%.'
  if(project.plugin==='transit@1'&&Number.isFinite(result.depth_hundredths_ppm))return 'Folded brightness dip '+(result.depth_hundredths_ppm/100).toFixed(2)+' ppm.'
  if(project.plugin==='grid@1'&&Number.isInteger(result.triples)&&Number.isInteger(result.points))return result.points+' points with '+result.triples+' collinear triples.'

  if(project.plugin==='simulation@1'&&[result.hits,result.count,result.best,result.seed].every(Number.isFinite)){
   return result.hits+' of '+result.count+' sampled candidates met the target. Best value '+result.best+' · Seed '+result.seed+'. Simulation only.'
  }
  if(project.plugin==='cubes@1'&&[result.A?.area,result.B?.area,result.A?.volume,result.B?.volume].every(Number.isFinite)){
   return 'A · '+result.A.area+' exposed faces, '+result.A.volume+' cubes. B · '+result.B.area+' exposed faces, '+result.B.volume+' cubes.'
  }
  if(project.plugin==='paired@1'&&Number.isFinite(result.mean_change)&&typeof result.unit==='string'){
   return 'Mean change (B − A) across '+JSON.stringify(result.pairs)+' pairs is '+result.mean_change+' '+result.unit+'.'
  }
  return ''
 }
 function message(text,warn=false){
  $('pStatus').textContent=text
  $('pStatus').classList.toggle('warn',warn)
 }
 function controls(){
  for(const id of ['cStep','cAuto','cStop','cBudget','cTarget','cRationale'])$(id).disabled=busy
  $('pNew').disabled=$('pGuide').disabled=busy||!templates.length
  $('pImport').disabled=busy||!$('gPaired')
  $('pAssistant').disabled=$('pGuide').disabled
  $('pOpen').disabled=busy
  for(const id of ['pResume','pRecord','pAppend','pDraft','pPackage','pMarkdown','pHtml','pPrint','pEntry'])$(id).disabled=busy
  const pending=report?.cycle&&!report.cycle.done
  $('pRun').disabled=busy||!available||!!pending
  window.labSpace?.sync()
  $('pSubmitReview').disabled=busy
  for(const el of $('pExchange').querySelectorAll('input,textarea,button,select'))el.disabled=busy
  $('pSave').disabled=$('pClose').disabled=busy
  $('pFork').disabled=busy||!!pending
  for(const k of [...fields,'inputs'])field(k).readOnly=busy||!!original
 }
 async function task(action){
  if(busy)return
  busy=true
  controls()
  try{await action()}catch(e){message(e.message,true)}
  finally{busy=false;controls();window.labSpace?.progress('')}
 }
 async function request(raw,op){
  const response=await fetch('/project-'+op,{method:'POST',headers:{'Content-Type':'application/json'},body:raw})
  if(!response.ok)throw Error('Coordinator rejected the request.')
  const data=await response.json()
  if(data.error&&!data.book)throw Error(data.error)
  return data
 }
 let approvedRule=null
 $('pFollow').onclick=()=>{
  if(window.labSpace?.label())window.labSpace.go('notebook')
  $('cBudget').focus()
  $('pCycle').scrollIntoView({block:'center'})
 }
 $('pToNote').onclick=()=>{
  if($('pEntry').value.trim()&&!confirm('Replace your unsubmitted notebook text with this draft?'))return
  $('pEntryKind').value='Conclusion'
  $('pEntry').value=$('pConclusion').value
  if(window.labSpace?.label())window.labSpace.go('notebook')
  $('pEntry').focus()
 }
 function reset(){
  approvedRule=null
  $('pDecision').hidden=true
  $('pConclusion').value=''
  recorded=null
  fingerprint=null
  $('pEvidence').hidden=true
  $('pReview').open=false
  $('pExchange').open=false
  $('peerStatus').textContent=''
  clearPreview()
  for(const id of ['peerFile','peerReviewer','peerDisclosure','peerReference','peerDecision','peerAssessment','peerProposal'])$(id).value=''
  $('pKind').value=''
  for(const id of ['pReviewer','pCitation','pNote'])$(id).value=''
  $('pSave').textContent='Save draft'
  $('pOutput').hidden=true
  $('pFinding').hidden=true
  $('pAdvice').hidden=true
  $('pPaired').hidden=true
  $('pPaired').replaceChildren()
  window.labSpace?.clear()
  message('')
 }
 function display(item,info,continuing=false){
  if(!continuing)clearBook()
  project=item
  original=info?.file
  available=info?.available??true
  dirty=false
  reset()
  $('pForm').hidden=false
  $('pName').textContent=item.plugin+' · Revision '+item.revision
  $('pMethod').textContent=item.method
  $('pRequirements').textContent=item.requirements
  for(const k of fields)field(k).value=item[k]
  $('pInputs').value=info?.inputs||Object.entries(item.inputs).reduce((s,[k,v],i)=>
   s+(i?',\n':'')+'  '+JSON.stringify(k)+': '+JSON.stringify(v),'{\n')+'\n}'
  $('pRecorded').hidden=!item.expected
  const summary=item.expected?finding(item.expected):''
  $('pBaseline').textContent=summary?'Recorded · '+summary:''
  $('pRecorded').open=!!item.expected&&!summary
  $('pExpected').textContent=item.expected?pretty(item.expected):''
  $('pRun').textContent=item.expected?'Replay locally':'Run locally'
  $('pFork').hidden=!original
  $('pSave').hidden=!!original
  if(original)message(available?'Inspected only. SHA-256 '+info.sha256:'Matching plugin or method unavailable. You can still inspect the file.',!available)
  if(info?.history)evidence(info.history)
  controls()
 }
 function draft(){
  if(original)return original
  const meta={...project}
  for(const k of fields)meta[k]=field(k).value
  delete meta.inputs
  // Keep the input JSON verbatim so duplicate keys fail validation on the server.
  const inputs=$('pInputs').value.trim()
  if(!inputs.startsWith('{')||!inputs.endsWith('}'))throw Error('Enter a JSON object for inputs.')
  JSON.parse(inputs)
  return JSON.stringify(meta).slice(0,-1)+',"inputs":'+inputs+'}'
 }
 const discard=()=>!(dirty||$('pEntry').value.trim())||confirm('Discard unsaved project changes or notebook text?')
 $('pNew').onclick=()=>{if(discard())display(templates[$('pPlugin').selectedIndex])}
 $('pClose').onclick=()=>{if(discard()){dirty=false;$('pForm').hidden=true;reset();clearBook()}}
 $('pOpen').onclick=()=>{$('pFile').value='';$('pFile').click()}
 $('pFile').onchange=()=>task(async()=>{
  const file=$('pFile').files[0]
  if(!file||!discard())return
  if(file.size>256000)throw Error('Project exceeds 256,000 bytes.')
  const info=await request(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()),'inspect')
  display(JSON.parse(info.file),info)
 })
 $('pFork').onclick=()=>{
  const {expected,...copy}=recorded?JSON.parse(recorded):project
  display({...copy,revision:copy.revision+1,parent:fingerprint},{available,inputs:$('pInputs').value},true)
  dirty=true
  message('New draft. The previous result stays in the original file.')
 }
 $('pForm').oninput=()=>{dirty=true;reset();$('pFork').hidden=true;$('pRun').textContent='Run locally'}
 $('pRun').onclick=()=>task(async()=>{
  const rule=approvedRule
  approvedRule=null
  const raw=recorded||draft()
  window.labSpace?.progress('Running the project locally. Keep this tab open until the result arrives.')
  message('Running locally…')
  const recording=$('pRecord').checked
  const info=await request(raw,recording?'record/'+(book||'new'):'run')
  if(info.book)book=info.book
  if(info.error){
   if(info.book){pages(await request(JSON.stringify({book}),'book'));await library()}
   throw Error(info.error)
  }
  evidence(info.history)
  $('pOutput').textContent=pretty(info.result)
  $('pOutput').hidden=info.status==='match'
  $('pFinding').textContent=finding(info.result)
  if(rule&&info.status==='computed'){
   $('pConclusion').value=projectGuide.comparison(rule,info.result)
   $('pDecision').hidden=false
   $('pToNote').hidden=!info.book
   $('pFollow').hidden=!info.book||!rule.brief.cycle
   if(!$('pFollow').hidden){
    const rain=rule.key==='rain'
    $('cBudget').value=rain?8:Math.min(12,1+new Set(project.inputs.pairs.map(row=>row[0])).size)
    if(rain){
     const threshold=rule.op==='>'?Math.floor(rule.target*100+1e-9)+1:Math.ceil(rule.target*100-1e-9)
     $('cTarget').value=rule.op==='<'||threshold<1||threshold>10000?'':threshold/100
    }
   }
  }
  $('pFinding').hidden=!$('pFinding').textContent
  $('pAdvice').textContent=info.status==='mismatch'?'Check the recorded inputs and plugin version before interpreting this result.':projectGuide.explain(project.plugin,info.result)
  $('pAdvice').hidden=!$('pAdvice').textContent
  // Only the coordinator generates this fragment. All dataset labels are HTML-escaped.
  $('pPaired').innerHTML=info.pairedReport||''
  $('pPaired').hidden=!info.pairedReport
  if(info.status==='mismatch')$('pRecorded').open=true
  if(info.status==='computed'){
   recorded=info.file
   $('pFork').hidden=false
   dirty=true
   $('pSave').hidden=false
   $('pSave').textContent='Save with result'
   $('pRun').textContent='Replay locally'
   message('Computed locally. Save this result for someone else to replay.')
  }else if(info.status==='match')message('Replay matched the recorded result on the same inputs. Independent evidence still requires new observations.')
  else message('Replay differs. Compare the recorded result above with this run below. The original is unchanged.',true)
  if(info.book){pages(await request(JSON.stringify({book}),'book'));await library()}
  window.labSpace?.result(info,JSON.parse(raw))
 })
 let preview=null
 function clearPreview(){
  preview=null
  $('peerPreview').textContent=''
  $('peerImport').hidden=$('peerPreview').hidden=true
 }
 function peerText(r){
  return [r.reviewer+' · '+r.decision,'Reported replay · '+r.outcome,'Disclosure · '+r.disclosure,
   'Reference · '+r.reference,'Assessment · '+r.assessment,'Proposed change · '+r.proposal,
   'Expected SHA-256 · '+r.expected,'Observed SHA-256 · '+r.observed,
   'Identity and independence are unverified. A replay uses the original observations.'].join('\n')
 }
 function peer(action,data){
  return request(JSON.stringify({action,project:fingerprint,...data}),'peer')
 }
 function peerTask(fn){
  return task(async()=>{
   $('peerStatus').textContent=''
   try{await fn()}catch(e){$('peerStatus').textContent=e.message;message(e.message,true)}
  })
 }
 function peerSave(data,name){
  const link=document.createElement('a')
  link.download=name+'-'+fingerprint.slice(0,12)+(data.type==='application/zip'?'.zip':'.json')
  link.href=URL.createObjectURL(data)
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 $('peerKit').onclick=()=>peerTask(async()=>{
  const r=await fetch('/project-kit',{method:'POST',headers:{'Content-Type':'application/json'},body:recorded||original})
  if(!r.ok)throw Error('Review ZIP request failed.')
  if(r.headers.get('Content-Type')!=='application/zip')throw Error((await r.json()).error)
  peerSave(await r.blob(),'study')
  $('peerStatus').textContent='Review ZIP prepared. Nothing was sent.'
 })
 $('peerWrite').onclick=()=>peerTask(async()=>{
  const report=await peer('write',{reviewer:$('peerReviewer').value,decision:$('peerDecision').value,
   disclosure:$('peerDisclosure').value,reference:$('peerReference').value,
   assessment:$('peerAssessment').value,proposal:$('peerProposal').value})
  peerSave(new Blob([pretty(report)],{type:'application/json'}),'review')
  $('peerStatus').textContent='Review prepared · reported replay '+report.outcome+'. Check the JSON before sharing.'
 })
 $('peerFile').onchange=()=>peerTask(async()=>{
  clearPreview()
  const file=$('peerFile').files[0]
  if(!file)return
  if(file.size>64000)throw Error('Review file exceeds 64,000 bytes.')
  const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
  preview=await peer('preview',{raw})
  $('peerPreview').textContent=peerText(preview)
  $('peerImport').hidden=$('peerPreview').hidden=false
 })
 $('peerImport').onclick=()=>peerTask(async()=>{
  evidence(await peer('import',{report:preview}))
  clearPreview()
  $('peerFile').value=''
  $('peerStatus').textContent='Review appended. Respond in the evidence history below.'
 })
 function replyForm(entry,review){
  const form=document.createElement('details')
  form.innerHTML='<summary>Respond to this review</summary><label>Author or team<input maxlength="120"></label><label>Response, rationale and planned changes<textarea maxlength="2000" rows="3"></textarea></label><button>Append response</button><p role="status"></p>'
  form.querySelector('button').onclick=()=>task(async()=>{
   try{
    evidence(await peer('respond',{review,author:form.querySelector('input').value,response:form.querySelector('textarea').value}))
    message('Response recorded. Use Create revision to change the project and preserve this history.')
   }catch(e){form.querySelector('p').textContent=e.message}
  })
  entry.append(form)
 }
 $('pSubmitReview').onclick=()=>task(async()=>{
  const raw=JSON.stringify({project:fingerprint,kind:$('pKind').value,reviewer:$('pReviewer').value,
   citation:$('pCitation').value,note:$('pNote').value})
  evidence(await request(raw,'review'))
  $('pReview').open=false
  $('pKind').value=$('pNote').value=$('pCitation').value=''
  message('Review added to this revision’s local history.')
 })
 $('pAllEvents').onclick=()=>task(async()=>{
  evidence(await request(recorded||original,'history'))
 })
 $('pExportHistory').onclick=()=>task(async()=>{
  const log=await request(recorded||original,'history')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([pretty(log)],{type:'application/json'}))
  link.download='evidence-'+fingerprint.slice(0,12)+'.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 })
 $('pSave').onclick=()=>task(async()=>{
  const raw=recorded||(await request(draft(),'inspect')).file
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([raw],{type:'application/json'}))
  link.download=project.plugin.split('@')[0]+'-r'+project.revision+'.qwxrk'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
  dirty=false
  message('Download prepared. Check credit and private details before sharing.')
 })
 window.projectReplayBaseline=()=>recorded?pretty(JSON.parse(recorded).expected):original?$('pExpected').textContent:''
 window.inspectStudy=(item,onReady)=>task(async()=>{
  if(!discard())return
  const info=await request(item.file,'inspect')
  display(JSON.parse(info.file),info)
  $('pSave').hidden=false
  $('pSave').textContent='Save project'
  onReady?.()
  window.labSpace.go('research')
 })
 window.openCubeReplay=(expected,prediction)=>{
  if(busy||!discard())return
  const template=templates.find(t=>t.plugin==='cubes@1')
  $('deskButton').click()
  root.scrollIntoView({block:'center'})
  if(!template)return message('Cube plugin unavailable. Restart the updated lab.',true)
  task(async()=>{
   const raw=JSON.stringify({...template,expected,notes:'Browser count using six neighbors per cube. Prediction: '+prediction})
   const info=await request(raw,'inspect')
   display(JSON.parse(info.file),info)
   $('pSave').hidden=false
   $('pSave').textContent='Save project'
   $('pRun').focus()
   message('Your browser counted neighboring cubes. Replay to check the same shapes using a grid scan.')
  })
 }
 task(async()=>{
  templates=await (await fetch('/project-templates')).json()
  for(const t of templates)$('pPlugin').add(new Option(t.plugin,t.plugin))
  const guide=projectGuide.setup(templates,request,(item,rule)=>{
   if(!discard())return
   display(item)
   approvedRule=rule
   dirty=true
   $('pRun').click()
   $('pStatus').scrollIntoView({block:'center'})
  })
  $('pGuide').onclick=()=>guide()
  $('pAssistant').onclick=()=>guide('assistant')
  $('pImport').onclick=()=>guide(true)
  await library()
 })
})()
