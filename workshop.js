(()=>{
 const post=async(path,data)=>{
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  if(!r.ok)throw Error('qwxrk lab could not do that. Is it still running?')
  const out=await r.json()
  if(!out.ok)throw Error(out.error)
  return out.result
 }
 const el=(tag,props={},...kids)=>{const n=Object.assign(document.createElement(tag),props);n.append(...kids);return n}
 const pct=v=>(100*v).toFixed(0)+'%'
 async function copy(button,text){
  try{await navigator.clipboard.writeText(text)}
  catch{const t=el('textarea',{value:text});document.body.append(t);t.select();document.execCommand('copy');t.remove()}
  button.textContent='Copied'
  setTimeout(()=>button.textContent='Copy this recap',1800)
 }
 function save(blob,name){
  const a=el('a',{href:URL.createObjectURL(blob),download:name});a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),4000)
 }

 // Small WebGL model view. Drag to turn.
 function viewer(canvas){
  const gl=canvas.getContext('webgl',{antialias:true})
  if(!gl)return {load(){},clear(){}}
  const shader=(type,text)=>{const s=gl.createShader(type);gl.shaderSource(s,text);gl.compileShader(s);return s}
  const p=gl.createProgram()
  gl.attachShader(p,shader(gl.VERTEX_SHADER,`
   attribute vec3 a,n;
   uniform mat3 r;
   uniform vec3 c;
   uniform float s,w;
   varying vec3 v;
   void main(){
    vec3 q=r*((a-c)*s);
    v=r*n;
    gl_Position=vec4(q.x/w,q.y,-q.z*.4,1.);
    gl_Position.xy*=.95*min(1.,w);
   }`))
  gl.attachShader(p,shader(gl.FRAGMENT_SHADER,'precision mediump float;varying vec3 v;void main(){vec3 n=normalize(v);float d=max(dot(n,normalize(vec3(-.4,.7,.6))),0.),f=max(dot(n,normalize(vec3(.8,-.2,.4))),0.);gl_FragColor=vec4(vec3(.17,.19,.25)+vec3(.55,.72,.66)*d+vec3(.24,.18,.36)*f,1.);}'))
  gl.linkProgram(p);gl.useProgram(p)
  const u=k=>gl.getUniformLocation(p,k),buffer=gl.createBuffer()
  let count=0,center=[0,0,0],scale=1,yaw=.6,pitch=canvas.id==='view4'?0:-1.05,last
  function paint(){
   const w=Math.round(canvas.clientWidth*devicePixelRatio),h=Math.round(canvas.clientHeight*devicePixelRatio)
   if(canvas.width!==w)canvas.width=w
   if(canvas.height!==h)canvas.height=h
   if(!w||!h)return
   gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST)
   if(!count)return
   const [a,b,c,d]=[Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch)]
   gl.uniformMatrix3fv(u('r'),false,[a,c*b,d*b,-b,c*a,d*a,0,-d,c])
   gl.uniform3fv(u('c'),center);gl.uniform1f(u('s'),scale);gl.uniform1f(u('w'),w/h)
   gl.drawArrays(gl.TRIANGLES,0,count)
  }
  canvas.onpointerdown=e=>{last=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)}
  canvas.onpointermove=e=>{
   if(!last)return
   yaw+=(e.clientX-last[0])*.01;pitch+=(e.clientY-last[1])*.01;last=[e.clientX,e.clientY];paint()
  }
  canvas.onpointerup=canvas.onpointercancel=()=>last=null
  canvas.tabIndex=0
  canvas.onkeydown=e=>{
   const k={ArrowLeft:[-.15,0],ArrowRight:[.15,0],ArrowUp:[0,-.15],ArrowDown:[0,.15]}[e.key]
   if(k){yaw+=k[0];pitch+=k[1];paint();e.preventDefault()}
  }
  new ResizeObserver(paint).observe(canvas)
  function upload(out,usage){
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,out,usage)
    for(const [name,at] of [['a',0],['n',12]]){const i=gl.getAttribLocation(p,name);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,3,gl.FLOAT,false,24,at)}
  }
  return {
   surface(out){count=out.length/6;upload(out,gl.DYNAMIC_DRAW);paint()},
   clear(){count=0;paint()},
   load(data){
    const view=new DataView(data),n=view.getUint32(80,true),out=new Float32Array(n*18)
    const lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9]
    for(let i=0;i<n;i++){
     const o=84+50*i,v=Array.from({length:9},(_,j)=>view.getFloat32(o+12+4*j,true))
     const e=[0,1,2].map(k=>v[3+k]-v[k]),f=[0,1,2].map(k=>v[6+k]-v[k])
     const q=[e[1]*f[2]-e[2]*f[1],e[2]*f[0]-e[0]*f[2],e[0]*f[1]-e[1]*f[0]],m=Math.hypot(...q)||1
     for(let j=0;j<3;j++)for(let k=0;k<3;k++){
      const x=v[3*j+k];out[i*18+j*6+k]=x;out[i*18+j*6+3+k]=q[k]/m
      lo[k]=Math.min(lo[k],x);hi[k]=Math.max(hi[k],x)
     }
    }
    center=lo.map((v,k)=>(v+hi[k])/2);scale=2/Math.hypot(...lo.map((v,k)=>hi[k]-v));count=n*3
    upload(out,gl.STATIC_DRAW)
    paint()
   }
  }
 }

 // One question at a time. Each step has a name, question, reason and body.
 function wizard(box){
  const bar=el('ol',{className:'stepBar'}),name=el('h2'),why=el('p',{className:'why'}),body=el('div',{className:'stepBody'})
  const back=el('button',{textContent:'← Back'}),next=el('button',{className:'primary'})
  box.append(bar,name,why,body,el('div',{className:'row stepNav'},back,next))
  let list=[],at=0
  function show(){
   const s=list[at]
   bar.replaceChildren(...list.map((v,k)=>{
    const b=el('button',{textContent:(k+1)+'. '+v.name});b.onclick=()=>go(k)
    if(k===at)b.setAttribute('aria-current','step')
    return el('li',{},b)
   }))
   name.textContent=s.question;why.textContent=s.why
   body.replaceChildren(...[s.body()].flat())
   back.style.visibility=at?'visible':'hidden'
   next.hidden=at===list.length-1
   if(!next.hidden)next.textContent='Next: '+list[at+1].name.toLowerCase()+' →'
  }
  function go(i){at=Math.max(0,Math.min(i,list.length-1));show();window.scrollTo(0,0)}
  back.onclick=()=>go(at-1);next.onclick=()=>go(at+1)
  return {set(steps){list=steps;at=0;show()},redraw:show,get at(){return at}}
 }
 function choices(items,current,pick){
  return el('div',{className:'choices'},...items.map(([key,title,text])=>{
   const b=el('button',{},el('b',{textContent:title}),el('span',{textContent:text}))
   b.setAttribute('aria-pressed',key===current())
   b.onclick=()=>{
    for(const o of b.parentNode.children)o.setAttribute('aria-pressed',o===b)
    pick(key)
   }
   return b
  }))
 }
 function slider(label,unit,min,max,step,get,set){
  const range=el('input',{type:'range',min,max,step}),box=el('input',{type:'number',min,max,step})
  range.value=box.value=get()
  range.setAttribute('aria-label',label+' slider');box.setAttribute('aria-label',label+' in '+unit)
  range.oninput=()=>{box.value=range.value;set(Number(range.value))}
  box.onchange=()=>{const v=Math.max(min,Math.min(max,Number(box.value)||min));box.value=range.value=v;set(v)}
  return el('div',{className:'slide'},el('label',{textContent:label}),range,el('span',{},box,' '+unit))
 }
 const settings=(...kids)=>el('details',{className:'audit'},el('summary',{textContent:'More settings'}),...kids)

 // Shared Model Bench panel.
 let benchTimer
 function benchBox(send){
  const box=el('div',{className:'benchBox'}),button=el('button',{textContent:'Add to Model Bench'}),status=el('p')
  const note=el('small',{textContent:'Adds a new revision on this computer. Nothing goes online until you publish.'})
  const result=el('div')
  let mine=false
  async function check(){
   clearTimeout(benchTimer)
   if(!box.isConnected)return
   let s
   try{s=await(await fetch('/bench.json')).json()}
   catch{status.textContent='Lost contact with qwxrk lab. Retrying…';benchTimer=setTimeout(check,3000);return}
   button.disabled=s.running||!s.available
   if(!s.available){status.textContent='Model Bench was not found on this computer. Download the file instead.';return}
   if(!mine&&!s.running)return
   mine=true
   status.className=s.error?'attention':''
   status.textContent=s.error||(s.running?s.label+'… this can take a minute.':'')
   if(s.running){benchTimer=setTimeout(check,1500);return}
   result.replaceChildren()
   if(!s.id)return
   if(!s.error)status.textContent=s.live?'Live on Model Bench as '+s.id+'.':'Added as '+s.id+'. '+(s.shot?'Check the picture, then publish.':'No preview picture could be made.')
   if(s.shot)result.append(el('img',{src:'/bench.png?'+s.id,alt:'Model Bench view of '+s.id,className:'benchShot'}))
   result.append(el('p',{},el('small',{textContent:'Print files: '+s.files})))
   if(s.live){result.append(el('a',{href:s.live,target:'_blank',rel:'noopener',textContent:'Open Model Bench ↗'}));return}
   const publish=el('button',{className:'primary',textContent:'Publish to blueprint.qwxrk.com'})
   publish.onclick=async()=>{
    publish.disabled=true
    try{await post('/bench-publish',{})}catch(e){status.textContent=e.message;return}
    check()
   }
   result.append(publish,el('p',{},el('small',{textContent:'Anyone with the link can view it. This also puts any other unpublished builds online.'})))
  }
  button.onclick=async()=>{
   button.disabled=true;mine=true;result.replaceChildren();status.className='';status.textContent='Adding to Model Bench…'
   try{await send()}catch(e){status.textContent=e.message;status.className='attention';button.disabled=false;return}
   check()
  }
  box.append(button,note,status,result)
  setTimeout(check)
  return box
 }
 function recap(text){
  const b=el('button',{textContent:'Copy this recap'});b.onclick=()=>copy(b,text)
  return el('div',{className:'recap'},el('pre',{textContent:text}),b)
 }

 // Shape gallery ------------------------------------------------------------
 let gallery,shape,shapeFacts,size=80,onlyLiked=false,view3d,printer={nozzle:.4,bed:300}
 const panel=$('morphPanel'),time=$('morphTime'),play=$('morphPlay')
 let frame=null,discoveryView,batch,renderSurface,selected4
 function select4(i){
  const candidate=batch.results[i]
  selected4=candidate
  renderSurface=Discovery.surface(candidate.terms)
  $('explain4').textContent=batch.version===1?'Multiply each unit direction u by this radius.':'The surface is the outer boundary of overlapping lobes. Each tunnel passes all the way through the shape.'
  $('jumps4').replaceChildren()
  const side=batch.cells||batch.repeats
  const shown=side?Discovery.slice(candidate.terms,0).shown:0
  const unit=batch.cells?' cells':' tiles'
  $('window4').textContent=!side?'':BigInt(side)>BigInt(shown)?
   'Preview of the first '+shown+' x '+shown+unit+'. Counts cover the full '+side+' x '+side+' grid.':
   'Full grid of '+side+' x '+side+unit+'.'
  let start=0
  if(candidate.samples){
   const connected=candidate.samples.filter(s=>s.parts===1)
   const counts=[...new Set(connected.map(s=>s.holes))].sort((a,b)=>BigInt(a)>BigInt(b)?-1:1)
   function jump(label,samples){
    const best=samples.slice().sort((a,b)=>b.margin-a.margin)[0]
    if(!best)return
    $('jumps4').append(el('button',{textContent:label+' / '+best.time+' s',onclick:()=>{pauseMorph();showTime(best.time)}}))
    return best.time
   }
   for(const n of counts){
    const t=jump(n===1?'1 tunnel':BigInt(n).toLocaleString()+' tunnels',connected.filter(s=>s.holes===n))
    if(n===counts[0]&&batch.version>=3)start=t
   }
   jump('Split apart',candidate.samples.filter(s=>s.parts>1))
  }
  $('formula4').textContent=Discovery.formula(candidate.terms)
  Array.from($('picks4').children).forEach((b,j)=>b.setAttribute('aria-pressed',i===j))
  pauseMorph();showTime(start)
 }
 function discover(seed=crypto.getRandomValues(new Uint32Array(1))[0],version=5){
  if(version>=4&&!$('tiles4').reportValidity())return
  discoveryView??=viewer($('view4'))
  if(!discoveryView.surface){
   $('status4').textContent='Enable WebGL to view discoveries.'
   return
  }
  batch=Discovery.search(seed,version,$('tiles4').value)
  $('version4').value=version
  $('seed4').value=seed
  $('status4').textContent='Batch '+batch.seed+' / 64 searched. '+(version>=3?'Higher scores favor sustained periods with multiple tunnels in one piece, splits and closures.':version===2?'Higher scores favor clear, lasting splits, rings and filled centers.':'Scores combine change in relative diameters with variation across directions.')
  $('picks4').replaceChildren(...batch.results.map((r,i)=>el('button',{
   textContent:'Shape '+(i+1)+' / '+r.score.toFixed(3),onclick:()=>select4(i)
  })))
  select4(0)
 }
 $('version4').onchange=()=>{
  const version=Number($('version4').value)
  $('tileControls4').hidden=version<4
  $('unit4').textContent=version===5?'Cells per axis':'Tiles per axis'
  $('method4').textContent=version===5?'Grow the shape without copying a tile. Gaps vary in a nonperiodic order along both axes.':version===4?'Repeat a moving grid in both directions.':'Replay or search with an earlier shape family.'
 }
 $('grow4').onclick=()=>{
  if(!$('tiles4').reportValidity())return
  $('tiles4').value=String(2n*BigInt($('tiles4').value))
  discover(batch?.seed,Number($('version4').value))
 }
 $('discover4').onclick=()=>discover(undefined,Number($('version4').value))
 $('replay4').onsubmit=e=>{e.preventDefault();discover($('seed4').valueAsNumber,Number($('version4').value))}
 $('save4').onclick=()=>{
  if(batch)save(new Blob([JSON.stringify(batch,null,2)],{type:'application/json'}),'discovery-'+batch.seed+(batch.cells?'-'+batch.cells.slice(0,32)+'cells':batch.repeats?'-'+batch.repeats.slice(0,32)+'tiles':'')+'.json')
 }
 function showTime(t){
  time.value=t
  $('morphReadout').textContent=t.toFixed(2)+' s'
  if(renderSurface)discoveryView.surface(renderSurface(t))
  let label=''
  if(selected4?.samples){
   const {parts,holes}=Discovery.slice(selected4.terms,t)
   label=parts+(parts===1?' piece':' pieces')+' / '+(holes===1?'1 tunnel':BigInt(holes).toLocaleString()+' tunnels')
  }
  if($('state4').textContent!==label)$('state4').textContent=label
 }
 function pauseMorph(){
  cancelAnimationFrame(frame)
  frame=null
  play.textContent='Play'
 }
 function resetMorph(){pauseMorph();showTime(0)}
 play.onclick=()=>{
  if(!renderSurface)return
  if(frame!==null)return pauseMorph()
  const start=performance.now()-1000*time.valueAsNumber
  function tick(now){
   showTime(Math.max(0,now-start)/1000%8)
   frame=requestAnimationFrame(tick)
  }
  play.textContent='Pause'
  frame=requestAnimationFrame(tick)
 }
 time.oninput=()=>{pauseMorph();showTime(time.valueAsNumber)}
 $('morphReset').onclick=resetMorph
 panel.ontoggle=()=>{if(!panel.open)pauseMorph();else if(!batch)discover()}
 document.addEventListener('visibilitychange',()=>{if(document.hidden)pauseMorph()})
 new MutationObserver(()=>{if($('galleryPage').hidden)pauseMorph()})
  .observe($('galleryPage'),{attributes:true,attributeFilter:['hidden']})
 const flow=wizard($('galleryFlow'))
 const things=[[24,'a coin'],[43,'a golf ball'],[67,'a tennis ball'],[95,'a coffee mug'],[130,'a grapefruit'],[180,'a dinner fork'],[230,'a soccer ball'],[300,'a sheet of paper']]
 const like=r=>gallery.favorites.some(f=>f[0]===r.seed&&f[1]===r.index)
 const at=r=>'/shape/'+r.seed+'/'+r.index+'/'
 function verdicts(){
  const wall=shapeFacts.wall*size,thin=2*printer.nozzle,safe=3*printer.nozzle,least=Math.ceil(thin/shapeFacts.wall)
  return [
   size<=printer.bed?[true,'Fits the printer','Longest side '+size+' mm. Your limit is '+printer.bed+' mm.']:[false,'Too big for the printer','Keep the longest side to '+printer.bed+' mm.'],
   wall>=safe?[true,'Walls are thick enough','Thinnest areas are about '+wall.toFixed(1)+' mm.']:
    wall>=thin?[null,'Walls are thin','About '+wall.toFixed(1)+' mm. It should print but may be fragile.']:[false,'Walls are too thin','About '+wall.toFixed(1)+' mm. Make it at least '+least+' mm.'],
   [true,'One closed solid','The surface has no gaps or loose pieces.'],
   shapeFacts.overhang<.02?[true,'Few or no supports','Already turned to its best side.']:[null,'Needs supports','About '+pct(shapeFacts.overhang)+' of the surface overhangs steeply, even on its best side. Turn supports on in the slicer.']]
 }
 const overall=c=>c.some(v=>v[0]===false)?['Change the size first','bad']:c.some(v=>v[0]===null)?['Ready to print, with a note','ok']:['Ready to print','good']
 const checkList=c=>el('ul',{className:'checks'},...c.map(([ok,title,text])=>el('li',{className:ok===false?'bad':ok===null?'ok':'good'},el('b',{textContent:(ok===false?'✕ ':ok===null?'! ':'✓ ')+title}),el('span',{textContent:text}))))
 function live(){
  $('shapeName').textContent='Shape '+(gallery.shapes.indexOf(shape)+1)+' of '+gallery.shapes.length+' / '+shape.family+' / v'+shape.version
  if(!shapeFacts){$('shapeFacts').textContent='Measuring this shape…';$('shapeVerdict').textContent='';return}
  const e=shapeFacts.extents.map(v=>(v*size).toFixed(0)),v=overall(verdicts())
  $('shapeFacts').textContent=e.join(' × ')+' mm · '+shape.handles+' holes through it · up to '+(shapeFacts.volume*size**3/1000).toFixed(0)+' cm³ of plastic if solid'
  $('shapeVerdict').textContent=v[0];$('shapeVerdict').className='verdict '+v[1]
 }
 async function choose(r){
  shape=r;shapeFacts=null;live()
  view3d??=viewer($('shapeView'));view3d.clear()
  try{
   const [f,s]=await Promise.all([fetch(at(r)+'json'),fetch(at(r)+'80.stl')])
   if(!f.ok||!s.ok)throw Error()
   const data=await f.json(),mesh=await s.arrayBuffer()
   if(shape!==r)return
   shapeFacts=data;view3d.load(mesh);live()
   if(flow.at>1)flow.redraw()
  }catch(e){console.error(e);if(shape===r)$('shapeFacts').textContent='This shape could not be loaded. Pick another or try again.'}
 }
 function pickStep(){
  const filter=el('button'),label=()=>filter.textContent=onlyLiked?'Show all':'Show favorites ('+gallery.favorites.length+')'
  label()
  filter.onclick=()=>{onlyLiked=!onlyLiked;flow.redraw()}
  const rows=gallery.shapes.filter(r=>!onlyLiked||like(r)),grid=el('div',{className:'shapeGrid'})
  for(const r of rows){
   const b=el('button',{className:'pick'},el('img',{loading:'lazy',src:at(r)+'png',alt:''})),star=el('button',{className:'star'})
   const place=gallery.shapes.indexOf(r)+1
   b.append(el('small',{textContent:r.version===2?r.family:'Legacy'}))
   b.setAttribute('aria-label','Choose shape '+place);b.setAttribute('aria-pressed',r===shape)
   b.onclick=()=>{for(const o of grid.querySelectorAll('.pick'))o.setAttribute('aria-pressed',o===b);choose(r)}
   const mark=()=>{star.textContent=like(r)?'★':'☆';star.setAttribute('aria-pressed',like(r));star.setAttribute('aria-label','Favorite shape '+place)}
   star.onclick=async()=>{
    const on=!like(r)
    try{await post('/favorite',{seed:r.seed,index:r.index,on})}catch(e){$('galleryNote').textContent=e.message;return}
    gallery.favorites=gallery.favorites.filter(f=>f[0]!==r.seed||f[1]!==r.index)
    if(on)gallery.favorites.push([r.seed,r.index])
    mark();label()
   }
   mark();grid.append(el('div',{className:'tile'},b,star))
  }
  return [el('div',{className:'row'},el('small',{textContent:'Most unusual first. Tap a star to keep one for later.'}),filter),rows.length?grid:el('p',{textContent:'No favorites yet. Tap the star on any shape.'})]
 }
 function sizeStep(){
  const near=el('p')
  const say=()=>{near.textContent='Roughly as big as '+things.reduce((a,b)=>Math.abs(b[0]-size)<Math.abs(a[0]-size)?b:a)[1]+'.'}
  say()
  return [slider('Longest side','mm',20,300,1,()=>size,v=>{size=v;say();live()}),near]
 }
 function printStep(){
  if(!shapeFacts)return el('p',{textContent:'Measuring this shape…'})
  const box=el('div',{className:'stepBody'}),draw=()=>{
   box.replaceChildren(checkList(verdicts()))
   const least=Math.max(20,Math.ceil(2*printer.nozzle/shapeFacts.wall)),goal=size>printer.bed?printer.bed:size<least?least:0
   if(goal){const b=el('button',{textContent:'Make it '+goal+' mm'});b.onclick=()=>{size=goal;live();draw()};box.append(b)}
  }
  draw()
  return [box,settings(slider('Nozzle width','mm',.2,1,.1,()=>printer.nozzle,v=>{printer.nozzle=v;live();draw()}),slider('Largest part','mm',100,300,10,()=>printer.bed,v=>{printer.bed=v;live();draw()}))]
 }
 function sendStep(){
  if(!shapeFacts)return el('p',{textContent:'Measuring this shape…'})
  const id=(shape.seed-20700000000000)+'-'+shape.index
  return [recap('qwxrk lab shape '+id+'\nSize: '+shapeFacts.extents.map(v=>(v*size).toFixed(0)).join(' × ')+' mm\nThinnest walls: about '+(shapeFacts.wall*size).toFixed(1)+' mm\nSupports: '+(shapeFacts.overhang<.02?'probably not needed':'on')+'\nResult: '+overall(verdicts())[0]),
   el('a',{textContent:'Download print file (STL)',href:at(shape)+size+'.stl',download:'field-shape-'+id+'-'+size+'mm.stl'}),
   benchBox(()=>post('/shape-bench',{seed:shape.seed,index:shape.index,size}))]
 }
 async function openGallery(){
  try{
   const r=await fetch('/gallery.json')
   if(!r.ok)throw Error()
   const fresh=await r.json(),first=!gallery?.shapes.length
   // Keep the same objects so the current choice stays selected as new shapes arrive.
   if(!first){
    fresh.shapes=fresh.shapes.map(s=>gallery.shapes.find(o=>o.seed===s.seed&&o.index===s.index)||s)
    if(!fresh.shapes.includes(shape))fresh.shapes.push(shape)
   }
   gallery=fresh
   $('galleryNote').textContent=gallery.shapes.length?num(gallery.current)+' v2 passes under the expanded checks. '+num(gallery.total-gallery.current)+' legacy passes used the earlier screen. Similar results are grouped within each version. Novelty is unconfirmed.':'No shapes have passed yet. Leave the Shape search running and come back.'
   $('galleryWork').hidden=!gallery.shapes.length
   if(!gallery.shapes.length)return
   if(!first){live();if(!flow.at)flow.redraw();return}
   choose(gallery.shapes[0])
   flow.set([
    {name:'Pick',question:'Which shape do you like?',why:'The first one is already chosen, so you can try the next steps right away.',body:pickStep},
    {name:'Size',question:'How big should it be?',why:'Size sets how thick the walls are, how long it takes and how much plastic it uses.',body:sizeStep},
    {name:'Check',question:'Will it print?',why:'These are estimates from the shape. Your slicer has the final word.',body:printStep},
    {name:'Send',question:'Where should it go?',why:'Download the file to print now, or add it to Model Bench to turn it around and keep notes.',body:sendStep}])
  }catch(e){console.error(e);$('galleryNote').textContent='The gallery could not load. Open this page again to retry.'}
 }

 // Design goals ---------------------------------------------------------------
 const sounds={hum:[100,200,'Low hum','Fans, fridges and mains buzz'],voice:[250,500,'Voices','The deeper part of speech'],bright:[600,1200,'Bright echo','Claps, clatter and room ring']}
 const goal={kind:'panel',sound:'hum',low:100,high:200,depth:80,width:60,length:60,height:30,grams:80,rise:40,material:'aluminum'}
 let answer,goalTimer,goalView,ticket=0
 const plan=wizard($('goalFlow'))
 const request=()=>goal.kind==='panel'?{kind:'panel',low:goal.low,high:goal.high,depth:goal.depth}:
  {kind:'sink',width:goal.width,length:goal.length,height:goal.height,grams:goal.grams,rise:goal.rise,material:goal.material}
 function chart(r){
  const canvas=$('goalChart'),c=canvas.getContext('2d'),W=canvas.width=900,H=canvas.height=340
  const xs=r.curve.map(p=>p[0]),x0=Math.min(...xs),x1=Math.max(...xs),panel=r.kind==='panel',top=panel?1:Math.max(...r.curve.map(p=>p[1]))*1.15
  const X=v=>90+(v-x0)/(x1-x0||1)*780,Y=v=>270-v/top*245
  c.clearRect(0,0,W,H);c.font='24px system-ui'
  if(panel){c.fillStyle='#f3745f22';c.fillRect(X(r.band[0]),25,X(r.band[1])-X(r.band[0]),245)}
  const raw=(x1-x0)/5,power=10**Math.floor(Math.log10(raw)),step=Math.max(1,[1,2,5,10].find(k=>k*power>=raw)*power)
  for(let x=Math.ceil(x0/step)*step;x<=x1;x+=step){c.fillStyle='#afb4b2';c.textAlign='center';c.fillText(x,X(x),300)}
  for(let i=0;i<=4;i++){
   const v=top*i/4
   c.fillStyle='#384144';c.fillRect(90,Y(v),780,1)
   c.fillStyle='#afb4b2';c.textAlign='right';c.fillText(panel?pct(v):v.toFixed(1)+' W',80,Y(v)+8)
  }
  c.textAlign='center';c.beginPath();r.curve.forEach(p=>c.lineTo(X(p[0]),Y(p[1])));c.lineWidth=4;c.strokeStyle='#6bdaca';c.stroke()
  const best=!panel&&r.curve.find(p=>p[0]===r.fins)
  if(best){c.beginPath();c.arc(X(best[0]),Y(best[1]),9,0,7);c.fillStyle='#ffd48b';c.fill()}
  c.fillStyle='#afb4b2';c.fillText(panel?'Pitch in Hz. Shaded: the range you chose':'Number of fins. Gold: the best choice',480,333)
  canvas.setAttribute('aria-label',panel?'Predicted share of sound absorbed at each pitch':'Predicted watts for each number of fins')
 }
 async function stl(part){
  const r=await fetch('/goal.stl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({goal:request(),part})})
  if(!r.ok||r.headers.get('Content-Type')!=='model/stl')throw Error('The print file could not be made')
  return r
 }
 async function solve(){
  const mine=++ticket
  $('goalScore').classList.add('stale')
  try{
   const r=await post('/goal',request())
   if(mine!==ticket)return
   answer=r;$('goalFacts').className=''
   if(r.kind==='panel'){
    $('goalScore').textContent=pct(r.score)+' absorbed'
    $('goalFacts').textContent='Average from '+r.band[0]+' to '+r.band[1]+' Hz. '+(r.score-r.baseline>.005?'The best tile with '+r.baselineText+' reaches '+pct(r.baseline)+'.':'Mixing hole sizes does not help here.')
    $('goalHint').textContent=r.score<.4?'That is modest. A deeper tile or a narrower pitch range absorbs more.':''
   }else{
    $('goalScore').textContent=r.score.toFixed(1)+' watts removed'
    $('goalFacts').textContent=r.fins+' fins, '+r.thickness+' mm thick, '+r.gap+' mm apart, '+r.height+' mm tall. '+r.grams.toFixed(0)+' g. A flat plate the same size removes '+r.baseline.toFixed(1)+' watts.'
    $('goalHint').textContent=r.height<goal.height-1?'It stops short of your height limit because taller fins would use too much material.':goal.grams-r.grams>.1*goal.grams?'It does not need all the material you allowed.':''
   }
   $('goalChart').hidden=false
   chart(r)
   if(plan.at>=3)plan.redraw()
   const mesh=await(await stl(r.kind==='panel'?'tile':'sink')).arrayBuffer()
   if(mine===ticket){goalView??=viewer($('goalView'));goalView.load(mesh)}
  }catch(e){
   if(mine!==ticket)return
   answer=null;$('goalScore').textContent='No design yet';$('goalFacts').textContent=e.message;$('goalFacts').className='attention';$('goalHint').textContent='';$('goalChart').hidden=true;goalView?.clear()
   if(plan.at>=3)plan.redraw()
  }finally{if(mine===ticket)$('goalScore').classList.remove('stale')}
 }
 const change=(k,v)=>{goal[k]=v;$('goalScore').classList.add('stale');clearTimeout(goalTimer);goalTimer=setTimeout(solve,250)}
 function makeStep(){
  if(!answer)return el('p',{textContent:'Go back and change an answer so there is a design to make.'})
  const r=answer,panel=r.kind==='panel'
  const text=panel?'Sound tile, 100 × 100 × '+r.depth+' mm\nTarget: '+r.band.join(' to ')+' Hz\nPredicted: '+pct(r.score)+' absorbed on average\nHoles: '+r.holes.map((h,i)=>h+' mm wide and '+r.necks[i]+' mm long').join('; ')+'\nIf the holes print 0.2 mm narrow: '+pct(r.narrow)+'\nNext: print both parts, glue the back airtight, then measure it':
   'Heat sink, '+r.width+' × '+r.length+' × '+r.height+' mm, '+r.material.toLowerCase()+'\nPredicted: '+r.score.toFixed(1)+' watts at '+r.rise+' °C above the room, in still air\nFins: '+r.fins+', each '+r.thickness+' mm thick with '+r.gap+' mm gaps\nMaterial: '+r.grams.toFixed(0)+' g\nMount it with the fins running up and down'
  const buttons=(panel?[['tile','Front tile'],['lid','Back plate']]:[['sink','Heat sink']]).map(([id,label])=>{
   const b=el('button',{textContent:'Download '+label.toLowerCase()+' (STL)'})
   b.onclick=async()=>{try{save(await(await stl(id)).blob(),'qwxrk-lab-'+id+'.stl')}catch(e){b.textContent=e.message}}
   return b
  })
  return [recap(text),el('div',{className:'row left'},...buttons),
   el('p',{textContent:panel?'This is one 100 mm tile. Print more to cover a wall. The prediction is for sound arriving straight on.':r.material==='Printed plastic'?'Plastic carries heat poorly. Check that yours can take the temperature.':'Metal needs machining or a metal print service. This file works for quotes.'}),
   benchBox(()=>post('/goal-bench',request()))]
 }
 function measureStep(){
  if(!answer||answer.kind!=='panel')return el('p',{textContent:'Go back and choose a sound tile first.'})
  const r=answer,inputs=r.holes.map((h,i)=>{
   const n=el('input',{type:'number',min:20,max:20000,placeholder:'Hz'}),out=el('small')
   n.setAttribute('aria-label','Measured pitch for the '+h+' mm hole')
   n.oninput=()=>{const v=Number(n.value);out.textContent=v&&r.peaks[i]?(v>r.peaks[i]?'+':'')+(100*(v/r.peaks[i]-1)).toFixed(0)+'% from predicted':''}
   return [n,el('div',{className:'measure'},el('span',{textContent:h+' mm hole, '+r.necks[i]+' mm long. Predicted '+(r.peaks[i]?r.peaks[i]+' Hz':'above 4000 Hz')}),n,out)]
  })
  const button=el('button',{className:'primary',textContent:'Save measurement'}),status=el('p'),past=el('div')
  async function history(){
   const rows=await(await fetch('/measurements.json')).json()
   past.replaceChildren(...rows.slice(0,5).map(m=>{
    const errors=m.readings.map((v,i)=>v&&m.goal.peaks[i]?100*Math.abs(v/m.goal.peaks[i]-1):null).filter(v=>v!==null)
    const mean=errors.length?errors.reduce((a,b)=>a+b,0)/errors.length:null
    return el('p',{textContent:new Date(m.created*1000).toLocaleDateString()+' · '+m.goal.band.join('–')+' Hz tile'+(mean===null?'':' · average miss '+mean.toFixed(0)+'%. '+(mean<=10?'The model holds up well here.':mean<=25?'Close. Check hole sizes and glue seams.':'Far off. Look for an air leak before trusting the model.'))})
   }))
  }
  button.onclick=async()=>{
   try{await post('/measure',{goal:request(),readings:inputs.map(v=>v[0].value)});status.className='';status.textContent='Saved. That is a real-world check of the model.';history()}
   catch(e){status.className='attention';status.textContent=e.message}
  }
  history().catch(()=>{})
  return [el('ol',{className:'howto'},...['Glue the back plate on and let it dry.','Open a sound analyzer app and hold the microphone right at one hole. Cover the other three.','Play a slowly rising tone from a small speaker nearby. Note the pitch where the sound at the hole gets loudest.'].map(t=>el('li',{textContent:t}))),...inputs.map(v=>v[1]),button,status,past]
 }
 function steps(){
  const first={name:'Goal',question:'What do you want to make?',why:'Each one uses real sizes and materials, so the answer is a part you can print or order.',
   body:()=>choices([['panel','A quieter room','A printed tile that soaks up one range of sound'],['sink','A cooler part','A heat sink with the best fins for your space']],()=>goal.kind,k=>{goal.kind=k;answer=null;steps();solve()})}
  const last={name:'Make',question:'Ready to make it?',why:'The numbers are predictions. Making one and testing it is how you find out.',body:makeStep}
  plan.set(goal.kind==='panel'?[first,
   {name:'Sound',question:'What sound bothers you?',why:'A tile only works well over a narrow range, so aim it at the sound you notice.',body:()=>{
    const custom=el('div'),draw=()=>custom.replaceChildren(slider('Lowest pitch','Hz',80,3000,10,()=>goal.low,v=>change('low',v)),slider('Highest pitch','Hz',100,4000,10,()=>goal.high,v=>change('high',v)))
    draw()
    return [choices(Object.entries(sounds).map(([k,v])=>[k,v[2],v[3]+'. '+v[0]+' to '+v[1]+' Hz']),()=>goal.sound,k=>{goal.sound=k;goal.low=sounds[k][0];change('high',sounds[k][1]);draw()}),settings(custom)]}},
   {name:'Depth',question:'How deep can the tile be?',why:'Low sounds need depth. Watch the result as you move this.',body:()=>slider('Depth','mm',15,150,1,()=>goal.depth,v=>change('depth',v))},
   last,{name:'Measure',question:'Did it match?',why:'Comparing a real tile with the prediction tells you how far to trust the next one.',body:measureStep}]:[first,
   {name:'Space',question:'How much space do you have?',why:'More area helps, but fins packed too tightly trap warm air.',body:()=>[slider('Width across the fins','mm',20,300,1,()=>goal.width,v=>change('width',v)),slider('Length along the fins','mm',20,300,1,()=>goal.length,v=>change('length',v)),slider('Total height','mm',8,150,1,()=>goal.height,v=>change('height',v))]},
   {name:'Material',question:'What is it made of, and how much can you use?',why:'Metal carries heat to the fin tips. Plastic mostly does not.',body:()=>[choices([['aluminum','Aluminum','Light and good at moving heat'],['copper','Copper','Best at moving heat, but heavy'],['plastic','Printed plastic','Easy to make, poor at moving heat']],()=>goal.material,k=>change('material',k)),
    slider('Most material','g',5,2000,5,()=>goal.grams,v=>change('grams',v)),settings(slider('Degrees above the room','°C',5,120,1,()=>goal.rise,v=>change('rise',v)))]},last])
 }
 steps()
 let solved=false
 for(const id of ['gallery','goals'])$(id).onclick=()=>{
  tab=id;render()
  if(id==='gallery')openGallery()
  else if(!solved){solved=true;solve()}
 }
 if(pages[location.hash.slice(1)])$(location.hash.slice(1)).click()
})()
