const assert = require('node:assert/strict')
const html = require('node:fs').readFileSync(__dirname+'/trials.html','utf8')
const code = html.split('<script id="analysis">')[1].split('</script>')[0]
const {parsePairs,analyze,summarize,header} = new Function(code+';return {parsePairs,analyze,summarize,header}')()
const plan = {question:'Test',unit:'L',direction:'higher',goal:0.1,method:'Equal input'}
const data = rows=>header+'\n'+rows.join('\n')
const batch = n=>data(Array.from({length:n},(_,i)=>'A,'+i+',0.2,0.3'))
assert.equal(analyze(plan,batch(6)).tied,6)
assert.equal(analyze(plan,batch(6)).verdict,'Target remains uncertain')
assert.equal(analyze(plan,batch(5)).all.ci,null)
assert.deepEqual(summarize([5,4,3,1,2,6]).ci,[1,6])
assert.deepEqual(summarize([1,2,3,4,5,6,7,8,9,10]).ci,[2,9])
assert.equal(summarize([3,8,1,5]).median,4)
assert.equal(analyze({...plan,direction:'lower'},batch(6)).all.median,-.1)
assert.equal(analyze({...plan,goal:0},batch(6)).above,6)
assert.equal(parsePairs('\ufeff'+data(['"A, B","1""a",1e2,-2.5'] ))[0].pair,'1"a')
assert.equal(parsePairs(batch(2).replaceAll(',','\t')).length,2)
assert.equal(analyze(plan,data(['A,1,1,2','B,1,2,3'])).sites.length,2)
for (const row of ['A,1,,2','A,1,0,','A,1,NaN,1','A,1,2,1e999','A,1,0xA,2','"A,1,2,3','A,1,2,3,4','A,1,1,2\nA,1,2,3'])
  assert.throws(()=>parsePairs(data([row])))
assert.throws(()=>analyze({...plan,goal:-1},batch(2)))
assert.throws(()=>parsePairs(batch(5001)))
assert.throws(()=>parsePairs('x,y,a,b\nA,1,1,2'))
if (process.argv.includes('--ranks')) {
  console.log(JSON.stringify(Array.from({length:5000},(_,i)=>summarize(Array.from({length:i+1},(_,k)=>k)).ci)))
}
const mixed = analyze({...plan,goal:2},data([
  ...Array.from({length:12},(_,i)=>'A,'+i+',0,4'),
  ...Array.from({length:6},(_,i)=>'B,'+i+',0,1')
]))
assert.equal(mixed.verdict,'Target remains uncertain')
assert.equal(mixed.omissions[0].verdict,'Median gain falls short')
assert.equal(mixed.omissions[1].verdict,'Median gain clears the target')
assert.deepEqual(analyze(plan,batch(6)).omissions,[])

async function checkReturns() {
  const combine=new Function(code+';return combineStudies')()
  const file=(name,raw,extra={})=>({name,text:async()=>JSON.stringify({
    format:'field-trials/1',demo:false,plan,data:raw,summary:{verdict:'ignored'},...extra
  })})
  const first=file('north',batch(6))
  const second=file('south',data(['"B, West","1""a",1,0']))
  const result=await combine([first,second])
  assert.equal(result.count,7)
  assert.equal(result.sites,2)
  assert.deepEqual(parsePairs(result.data).at(-1),parsePairs(data(['"B, West","1""a",1,0']))[0])
  await assert.rejects(combine([first,first]),/Repeated site/)
  await assert.rejects(combine([first,file('other',data(['a,99,1,2']))]),/Repeated site/)
  await assert.rejects(combine([first,file('sample',batch(1),{demo:true})]),/Examples/)
  await assert.rejects(combine([first,file('broken','bad')]),/broken/)
  for (const [key,value] of Object.entries({question:'Q',unit:'mm',goal:2,direction:'lower',method:'Changed'}))
    await assert.rejects(combine([first,file('changed',batch(1),{plan:{...plan,[key]:value}})]),new RegExp('mismatch in '+key))
  await assert.rejects(combine([file('big',batch(5000)),second]),/5,000/)
}
checkReturns().then(()=>{
  if (!process.argv.includes('--ranks')) console.log('Field trials tests passed')
}).catch(error=>{console.error(error);process.exitCode=1})
