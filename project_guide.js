// Guided setup only. All runs and receipts use the portable project workflow.
const projectGuide = (()=>{
 const studies = {
  paired:['Field trials','Compare paired measurements','Averages give every pair equal weight. A change alone cannot establish cause.','Repeat the comparison without the largest site and check whether the direction changes.'],
  rain:['Water collection','Model rain capture','This model assumes a fixed layout and simulated rainfall.','Change channel capacity and compare capture on the same layout.'],
  transit:['Astronomy','Measure a brightness dip','Folded brightness bins alone cannot confirm a planet.','Vary the event window and check how sensitive the depth is.'],
  grid:['Mathematics','Test a point arrangement','This checks only the supplied coordinates.','Add points toward a total of 12 and check for new collinear triples.'],
  cubes:['Geometry','Compare surface and volume','The comparison applies to these two voxel shapes.','Try another connected shape with the same exposed surface.'],
  simulation:['Engineering','Search simulated designs','One seeded batch cannot rule out better designs.','Repeat with a new seed and keep the same target.']
 }
 function explain(plugin,r){
  const study=studies[plugin.split('@')[0]]
  if(!study||!plugin.endsWith('@1'))return ''
  const detail=plugin==='paired@1'? 'B was higher in '+r.higher+' pairs, lower in '+r.lower+' and unchanged in '+r.tied+'. ':
   plugin==='grid@1'?(r.solved?'This layout meets the 12-point goal. ':'This layout falls short of the 12-point goal. '):''
  const next=plugin==='grid@1'&&r.solved?'Move one point and check which triples appear.':study[3]
  return detail+study[2]+' Next step — '+next
 }
 // Criteria are explicit. Free text is never interpreted as a verdict or a tool call.
 const plans={
  paired:['Condition A versus B within each pair','Mean B minus A','Site imbalance, measurement order and inconsistent units','mean change',0,r=>r.mean_change],
  rain:['Channel capacity at fixed layout','Captured inflow (%)','Fixed inflow and layout may not represent field conditions','capture (%)',70,r=>r.capture_basis_points/100],
  transit:['Event window versus baseline','Median depth (ppm)','Bin spacing and stellar variability can change the depth','depth (ppm)',0,r=>r.depth_hundredths_ppm/100],
  grid:['Point arrangement on the fixed grid','Twelve points without a collinear triple (1 if true, 0 otherwise)','One failed arrangement cannot rule out a solution','solution indicator',1,r=>Number(r.solved)],
  cubes:['Arrangement of unit cubes','Equal area with different volumes (1 if true, 0 otherwise)','Grid alignment and the exposed-face convention limit the claim','counterexample indicator',1,r=>Number(r.counterexample)],
  simulation:['Candidate design at fixed seed and capacity','Number of candidates meeting the target','Choice of seed and search space limit generalization','hits',1,r=>r.hits]
 }
 function comparison(plan,result){
  const value=plans[plan.key][5](result)
  if(!Number.isFinite(value))return 'No comparable result. Review the calculation.'
  const met=plan.op==='>'?value>plan.target:plan.op==='<'?value<plan.target:value>=plan.target
  const worth=plan.worth||{},sure=worth.sure
  const forecast=sure===undefined?'':'You gave this a '+sure+'% chance.'+((met?sure<=20:sure>=80)?' That is a surprise, so check the inputs before explaining it.':'')+' '
  const action=met?worth.right:worth.wrong
  return 'Observed '+plans[plan.key][3]+' = '+value+'. The criterion ('+plan.op+' '+plan.target+') was '+(met?'met':'not met')+' on these inputs. '+forecast+(action?'Your plan for this outcome: '+action.replace(/[.\s]*$/,'. '):'')+studies[plan.key][2]+' Follow-up: '+plan.brief.follow
 }
 function setup(templates,request,finish){
  const dialog=$('guide')
  dialog.innerHTML=`<style>
   #guide{width:min(640px,94vw);box-sizing:border-box;max-height:90dvh;background:#1b1b26;color:#eeeefa;border:1px solid #504b69;border-radius:18px;padding:clamp(16px,4vw,30px)}
   #guide::backdrop{background:#080812ce}
   #guide h2{margin:12px 0 18px;font-size:23px}
   #guide small{color:#bdaaff;text-transform:uppercase;letter-spacing:.1em}
   #guideChoices{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(215px,100%),1fr));gap:10px}
   #guideChoices button{display:grid;justify-content:start;text-align:left;padding:18px;background:#252535;border-radius:12px}
   #guideChoices button:hover{background:#393452;border-color:#bdaaff}
   #guide p{line-height:1.5;overflow-wrap:anywhere}
   #gColumns{border:1px solid #504b69;border-radius:10px;padding:14px;min-width:0}
   #gColumns select{display:block;width:100%;margin:4px 0 12px}
   #gBalance{color:#91e3ce}
   #guide #gError{color:#ffca93;white-space:pre-line}
   #gStats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(125px,100%),1fr));gap:8px}
   #gStats div{background:#242637;padding:12px;border-radius:10px;overflow-wrap:anywhere}
   #gStats dd{margin:6px 0 0;font-size:17px;color:#b4f1e3}
   #gStats dt{color:#bbbcd1;font-size:13px}
   #gPaste{white-space:pre;overflow:auto}
   #gSure{width:100%;margin:14px 0}
   #gSureValue{display:block;font-size:30px;color:#b4f1e3}
   #guide .g-why{color:#bbbcd1}
   #guide .g-flag{color:#ffca93}
   #gRecap{border-left:3px solid #91e3ce;padding:4px 14px;margin-bottom:16px;overflow-wrap:anywhere}
   #guide .p-actions{justify-content:space-between;margin-top:18px}
   #portableLab #pAdvice{padding:14px;border-left:3px solid #91e3ce;line-height:1.55;background:#192729}
  </style>
  <div class="row"><small id="gStep"></small><button id="gCancel">Cancel</button></div>
  <h2 id="gTitle" tabindex="-1"></h2>
  <div id="gAsk" hidden>
   <label>What would you like to investigate?<textarea id="gIdea" rows="2" maxlength="4000"></textarea></label>
   <button id="gSuggest">Suggest a method</button>
   <p id="gReason" role="status">Choose a method below. Suggestions use local keyword matching. Review the available inputs before drawing conclusions.</p>
  </div>
  <div id="guideChoices"></div>
  <div id="gPredict">
   <p id="gPredictWhy" class="g-why">Writing this down first keeps the result from rewriting your expectation. Start from the example and change it.</p>
   <label>Research question<textarea id="gQuestion" rows="2" maxlength="4000"></textarea></label>
   <label>What do you predict?<textarea id="gPrediction" rows="2" maxlength="4000"></textarea></label>
   <label id="gSetting"><span></span><input type="number" id="gNumber" step="1"></label>
   <div id="gRule" hidden>
    <label>Decision rule for <span id="gMetric"></span>
     <select id="gOperator"><option value=">">Greater than</option><option value=">=">At least</option><option value="<">Less than</option></select>
     <input type="number" step="any" id="gTarget" aria-label="Decision threshold"></label>
    <p>Only this rule is evaluated. Check that it matches your prediction and the units of your data.</p>
    <button type="button" id="gDraftPrediction">Draft prediction from rule</button>
   </div>
  </div>
  <div id="gConfidence" hidden>
   <p id="gClaim"></p>
   <p class="g-why">If you already know the answer, the run teaches you little. Your answer is saved with the plan so you can compare it with the result.</p>
   <label>Chance the prediction is right<input type="range" id="gSure" min="0" max="100" step="5" value="50"></label>
   <output id="gSureValue" for="gSure"></output>
   <p id="gSureNote" role="status"></p>
  </div>
  <div id="gUse" hidden>
   <p class="g-why">A result matters when someone acts on it. The text below is an example to replace with your own.</p>
   <label>Would the answer change what you do?<select id="gActs"><option value="yes">Yes, I would act differently</option><option value="no">No, I would do the same either way</option></select></label>
   <div id="gOutcomes">
    <label>If the prediction is right, I will<textarea id="gRight" rows="2" maxlength="200"></textarea></label>
    <label>If it is wrong, I will<textarea id="gWrong" rows="2" maxlength="200"></textarea></label>
   </div>
   <p id="gActsNote" role="status"></p>
  </div>
  <div id="gTiming" hidden>
   <p class="g-why">If nothing has changed, someone may have answered it already, or hit a problem you have not seen yet. A new tool, dataset, measurement or decision are all good reasons.</p>
   <label>This is worth answering now because<textarea id="gWhyNow" rows="3" maxlength="200"></textarea></label>
  </div>
  <button type="button" id="gSkip" hidden>Skip to the design</button>
  <div id="gDetails">
   <div id="gRecap" hidden></div>
   <div id="gPlan" hidden>
    <label>Variable or comparison<input id="gVariable" maxlength="350"></label>
    <label>Measured outcome<input id="gOutcome" maxlength="350" readonly></label>
    <label>Potential confounders or limitations<textarea id="gRisks" rows="2" maxlength="600"></textarea></label>
    <label>Competing explanation<textarea id="gRival" rows="2" maxlength="350"></textarea></label>
    <label>What evidence would distinguish the explanations?<textarea id="gTest" rows="2" maxlength="350"></textarea></label>
    <p>Review checks the last 100 local notebook entries and available director and literature reports. These records stay out of model requests.</p>
    <details><summary>Optional model critique</summary>
     <p>Use a browser-accessible chat completions endpoint. Sending shares the question and method with the chosen provider. Leave blank for offline planning.</p>
     <label>Endpoint<input type="url" id="gEndpoint" placeholder="http://localhost:11434/v1/chat/completions"></label>
     <label>Model<input id="gModel" maxlength="100"></label>
     <label>Optional API token<input type="password" autocomplete="off" id="gToken"></label>
     <button id="gCritique">Send question and method for critique</button>
     <p id="gFeedback" role="status"></p>
    </details>
   </div>
   <div id="gData">
    <label>Measurements <select id="gMode"><option value="sample">Synthetic gutter example</option><option value="file">Import CSV, TSV or JSON</option><option value="paste">Paste measurements</option></select></label>
    <div id="gUpload" hidden>
     <p>Include headers for site, pair, A and B or map your own. JSON also accepts rows like <code>[["Hill","1",42,48]]</code>. Remove private fields first. The local coordinator reads the whole dataset. Only selected fields enter the project.</p>
     <label id="gFileLabel">Dataset<input type="file" id="gFile" accept=".csv,.tsv,.json"></label>
     <div id="gClipboard" hidden>
      <label>Format<select id="gFormat"><option value="tsv">Spreadsheet (tabs)</option><option value="csv">CSV</option><option value="json">JSON</option></select></label>
      <label>Paste rows<textarea rows="5" id="gPaste" spellcheck="false"></textarea></label>
     </div>
     <button id="gMap" hidden>Map columns</button>
     <fieldset id="gColumns" hidden><legend>Match your measurements</legend>
      <p id="gCount"></p>
      <label>Site<select></select></label><label>Pair ID<select></select></label>
      <label>A · Baseline<select></select></label><label>B · Comparison<select></select></label>
     </fieldset>
     <label>Source and reuse terms<input id="gSource" maxlength="4000"></label>
    </div>
    <label>Measurement unit<input id="gUnit" maxlength="40"></label>
   </div>
  </div>
  <div id="gReview"><p id="gSummary"></p><p id="gMethod"></p><p id="gAudit" style="white-space:pre-line"></p>
  <section id="gBrief" hidden style="border:1px solid #514b69;border-radius:12px;padding:16px;overflow-wrap:anywhere">
   <h3>Evidence before you run</h3><div id="gEvidence"></div>
   <button id="gDownload">Save private evidence brief</button>
   <p>The project keeps the brief fingerprint and recommendation. The separate brief includes local record references and cached metadata.</p>
  </section>
  <dl id="gStats"></dl><p id="gBalance"></p><pre id="gPreview"></pre><p id="gLimit"></p>
  <label><input type="checkbox" id="gRecord"> Store full inputs, results and failed runs in a local notebook</label></div>
  <p id="gError" role="alert"></p>
  <div class="p-actions" id="gActions"><button id="gBack">Back</button><button id="gNext" class="primary"></button></div>`
  let step,template,key,prepared,assisted,rule,critique=''
  const rivals={
   paired:['Site composition could explain the pooled difference.','Compare site means and check the influence of each site.'],
   rain:['The layout may explain capture better than capacity.','Compare layouts at matched capacity and flow.'],
   transit:['Stellar variability could mimic the dip.','Compare the predicted phase with a shifted control in a separate sector.'],
   grid:['The pattern may hide a shallow diagonal.','Check every triple with an exact determinant.'],
   cubes:['Shared faces may have been counted twice.','Check exposed faces by subtracting twice the number of shared faces.'],
   simulation:['The selected seed may favor unusually strong designs.','Repeat with a new seed and unchanged threshold.']
  }
  // Editable examples. An untouched example is labelled as such in the record.
  const examples={
   paired:['Keep condition B and repeat the comparison at a new site.','Keep condition A and look for site differences.','I have paired readings and must choose between A and B.'],
   rain:['Build a test channel at this capacity.','Change the layout before trying a larger channel.','I need a channel size before building a test piece.'],
   transit:['Check the same timing in another sector.','Drop this target and move to the next one.','Another observing sector is available to compare.'],
   grid:['Save the layout and look for a different one.','Move the points on the failing line and retry.','I have a new arrangement that has not been checked.'],
   cubes:['Look for the smallest pair that behaves this way.','Try shapes with a larger volume difference.','I have a specific pair of shapes to compare.'],
   simulation:['Retest the best design with a new seed.','Change the design rules before searching again.','I need a starting design for the next test.']
  }
  const relations={'>':'greater than','>=':'at least','<':'less than'}
  let answers={},touched=false
  const same=(a,b)=>a.trim().toLowerCase()===b.trim().toLowerCase()
  const criterion=()=>plans[key][3]+' '+$('gOperator').value+' '+$('gTarget').value
  function flags(){
   const list=[]
   if(answers.sure!==undefined&&(answers.sure>=95||answers.sure<=5))list.push('You are almost certain of the answer, so this run may teach you little.')
   if(answers.acts===false)list.push('You would do the same thing either way.')
   return list
  }
  function worthLines(){
   const example=(value,index)=>value+(same(value,examples[key][index])?' (unedited example)':'')
   return ['Confidence: '+(answers.sure===undefined?'not answered':answers.sure+'% that '+criterion()),
    ...(answers.acts===undefined?['If right or wrong: not answered']:answers.acts?
     ['If right: '+example(answers.right,0),'If wrong: '+example(answers.wrong,1)]:['If right or wrong: same action either way']),
    'Why now: '+(answers.now===undefined?'not answered':example(answers.now,2)),
    ...flags().map(f=>'Worth checking: '+f)]
  }
  function sureNote(){
   const n=$('gSure').valueAsNumber,note=$('gSureNote')
   $('gSureValue').textContent=touched?n+'%':'Move the slider to answer'
   const certain=n>=95||n<=5
   note.className=touched&&certain?'g-flag':''
   note.textContent=!touched?'Example: 70% means you expect to be right about 14 times in 20.':
    (certain?'You are almost certain. This may teach you little, unless you are checking a result that others rely on. ':
     'Out of 20 predictions like this, you expect about '+n/5+' to be right. ')+
    (n<50?'You expect this one to fail. You can go back and predict what you really expect.':'')
  }
  function actsNote(){
   const acts=$('gActs').value==='yes',alike=acts&&$('gRight').value.trim()&&same($('gRight').value,$('gWrong').value)
   $('gOutcomes').hidden=!acts
   $('gActsNote').className=!acts||alike?'g-flag':''
   $('gActsNote').textContent=!acts||alike?'Both outcomes lead to the same action. You can still run it, for example to check a result the next test depends on.':'The two outcomes lead to different actions, so the result can guide you.'
  }
  $('gSure').oninput=$('gSure').onpointerup=()=>{touched=true;sureNote()}
  $('gActs').onchange=$('gRight').oninput=$('gWrong').oninput=actsNote
  // Each screen stores its own answer. Skipping clears the current and later ones.
  const checks={
   predict(){
    if(!$('gQuestion').value.trim()||!$('gPrediction').value.trim())throw Error('Enter a question and a prediction.')
    if(!Number.isFinite($('gTarget').valueAsNumber))throw Error('Enter a number for the decision rule.')
    checkSetting()
   },
   sure(){
    if(!touched)throw Error('Move the slider to answer, or skip to the design.')
    answers.sure=$('gSure').valueAsNumber
   },
   change(){
    const right=$('gRight').value.trim(),wrong=$('gWrong').value.trim(),acts=$('gActs').value==='yes'
    if(acts&&(!right||!wrong))throw Error('Describe both actions, or skip to the design.')
    delete answers.right;delete answers.wrong
    answers.acts=acts&&!same(right,wrong)
    if(answers.acts)Object.assign(answers,{right,wrong})
   },
   now(){
    const now=$('gWhyNow').value.trim()
    if(!now)throw Error('Give a reason, or skip to the design.')
    answers.now=now
   }
  }
  function skip(){
   const fields={sure:['sure','acts','right','wrong','now'],change:['acts','right','wrong','now'],now:['now']}
   for(const field of fields[step])delete answers[field]
   show('design')
  }
  $('gSkip').onclick=skip
  function recap(){
   const box=$('gRecap')
   box.replaceChildren()
   for(const line of ['Question: '+$('gQuestion').value.trim(),'Prediction: '+$('gPrediction').value.trim(),...worthLines()]){
    const el=document.createElement('p')
    el.textContent=line
    if(line.startsWith('Worth checking'))el.className='g-flag'
    box.append(el)
   }
  }
  function showBrief(b){
   const box=$('gEvidence')
   box.replaceChildren()
   const line=(tag,text)=>{
    const el=document.createElement(tag)
    el.textContent=text
    box.append(el)
    return el
   }
   for(const error of b.errors)line('p',error)
   line('strong','What this method can establish')
   line('p',b.scope)
   line('p','Your prediction is a hypothesis. Library examples and paper titles are context. Independent replication requires separate evidence.')
   line('strong','Prior runs with identical inputs and method')
   line('p',b.count?b.count+' recorded. Latest entries shown below.':'No matches found in the available recent entries.')
   for(const r of b.runs)line('p',r.date+' · '+r.status+' · '+r.ref.slice(0,12))
   line('strong','Library comparisons')
   for(const e of b.examples)line('p',e.path+' · '+(e.same?'Same inputs':'Different inputs')+' · '+e.question+' '+e.source)
   line('strong','Director · related research area')
   line('p',b.director||'No relevant local director recommendation available.')
   line('strong','Cached literature · title comparison')
   line('p',b.papers.length?'Shared terms are search clues. Read the papers before inferring agreement.':'No relevant cached references available. No online search was made.')
   for(const p of b.papers){
    const a=line('a',p.title)
    a.href=p.url
    a.target='_blank'
    a.rel='noopener noreferrer'
    line('p',p.source+' · '+(p.overlap.length?'Shared words: '+p.overlap.join(', '):'Topic match only'))
   }
   line('strong','Suggested next check')
   line('p',b.follow)
   $('gDownload').onclick=()=>{
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob([JSON.stringify(b,null,2)],{type:'application/json'}))
    link.download='private-evidence-brief.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),1000)
   }
  }
  $('gSuggest').onclick=()=>{
   const idea=$('gIdea').value.trim()
   const match=[['transit',/transit|brightness|tess|star\b/i],['grid',/grid|collinear/i],['cubes',/cube|voxel|surface area/i],['paired',/paired|measurements|before|after|compare/i],['rain',/rain|gutter|capture/i],['simulation',/seed|simulat/i]].find(([,pattern])=>pattern.test(idea))
   const pick=match?.[0]
   for(const b of $('guideChoices').children)b.style.outline=b.dataset.method===pick?'2px solid #91e3ce':''
   $('gReason').textContent=pick?'Suggested method — '+studies[pick][1]+'. '+plans[pick][1]+'. Choose it below or select another method.':'No close match. Choose a supported method or revise the question. Paired trials require actual A and B measurements.'
  }
  $('gQuestion').oninput=()=>{critique=$('gFeedback').textContent=''}
  $('gCritique').onclick=()=>busy(async()=>{
   const url=new URL($('gEndpoint').value)
   const model=$('gModel').value.trim(),token=$('gToken').value.trim()
   if(url.username||url.password||url.search||url.hash||!(url.protocol==='https:'||url.protocol==='http:'&&['localhost','127.0.0.1','[::1]'].includes(url.hostname)))throw Error('Choose HTTPS or a loopback HTTP endpoint without credentials or query parameters.')
   const question=$('gQuestion').value.trim()
   if(!model||!question)throw Error('Enter a question and model.')
   if(!confirm('Send this question and method to '+url.href+' using '+model+(token?' with the entered token':'')+'?\n\n'+question+'\n'+template.method))return
   $('gToken').value=''
   const headers={'Content-Type':'application/json'}
   if(token)headers.Authorization='Bearer '+token
   const response=await fetch(url,{method:'POST',headers,credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(30000),
    body:JSON.stringify({model,max_tokens:200,messages:[{role:'user',content:'Suggest one testable prediction and one confounder in plain text. Question: '+question+' Method: '+template.method}]})})
   if(!response.ok)throw Error('Model request failed. You can continue offline.')
   const text=(await response.json()).choices?.[0]?.message?.content
   if(typeof text!=='string'||!text.trim())throw Error('No model critique received.')
   critique='Unverified suggestion from '+model+' at '+url.origin+' — '+text.slice(0,700)
   $('gFeedback').textContent=critique
  })
  const settings={rain:['Channel capacity','capacity',5,50],transit:['Half-window in minutes','minutes',20,110]}
  function checkSetting(){
   if(!settings[key])return
   const number=$('gNumber')
   if(!Number.isInteger(number.valueAsNumber)||number.valueAsNumber<+number.min||number.valueAsNumber>+number.max)throw Error('Enter a whole number in the stated range.')
  }
  const screens={
   choose:['Choose','Choose an experiment',''],
   predict:['Worth running?','What do you think will happen?','Next: how sure are you?'],
   sure:['Worth running?','How sure are you?','Next: what would change?'],
   change:['Worth running?','What would you do with the answer?','Next: why now?'],
   now:['Worth running?','Why answer this now?','Next: design the test'],
   design:['Design','Describe your hypothesis','Review inputs'],
   review:['Review','Review your experiment','Run locally']
  }
  const route=()=>assisted?Object.keys(screens):['choose','design','review']
  function show(name){
   step=name
   const [stage,title,next]=screens[name],worth=['predict','sure','change','now']
   const stages=[...new Set(route().map(n=>screens[n][0]))]
   $('gStep').textContent=(assisted?'Step ':'New research project · ')+(stages.indexOf(stage)+1)+' of '+stages.length+' · '+stage+
    (worth.includes(name)?' '+(worth.indexOf(name)+1)+'/4':'')
   $('gTitle').textContent=assisted&&name==='choose'?'Plan with the research assistant':assisted&&name==='design'?'How will you test it?':title
   $('guideChoices').hidden=name!=='choose'
   $('gAsk').hidden=!assisted||name!=='choose'
   $('gPredict').hidden=name!==(assisted?'predict':'design')
   $('gPredictWhy').hidden=$('gRule').hidden=$('gPlan').hidden=$('gRecap').hidden=!assisted
   $('gConfidence').hidden=name!=='sure'
   $('gUse').hidden=name!=='change'
   $('gTiming').hidden=name!=='now'
   $('gSkip').hidden=!['sure','change','now'].includes(name)
   $('gDetails').hidden=name!=='design'
   $('gReview').hidden=name!=='review'
   $('gActions').hidden=name==='choose'
   $('gNext').textContent=assisted&&name==='review'?'Approve and run once':next
   if(name==='sure'){
    $('gClaim').textContent=$('gPrediction').value.trim()+' It counts as right if '+plans[key][3]+' is '+relations[$('gOperator').value]+' '+$('gTarget').value+'.'
    sureNote()
   }
   if(name==='change')actsNote()
   if(assisted&&name==='design')recap()
   $('gError').textContent=''
   dialog.scrollTop=0
   $('gTitle').focus()
  }
  function choose(k,t){
   key=k
   template=t
   $('gQuestion').value=assisted&&$('gIdea').value.trim()||t.question
   $('gVariable').value=plans[k][0]
   $('gOutcome').value=plans[k][1]
   $('gRisks').value=plans[k][2]
   ;[$('gRival').value,$('gTest').value]=rivals[k]
   $('gMetric').textContent=plans[k][3]
   $('gTarget').value=plans[k][4]
   $('gOperator').value=plans[k][4]===0?'>':'>='
   critique=$('gFeedback').textContent=''
   $('gPrediction').value=t.hypothesis
   $('gData').hidden=k!=='paired'
   $('gMode').value='sample'
   wasSample=true
   $('gUpload').hidden=true
   $('gUnit').value=t.inputs.unit||''
   $('gFile').value=$('gSource').value=''
   $('gPaste').value=''
   $('gFormat').value='tsv'
   resetColumns()
   $('gSetting').hidden=!settings[k]
   if(settings[k]){
    const [label,field,min,max]=settings[k]
    $('gSetting').firstElementChild.textContent=label+' ('+min+'–'+max+')'
    Object.assign($('gNumber'),{min,max,value:t.inputs[field]})
   }
   answers={}
   touched=false
   $('gSure').value=50
   $('gActs').value='yes'
   ;[$('gRight').value,$('gWrong').value,$('gWhyNow').value]=examples[k]
   show(route()[1])
  }
  for(const [k,[discipline,title]] of Object.entries(studies)){
   const t=templates.find(x=>x.plugin===k+'@1')
   if(!t)continue
   const button=document.createElement('button')
   button.innerHTML='<small>'+discipline+'</small>'+title
   button.onclick=()=>choose(k,t)
   button.dataset.method=k
   if(k==='paired')button.id='gPaired'
   $('guideChoices').append(button)
  }
  let wasSample=true
  $('gMode').onchange=()=>{
   const sample=$('gMode').value==='sample'
   $('gUpload').hidden=sample
   const paste=$('gMode').value==='paste'
   $('gFileLabel').hidden=paste
   $('gClipboard').hidden=!paste
   resetColumns()
   if(sample||wasSample)$('gUnit').value=sample?template.inputs.unit:''
   wasSample=sample
   const generic='How does B compare with A across matched observations?'
   if([generic,template.question].includes($('gQuestion').value))
    $('gQuestion').value=sample?template.question:generic
   if(assisted)recap()
  }
  const selectors=[...$('gColumns').querySelectorAll('select')]
  function resetColumns(){
   $('gMap').hidden=$('gMode').value==='paste'?!$('gPaste').value.trim():!$('gFile').files.length
   $('gColumns').hidden=true
   selectors.forEach(s=>s.replaceChildren())
   $('gError').textContent=''
  }
  $('gFile').onchange=$('gFormat').onchange=$('gPaste').oninput=resetColumns
  async function readFile(){
     if($('gMode').value==='paste'){
      const text=$('gPaste').value
      if(!text.trim())throw Error('Paste your measurements first.')
      return {text,format:$('gFormat').value}
     }
     const file=$('gFile').files[0]
     if(!file||!/\.(csv|tsv|json)$/i.test(file.name)||file.size>256000)throw Error('Select a CSV, TSV or JSON file up to 256,000 bytes.')
     const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
     return {text,format:file.name.split('.').pop().toLowerCase()}
  }
  function importRows(payload){
   const raw=JSON.stringify(payload)
   if(new TextEncoder().encode(raw).length>256000)throw Error('Import exceeds 256,000 bytes including formatting. Remove unused columns or reduce the dataset.')
   return request(raw,'import')
  }
  $('gMap').onclick=()=>busy(async()=>{
   const {headers}=await importRows({...await readFile(),headers_only:true})
   selectors.forEach((s,i)=>{
    s.replaceChildren(new Option('Choose a column',''),...headers.map(h=>new Option(h,h)))
    s.value=headers.find(h=>h.toLowerCase()===['site','pair','a','b'][i])||''
   })
   $('gCount').textContent=headers.length+' columns found. Choose four different columns. The lab calculates B minus A.'
   $('gColumns').hidden=false
   $('gMap').hidden=true
  })
  async function prepare(){
   const item=structuredClone(template)
   item.question=$('gQuestion').value.trim()
   item.hypothesis=$('gPrediction').value.trim()
   if(!item.question||!item.hypothesis)throw Error('Enter a question and a prediction.')
   if(settings[key]){
    checkSetting()
    item.inputs[settings[key][1]]=$('gNumber').valueAsNumber
   }
   if(key==='paired'){
    item.inputs.unit=$('gUnit').value.trim()
    if(!item.inputs.unit)throw Error('Enter a measurement unit.')
    if($('gMode').value!=='sample'){
     item.sources=$('gSource').value.trim()
     if(!item.sources)throw Error('Describe the data source and reuse terms.')
     const payload=await readFile()
     if(!$('gColumns').hidden)payload.columns=selectors.map(s=>s.value)
     item.inputs.pairs=(await importRows(payload)).pairs
     const origin=$('gMode').value==='paste'?'pasted rows':'local file'
     item.notes+=' '+payload.format.toUpperCase()+' import from '+origin+'.'
     if(payload.columns)item.notes+=' Mapping (site, pair, A, B) '+JSON.stringify(payload.columns)
    }
   }
   rule=null
   $('gBrief').hidden=!assisted
   $('gAudit').textContent=''
   if(assisted){
    const target=$('gTarget').valueAsNumber,op=$('gOperator').value
    const variable=$('gVariable').value.trim(),risks=$('gRisks').value.trim()
    if(!Number.isFinite(target)||!variable||!risks)throw Error('Complete the comparison, limitations and decision threshold.')
    const rival=$('gRival').value.trim(),test=$('gTest').value.trim()
    if(!rival||!test)throw Error('Describe a competing explanation and how to test it.')
    const brief=await request(JSON.stringify(item),'plan')
    showBrief(brief)
    rule={key,op,target,brief,worth:{...answers}}
    const audit=['Assistant plan · '+item.plugin,'Comparison: '+variable,'Outcome: '+plans[key][1]+(key==='paired'?' ('+item.inputs.unit+')':''),
      'Decision rule: '+plans[key][3]+' '+op+' '+target,...worthLines(),'Evidence scope: '+brief.scope,'Limitations: '+risks,
      'Alternative: '+rival,'Distinguishing test: '+test,
      'Evidence brief SHA-256: '+brief.fingerprint,'Proposed follow-up: '+brief.follow,
      'Budget: one local calculation. Stop on result or error. No retries.',critique].filter(Boolean).join('\n')
    $('gAudit').textContent=audit
    item.notes+='\n'+audit
    if(item.notes.length>4000)throw Error('The plan is over 4,000 characters. Shorten the limitations or explanations.')
    if(!item.sources)item.sources='Built-in qwxrk lab template '+item.plugin
   }
   await request(JSON.stringify(item),'inspect')
   prepared=item
   $('gSummary').textContent=item.question+' '+item.hypothesis
   $('gMethod').textContent=item.method+' '+item.sources
   const data=item.inputs
   $('gBalance').textContent=''
   $('gStats').replaceChildren()
   if(key==='paired'){
    const counts=new Map()
    for(const [site] of data.pairs)counts.set(site,(counts.get(site)||0)+1)
    const sizes=[...counts.values()]
    const stat=(label,value)=>{
     const box=document.createElement('div'),name=document.createElement('dt'),detail=document.createElement('dd')
     name.textContent=label
     detail.textContent=value
     box.append(name,detail)
     $('gStats').append(box)
    }
    stat('Pairs',data.pairs.length)
    stat('Sites',counts.size)
    for(const [index,label] of [[2,'A'],[3,'B']]){
     const values=data.pairs.map(row=>row[index])
     stat(label+' range · '+data.unit,Math.min(...values)+' to '+Math.max(...values))
    }
    $('gBalance').textContent=Math.min(...sizes)+' to '+Math.max(...sizes)+' pairs per site. '+
     (counts.size===1?'A single site cannot show variation across sites.':new Set(sizes).size>1?
      'Sites with more pairs have more influence on the mean.':'All sites have equal weight.')+
     ($('gMode').value!=='sample'&&!$('gColumns').hidden?' A = '+selectors[2].value+' · B = '+selectors[3].value:'')
   }
   if(key==='paired')$('gPreview').textContent=data.pairs.length+' pairs · '+data.unit+'\nSite / Pair / A / B\n'+data.pairs.map(row=>row.join(' / ')).join('\n')
   else if(key==='rain')$('gPreview').textContent='Channel capacity '+data.capacity+' · '+data.design.length+' cells in the fixed layout'
   else if(key==='transit')$('gPreview').textContent='Event window ±'+data.minutes+' minutes · '+data.points.length+' brightness bins'
   else $('gPreview').textContent=Object.entries(data).map(([label,value])=>label+' = '+JSON.stringify(value)).join('\n')
   $('gLimit').textContent=studies[key][2]
   $('gRecord').checked=$('pRecord').checked
   show('review')
  }
  $('gBack').onclick=()=>show(route()[route().indexOf(step)-1])
  $('gCancel').onclick=()=>dialog.close()
  dialog.oncancel=e=>{if($('gNext').disabled)e.preventDefault()}
  $('gNext').onclick=async()=>{
   if(step==='review'){
    $('pRecord').checked=$('gRecord').checked
    $('pRecord').onchange()
    dialog.close();finish(prepared,rule);return
   }
   if(step==='design')return busy(prepare)
   try{checks[step]()}catch(e){$('gError').textContent=e.message;return}
   show(route()[route().indexOf(step)+1])
  }
  $('gDraftPrediction').onclick=()=>{
   const target=$('gTarget').valueAsNumber
   if(!Number.isFinite(target))return $('gTarget').focus()
   const prediction=$('gPrediction')
   if(prediction.value.trim()&&!confirm('Replace your prediction with a draft from the current rule?'))return
   const relation=relations[$('gOperator').value]
   prediction.value='I predict that '+plans[key][1]+' will be '+relation+' '+target+'.'
   prediction.focus()
  }
  async function busy(action){
   $('gError').textContent=''
   const controls=[...dialog.querySelectorAll('button,input,select,textarea')]
   controls.forEach(c=>c.disabled=true)
   try{await action()}catch(e){$('gError').textContent=e.message}
   finally{controls.forEach(c=>c.disabled=false)}
  }
  dialog.onclose=()=>{
   $('gToken').value=$('gIdea').value=''
   $('gDownload').onclick=null
   $('gEvidence').replaceChildren()
   $('gRival').value=$('gTest').value=$('gRight').value=$('gWrong').value=$('gWhyNow').value=''
   answers={}
   $('gRecap').replaceChildren()
   $('gClaim').textContent=''
   rule=null
   $('gFeedback').textContent=$('gAudit').textContent=critique=''
   for(const id of ['gFile','gPaste','gSource','gQuestion','gPrediction','gUnit'])$(id).value=''
   for(const id of ['gBalance','gPreview','gStats','gSummary','gMethod'])$(id).replaceChildren()
   resetColumns()
   prepared=null
  }
  return (importData=false)=>{
   assisted=importData==='assistant'
   $('gReason').textContent='Choose a method below. Suggestions use local keyword matching. Check that the inputs fit your question.'
   for(const b of $('guideChoices').children)b.style.outline=''
   dialog.showModal()
   show('choose')
   if(importData===true){
    $('gPaired').click()
    $('gMode').value='file'
    $('gMode').onchange()
   }
  }
 }
 return {setup,explain,comparison}
})()
