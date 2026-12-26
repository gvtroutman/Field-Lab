const Discovery=(()=>{
 const tau=2*Math.PI
 const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
 const round=x=>Math.round(x*1000)/1000
 const direction=(z,a)=>[Math.sqrt(1-z*z)*Math.cos(a),Math.sqrt(1-z*z)*Math.sin(a),z]
 const probes=Array.from({length:96},(_,i)=>direction((i+.5)/96,i*2.39996323))
 const weights=(terms,t)=>terms.map(({a,h,p})=>a*Math.cos(tau*h*(t%8)/8+p))
 function radius(basis,w){
  let r=.55
  for(let i=0;i<w.length;i++)r+=basis[i]*w[i]
  return r
 }
 function legacyFormula(terms){
  return 'r(u,t) = 0.55'+terms.map(({a,k,h,p})=>
   ' + '+a+' cos(('+k.join(', ')+') dot u) cos(2*pi*'+h+'*t/8 + '+p+')').join('')
 }
 // Even spatial modes make each diameter twice its radius.
 function evaluate(terms){
  const basis=probes.map(u=>terms.map(({k})=>Math.cos(dot(k,u))))
  const trajectory=[]
  let detail=0
  for(let j=0;j<16;j++){
   const w=weights(terms,j/2),r=basis.map(b=>radius(b,w))
   const mean=r.reduce((s,x)=>s+x,0)/r.length
   for(const x of r){
    const deviation=x/mean-1
    detail+=deviation**2
    trajectory.push(deviation)
   }
  }
  let change=0
  for(let i=0;i<trajectory.length;i++){
   change+=(trajectory[i]-trajectory[(i+probes.length)%trajectory.length])**2
  }
  const motion=Math.sqrt(change/trajectory.length),contrast=Math.sqrt(detail/trajectory.length)
  return {terms,trajectory,motion,contrast,score:motion+.5*contrast}
 }
 function distance(a,b){
  let sum=0
  for(let i=0;i<a.length;i++)sum+=(a[i]-b[i])**2
  return Math.sqrt(sum/a.length)
 }
 function legacySearch(seed){
  let state=seed
  const random=()=>((state=(Math.imul(1664525,state)+1013904223)>>>0)/4294967296)
  const ranked=Array.from({length:64},()=>evaluate(Array.from({length:5},(_,i)=>{
   const f=3+random()*6
   return {a:round(.055+.034*random()),k:direction(2*random()-1,tau*random()).map(x=>round(x*f)),
    h:i===0?1:Math.floor(random()*4),p:round(random()*tau)}
  }))).sort((a,b)=>b.score-a.score)
  const results=[]
  while(results.length<3){
   // Reward separation from previously selected space-time samples.
   const merit=c=>c.score+.4*Math.min(1,...results.map(r=>distance(c.trajectory,r.trajectory)))
   const best=ranked.reduce((a,b)=>merit(a)>=merit(b)?a:b)
   results.push(best)
   ranked.splice(ranked.indexOf(best),1)
  }
  return {seed,version:1,periodSeconds:8,results:results.map(({trajectory,...r})=>({...r,equation:legacyFormula(r.terms)}))}
 }
 // Cache spatial modes and derivatives. Only the temporal weights vary per frame.
 function legacySurface(terms){
  const rows=48,cols=96,vertices=[],indices=[]
  for(let j=0;j<=rows;j++)for(let i=0;i<cols;i++){
   const u=direction(Math.cos(Math.PI*j/rows),tau*i/cols)
   const basis=terms.map(({k})=>Math.cos(dot(k,u)))
   const gradients=terms.map(({k})=>{
    const d=dot(k,u)
    return k.map((x,l)=>-Math.sin(d)*(x-d*u[l]))
   })
   vertices.push({u,basis,gradients,v:new Float32Array(6)})
   const a=j*cols+i,b=j*cols+(i+1)%cols
   if(j<rows) {
    if(j>0)indices.push(a,a+cols,b)
    if(j<rows-1)indices.push(b,a+cols,b+cols)
   }
  }
  const out=new Float32Array(indices.length*6)
  return t=>{
   const w=weights(terms,t)
   for(const {u,basis,gradients,v} of vertices){
    const r=radius(basis,w)
    for(let l=0;l<3;l++){
     v[l]=r*u[l]
     let n=v[l]
     for(let i=0;i<w.length;i++)n-=w[i]*gradients[i][l]
     v[l+3]=n
    }
    const length=Math.hypot(v[3],v[4],v[5])
    for(let l=3;l<6;l++)v[l]/=length
   }
   for(let i=0;i<indices.length;i++)out.set(vertices[indices[i]].v,i*6)
   return out
  }
 }
 // A rectangular lattice with independently breathing row and column gaps.
 // In the unwarped plane the nearest center is always a corner of the
 // enclosing cell. A broken edge leads to an open strip across the lattice.
 // Four joined edges enclose a tunnel until the disks cover the midpoint.
 // Generalized Thue-Morse sequence: base-k digit sum modulo k.
 // Every aligned block of k is a permutation. Only the tail needs inspection.
 function gapOrder(length,k){
  const radix=BigInt(k)
  function index(n){
   let sum=0
   while(n){sum+=Number(n%radix);n/=radix}
   return sum%k
  }
  const counts=Array(k).fill(length/radix)
  for(let i=length-length%radix;i<length;i++)counts[index(i)]++
  const order=Array.from({length:Number(length<12n?length:12n)},(_,i)=>index(BigInt(i)))
  return {counts,order}
 }
 function latticeSlice(q,w,r){
  const spacing=q.base+q.swing*Math.cos(w+q.phase)
  const gaps=phases=>phases.map(p=>spacing+q.variation*Math.sin(2*w+p))
  const dx=gaps(q.x),dy=gaps(q.y)
  function positions(steps){
   const values=[-steps.reduce((a,b)=>a+b,0)/2]
   for(const step of steps)values.push(values[values.length-1]+step)
   return values
  }
  const repeats=BigInt(q.repeats??1)
  const shown=q.cells?Math.min(12,Number(q.cells)):Math.min(Number(repeats),Math.floor(12/Math.max(dx.length,dy.length)))
  function axis(steps){
   if(q.cells){
    const {counts,order}=gapOrder(BigInt(q.cells),steps.length)
    return {counts,coords:positions(order.map(i=>steps[i]))}
   }
   return {counts:steps.map(()=>repeats),coords:positions(Array(shown).fill(steps).flat())}
  }
  const X=axis(dx),Y=axis(dy)
  const centers=X.coords.flatMap(x=>Y.coords.map(y=>[x,y]))
  const groups=(steps,counts)=>steps.reduce((n,d,i)=>d>2*r?n+counts[i]:n,1n)
  let holes=0n,margin=Infinity
  for(const [i,a] of dx.entries())for(const [j,b] of dy.entries()){
   if(!X.counts[i]||!Y.counts[j])continue
   const end=Math.hypot(a,b)/2
   if(Math.max(a,b)<=2*r&&r<end)holes+=X.counts[i]*Y.counts[j]
   margin=Math.min(margin,Math.abs(a/2-r),Math.abs(b/2-r),Math.abs(end-r))
  }
  const exact=n=>n<=BigInt(Number.MAX_SAFE_INTEGER)?Number(n):String(n)
  return {w,r,centers,parts:exact(groups(dx,X.counts)*groups(dy,Y.counts)),
   holes:exact(holes),margin,shown,
   // The equation starts at X=0. Center the visible window after warping.
   xOrigin:q.repeats||q.cells?X.coords[0]:0,yOrigin:q.cells?Y.coords[0]:0}
 }
 // A ring of equal balls in coordinates (x,y,(z-b*sin(5*x+w))/stretch).
 // The vertical warp is invertible, so it preserves connectivity and tunnels.
 function slice(q,t){
  const w=tau*(t%8)/8
  const R=q.base+q.swing*Math.cos(w+q.phase)
  const r=q.radius+q.pulse*Math.sin(2*w+q.phase)
  if(q.x)return latticeSlice(q,w,r)
  const angles=q.offsets.map((offset,i)=>tau*(i+offset*Math.sin(w+i))/q.offsets.length)
  const centers=angles.map(a=>[R*Math.cos(a),R*Math.sin(a)])
  // Projecting vertically onto the central plane retracts the union to disks.
  // For r<R each disk covers an angular interval on the circle of radius
  // sqrt(R^2-r^2). Count uncovered gaps. All gaps are < pi by construction.
  let gaps=0,margin=Math.abs(R-r)
  for(let i=0;i<angles.length;i++){
   const gap=(angles[i+1]??angles[0]+tau)-angles[i]
   const clearance=R*Math.sin(gap/2)-r
   if(clearance>0)gaps++
   margin=Math.min(margin,Math.abs(clearance))
  }
  return {w,R,r,centers,parts:Math.max(1,gaps),holes:Number(!gaps&&r<R),margin}
 }
 function analyze(q){
  const samples=Array.from({length:16},(_,i)=>{
   const {parts,holes,margin}=slice(q,i/2)
   return {time:i/2,parts,holes,margin}
  })
  const events=[]
  for(let i=0;i<samples.length;i++){
   const a=samples[(i+15)%16],b=samples[i]
   if(a.parts!==b.parts)events.push({time:b.time,type:BigInt(b.parts)>BigInt(a.parts)?'Split':'Merge'})
   if(a.holes!==b.holes)events.push({time:b.time,type:BigInt(b.holes)>BigInt(a.holes)?'Hole opens':'Hole closes'})
  }
  // Reward sustained, clearly separated states over near-tangent contacts.
  const separated=samples.filter(s=>s.parts>1&&s.margin>.01).length
  const open=samples.filter(s=>(q.x?s.parts===1&&s.holes>=2:s.holes)&&s.margin>.01).length
  const filled=samples.filter(s=>!s.holes&&s.parts===1&&s.margin>.01).length
  const score=Math.min(separated,open,filled)+.1*(separated+open+filled)+.05*events.length
  return {terms:q,score:round(score),samples,events,equation:formula(q)}
 }
 function search(seed,version=5,repeats=version===5?'7':'2'){
  if(version>=4&&!/^[1-9][0-9]*$/.test(String(repeats)))throw RangeError('Enter a positive whole number.')

  if(version===1)return legacySearch(seed)
  let state=seed
  const rand=()=>((state=(Math.imul(1664525,state)+1013904223)>>>0)/4294967296)
  const ranked=Array.from({length:64},(_,i)=>{
   if(version>=3){
    const [cols,rows]=[[3,2],[4,2],[3,3],[4,3]][i%4]
    const phases=n=>Array.from({length:n-1},()=>round(tau*rand()))
    return analyze({
     ...(version===5?{cells:String(repeats)}:version===4?{repeats:String(repeats)}:{}),
     base:round(.32+.02*rand()),swing:round(.1+.018*rand()),
     radius:round(.187+.01*rand()),pulse:round(.003+.006*rand()),
     phase:round(tau*rand()),stretch:round(.65+.45*rand()),bend:round(.04+.1*rand()),
     variation:round(.012+.028*rand()),x:phases(version===5?cols+2:cols),y:phases(version===5?rows+2:rows)
    })
   }
   const n=4+i%5
   return analyze({
    base:round(.36+.08*rand()),swing:round(.12+.11*rand()),
    radius:round(.185+.105*rand()),pulse:round(.012+.038*rand()),
    phase:round(tau*rand()),stretch:round(.65+.6*rand()),bend:round(.05+.12*rand()),
    offsets:Array.from({length:n},()=>round(.44*rand()-.22))
   })
  }).sort((a,b)=>b.score-a.score)
  const results=[]
  const size=q=>q.x?(q.x.length+1)*(q.y.length+1):q.offsets.length
  for(const candidate of ranked){
   if(results.some(r=>size(r.terms)===size(candidate.terms)))continue
   results.push(candidate)
   if(results.length===3)break
  }
  return {version,seed,periodSeconds:8,results,...(version===5?{cells:String(repeats)}:version===4?{repeats:String(repeats)}:{})}
 }
 function formula(q){
  if(Array.isArray(q))return legacyFormula(q)
  if(q.x)return [
   'min_ij [(x-X_i)^2 + (y-Y_j)^2 + ((z-'+q.bend+' H)/'+q.stretch+')^2] - r^2 = 0',
   q.cells?'H = sin(5x+w) + 0.5 sin(sqrt(2)x+3y+w) + 0.3 cos(sqrt(3)y-w)':'H = sin(5x+w)',
   'w = 2*pi*t/8',
   'r = '+q.radius+' + '+q.pulse+' sin(2w+'+q.phase+')',
   q.cells?'Start X and Y at zero with '+q.cells+' gaps per axis. For gap i starting at 0, use phase index (sum of base-k digits of i) mod k, where k is the phase list length for that axis. Each gap is':
   q.repeats?'Start X and Y at zero. Repeat each phase list '+q.repeats+' times, sharing endpoints. Each successive gap is':
   'For X and Y, center the first and last coordinates around zero. Each successive gap is',
   q.base+' + '+q.swing+' cos(w+'+q.phase+') + '+q.variation+' sin(2w+p)',
   'X phases p = ['+q.x.join(', ')+']',
   'Y phases p = ['+q.y.join(', ')+']'
  ].join('\n')
  return [
   'min_i [(x-R cos(a_i))^2 + (y-R sin(a_i))^2 + ((z-'+q.bend+' sin(5x+w))/'+q.stretch+')^2] - r^2 = 0',
   'w = 2*pi*t/8',
   'R = '+q.base+' + '+q.swing+' cos(w+'+q.phase+')',
   'r = '+q.radius+' + '+q.pulse+' sin(2w+'+q.phase+')',
   'a_i = 2*pi*(i + d_i sin(w+i))/'+q.offsets.length,
   'd = ['+q.offsets.join(', ')+'], i starts at 0'
  ].join('\n')
 }
 function surface(q){
  if(Array.isArray(q))return legacySurface(q)
  // Depth testing opaque lobes gives the exterior of their union without
  // voxelizing thin gaps. Interior triangles are only for this preview.
  const initial=slice(q,0)
  const span=q.cells?initial.shown*Math.SQRT2:q.repeats?initial.shown*Math.hypot(q.x.length,q.y.length):0
  const scale=span ? .94/(.5*span*(q.base+q.swing+q.variation)+q.radius+q.pulse+q.bend):1
  const rows=span?Math.max(9,Math.floor(24/Math.sqrt(initial.shown))):24
  const cols=2*rows,units=[],indices=[]
  for(let j=0;j<=rows;j++)for(let i=0;i<cols;i++){
   units.push(direction(Math.cos(Math.PI*j/rows),tau*i/cols))
   const a=j*cols+i,b=j*cols+(i+1)%cols
   if(j<rows&&j>0)indices.push(a,a+cols,b)
   if(j<rows-1)indices.push(b,a+cols,b+cols)
  }
  const out=new Float32Array(initial.centers.length*indices.length*6)
  const vertices=units.map(()=>new Float32Array(6))
  return t=>{
   const {w,r,centers,xOrigin=0,yOrigin=0}=slice(q,t)
   let at=0
   for(const [cx,cy] of centers){
    for(let i=0;i<units.length;i++){
     const [a,b,c]=units[i],v=vertices[i],x=cx+r*a
     const angle=5*(x-xOrigin)+w
     const y=cy+r*b,nz=c/q.stretch
     let height=Math.sin(angle),hx=5*Math.cos(angle),hy=0
     if(q.cells){
      // Incommensurate waves vary the height even where a gap recurs.
      const u=Math.SQRT2*(x-xOrigin)+3*(y-yOrigin)+w,v=Math.sqrt(3)*(y-yOrigin)-w
      height+=.5*Math.sin(u)+.3*Math.cos(v)
      hx+=.5*Math.SQRT2*Math.cos(u)
      hy=1.5*Math.cos(u)-.3*Math.sqrt(3)*Math.sin(v)
     }
     v[0]=scale*x;v[1]=scale*y;v[2]=scale*(q.stretch*r*c+q.bend*height)
     const nx=a-q.bend*hx*nz,ny=b-q.bend*hy*nz
     const len=Math.hypot(nx,ny,nz)
     v[3]=nx/len;v[4]=ny/len;v[5]=nz/len
    }
    for(const i of indices){out.set(vertices[i],at);at+=6}
   }
   return out
  }
 }
 return {search,surface,formula,evaluate,slice,analyze}
})()
if(typeof module!=='undefined')module.exports=Discovery
