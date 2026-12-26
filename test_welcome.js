const assert=require('node:assert/strict')
const {measure,results}=require('./welcome')
const pair=require('./voxel-evidence.json').results.find(r=>r.rule.inputs.join()==='area'&&r.rule.determines==='volume').evidence
for(const [i,r] of results.entries()){
 assert.deepEqual(r.cells,pair[i].cells.map(([z,y,x])=>[x,y,z]))
 assert.equal(r.area,pair[i].area)
 assert.equal(r.volume,pair[i].volume)
}
assert.equal(measure([[0,0,0],[0,0,1]]).area,10)
assert.equal(measure([[0,0,0],[0,0,2]]).area,12)
