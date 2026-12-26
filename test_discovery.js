const assert=require('node:assert/strict')
const D=require('./discovery')
const batch=D.search(42,1)
assert.deepEqual(batch,D.search(42,1))
assert.notDeepEqual(batch.results,D.search(43,1).results)
assert.equal(new Set(batch.results.map(r=>r.equation)).size,3)
for(const result of batch.results){
 const {terms,motion,score}=result
 assert.ok(motion>0)
 assert.equal(D.evaluate(terms).score,score)
 assert.equal(D.evaluate(terms.map(t=>({...t,h:0}))).motion,0)
 // All possible slices have positive radius and stay inside the preview sphere.
 assert.ok(terms.reduce((sum,t)=>sum+t.a,0)<.45)
 const render=D.surface(terms),first=render(0).slice()
 assert.deepEqual(render(8),first)
 assert.notDeepEqual(render(2),first)
 for(let i=0;i<first.length;i+=6){
  const [x,y,z,a,b,c]=first.subarray(i,i+6)
  assert.ok(x*a+y*b+z*c>0)
  assert.ok(Math.abs(Math.hypot(a,b,c)-1)<1e-6)
 }
}

const square={base:.4,swing:0,phase:0,pulse:0,offsets:[0,0,0,0]}
for(const [radius,expected] of [[.2,[4,0]],[.32,[1,1]],[.45,[1,0]]]){
 const s=D.slice({...square,radius},0)
 assert.deepEqual([s.parts,s.holes],expected)
}
const current=D.search(42,2)
assert.deepEqual(current,D.search(42,2))
assert.equal(current.version,2)
assert.equal(new Set(current.results.map(r=>r.terms.offsets.length)).size,3)
for(const result of current.results){
 const render=D.surface(result.terms),first=render(0).slice()
 assert.deepEqual(render(8),first)
 assert.notDeepEqual(render(2),first)
 assert.ok(first.every(Number.isFinite))
 assert.deepEqual(new Set(result.events.map(e=>e.type)),new Set(['Split','Merge','Hole opens','Hole closes']))
 assert.equal(result.samples.length,16)
 assert.deepEqual(D.analyze(result.terms),result)
 // Independently count connected components from all pairwise overlaps.
 for(let j=0;j<128;j++){
  const {centers,r,parts}=D.slice(result.terms,j/16)
  const remaining=new Set(centers)
  let count=0
  while(remaining.size){
   count++
   const stack=[remaining.values().next().value]
   remaining.delete(stack[0])
   while(stack.length){
    const [x,y]=stack.pop()
    for(const b of remaining)if(Math.hypot(x-b[0],y-b[1])<=2*r){
     remaining.delete(b)
     stack.push(b)
    }
   }
  }
  assert.equal(count,parts)
 }
}

// Independent check: flood-fill a raster of the central section. Enclosed
// regions of background correspond to through-tunnels in this family.
function rasterCounts({centers,r},scale=140){
 const n=641,mid=320,mask=new Uint8Array(n*n)
 for(const [cx,cy] of centers){
  for(let j=Math.ceil((cy-r)*scale);j<=(cy+r)*scale;j++){
   const dx=Math.sqrt(r*r-(j/scale-cy)**2)
   const row=(mid+j)*n+mid
   mask.fill(1,row+Math.ceil((cx-dx)*scale),row+Math.floor((cx+dx)*scale)+1)
  }
 }
 const counts=[-1,0],queue=new Int32Array(n*n)
 for(let i=0;i<mask.length;i++){
  const color=mask[i]
  if(color===2)continue
  counts[color]++
  mask[i]=2
  queue[0]=i
  let end=1
  for(let k=0;k<end;k++){
   const pos=queue[k]
   for(const adjacent of [pos-n,pos+n,pos-1,pos+1]){
    if(mask[adjacent]===color){mask[adjacent]=2;queue[end++]=adjacent}
   }
  }
 }
 return {parts:counts[1],holes:counts[0]}
}
const multi=D.search(42,3)
assert.equal(multi.version,3)
assert.deepEqual(multi,D.search(42,3))
const seen=new Set()
for(const result of multi.results){
 const frame=D.surface(result.terms),first=frame(0).slice()
 assert.ok(first.every(Number.isFinite))
 assert.deepEqual(frame(8),first)
 assert.deepEqual(D.analyze(result.terms),result)
 for(const {time,parts,holes,margin} of result.samples){
  if(margin<.01)continue
  assert.deepEqual(rasterCounts(D.slice(result.terms,time)),{parts,holes})
  if(parts===1)seen.add(holes)
 }
}
assert.ok(seen.has(6)&&seen.has(2)&&seen.has(0))
for(let seed=0;seed<100;seed++){
 const {results}=D.search(seed,3)
 assert.equal(results.length,3)
 for(const {samples} of results){
  assert.ok(samples.some(s=>s.parts===1&&s.holes>=2&&s.margin>.01))
  assert.ok(samples.some(s=>s.parts>1))
  assert.ok(samples.some(s=>s.parts===1&&!s.holes))
 }
}

const repeated=D.search(42,4)
assert.equal(repeated.version,4)
assert.equal(repeated.repeats,'2')
for(const result of repeated.results){
 assert.ok(result.samples.some(s=>s.parts===1&&s.holes>6))
 for(const {time,parts,holes,margin} of result.samples){
  if(margin<.015)continue
  const grid=D.slice(result.terms,time)
  assert.equal(grid.shown,2)
  assert.deepEqual(rasterCounts(grid),{parts,holes})
 }
}
const side=10n**30n
const huge=JSON.parse(JSON.stringify(D.search(42,4,String(side))))
assert.deepEqual(huge,D.search(huge.seed,huge.version,huge.repeats))
for(const result of huge.results){
 const single={...result.terms,repeats:'1'}
 for(const sample of result.samples){
  const unit=D.slice(single,sample.time)
  assert.equal(BigInt(sample.holes),BigInt(unit.holes)*side*side)
  assert.equal(sample.parts===1,unit.parts===1)
 }
 const frame=D.surface(result.terms),first=frame(0).slice()
 assert.ok(first.every(Number.isFinite))
 assert.deepEqual(frame(8),first)
 assert.ok(D.slice(result.terms,0).centers.length<=169)
}
for(const bad of ['0','-1','3.5','1e6',''])assert.throws(()=>D.search(42,4,bad),RangeError)

const organic=D.search(42)
assert.equal(organic.version,5)
assert.equal(organic.cells,'7')
for(const result of organic.results){
 const q=result.terms
 assert.ok(result.samples.some(s=>s.parts===1&&s.holes===49))
 for(const {time,parts,holes,margin} of result.samples){
  if(margin>.015)assert.deepEqual(rasterCounts(D.slice(q,time)),{parts,holes})
 }
 const frame=D.surface(q),first=frame(0).slice()
 assert.ok(first.every(Number.isFinite))
 assert.deepEqual(first,frame(8))
 // Extending the grid preserves each existing gap but does not tile the prefix.
 for(const axis of [0,1]){
  function gaps(cells){
   const coords=[...new Set(D.slice({...q,cells},.31).centers.map(p=>p[axis]))]
   return coords.slice(1).map((x,i)=>(x-coords[i]).toFixed(10))
  }
  const full=gaps('12')
  assert.deepEqual(full.slice(0,6),gaps('6'))
  for(let period=1;period<=6;period++)assert.notDeepEqual(full.slice(period),full.slice(0,-period))
 }
 // Compare the weighted count to an explicit, uncompressed 37 x 37 lattice.
 const expand=phases=>Array.from({length:37},(_,i)=>{
  const k=phases.length
  const sum=[...i.toString(k)].reduce((s,d)=>s+Number(d),0)
  return phases[sum%k]
 })
 const expanded={...q,cells:undefined,x:expand(q.x),y:expand(q.y)}
 for(let j=0;j<32;j++){
  const a=D.slice({...q,cells:'37'},j/4),b=D.slice(expanded,j/4)
  assert.equal(a.parts,b.parts)
  assert.equal(a.holes,b.holes)
 }
}
const largeSide=10n**30n+7n
const large=JSON.parse(JSON.stringify(D.search(42,5,String(largeSide))))
assert.deepEqual(large,D.search(large.seed,large.version,large.cells))
assert.ok(large.results.some(r=>r.samples.some(s=>s.parts===1&&BigInt(s.holes)===largeSide**2n)))
console.log('Legacy replay, nonperiodic growth, raster and large-grid counts passed')
