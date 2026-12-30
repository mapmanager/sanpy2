import {browse, select, SweepCache, RecordingCache} from "./reader";
import {marks,controls,distance,display} from "./features";
import {matchingRows} from "./selection";
import {gradient} from "./signals";
import assert from "node:assert/strict";

const requests:string[]=[];
const load=globalThis.fetch;
globalThis.fetch=(input,init)=>{
    requests.push(input instanceof Request ? input.url : String(input));
    return load(input,init);
};
const source={index:new URL(process.env.COLLECTION_URL ?? "http://127.0.0.1:8764/data/sanpy2.json")};
const {data}=await browse(source);
assert.equal(data.length,152);
assert.equal(requests.length,3);
const rec=await select(source,data[0]);
assert(!requests.some(url=>url.includes("/sweeps/")));
const cache=new SweepCache();
const counts=[requests.length];
for(const i of [0,1,0]){
    const {voltage,current,epochs}=await cache.get(rec,rec.sweeps[i]);
    assert(voltage.y.length && current?.y.length && epochs.length);
    counts.push(requests.length);
}
assert(counts[1]>counts[0] && counts[2]>counts[1] && counts[2]===counts[3]);
assert(requests.every(url=>!url.includes("pooled")&&!url.includes(".nwb")));
console.log(data.length,counts,new Set(requests).size);
assert.deepEqual(gradient([0,1,3],[0,1,9]),[.001,.002,.004]);

const files=new RecordingCache(source);
const first=await files.get(data[0],2);
await files.get(data[1],2);
const before=requests.length;
assert.equal(await files.get(data[0],2),first);
assert.equal(requests.length,before);
files.trim(1);
await files.get(data[1],1);
assert.notEqual(await files.get(data[0],1),first);
files.trim(0);

// Exercise schema wiring without pinning a physiological result.
const fields=rec.fields;
assert.equal(Object.values(fields).flatMap(f=>f.plots??[]).length,29);
assert.equal(controls(fields).get("widths")?.size,5);
const example={spike_id:"0",hw50_rising_s:"0",hw50_falling_s:"",hw50_mv:"0"};
const partial=marks(fields,[example]);
assert.deepEqual(partial,[{id:"0",key:"hw50_s",signal:"vm",x:0,y:0}]);
assert.deepEqual(marks(fields,[{...example,hw50_mv:"NaN"}]),[]);
const complete=marks(fields,[{...example,hw50_falling_s:"10"}]);
assert.equal(complete.length,3);
const segment=complete.find(m=>m.x2!==undefined)!;
assert.equal(distance(5,2,segment),2);
assert.equal(distance(13,4,segment),5);
assert.equal(display("hw50_s",fields.hw50_s,"0.001"),"1 ms");
assert.equal(display("hw50_s",fields.hw50_s,""),"—");
const rows=["0","1","2"].map((id,i)=>({item_id:"A",row_id:id,sweep_id:i===2?"2":"1",spike_id:id}));
assert.deepEqual(matchingRows(rows,{item:"A"}),["0","1","2"]);
assert.deepEqual(matchingRows(rows,{item:"A",sweep:"1"}),["0","1"]);
assert.deepEqual(matchingRows(rows,{item:"A",sweep:"1",spike:"0"}),["0"]);
const start=requests.length;
await Promise.all([rec.issues(),rec.issues()]);
await rec.issues();
assert.equal(requests.length,start+1);
console.log("Schema, geometry, selection and issue cache checks passed");
