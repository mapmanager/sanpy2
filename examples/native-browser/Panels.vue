<script setup lang="ts">
import {ref,watch} from "vue";
import {ui,caption} from "./selection";
import {current,catalog,selectedRow} from "./workspace";
import {describe} from "./inspector";
const groups=ref<Awaited<ReturnType<typeof describe>>>([]);
const note=ref("");
watch([current,()=>ui.panel],async ([recording,panel],_,cleanup)=>{
    let valid=true;
    cleanup(()=>{valid=false});
    groups.value=[];
    if(!recording || !["file","experimental_metadata","parameters"].includes(panel))return;
    note.value="Loading…";
    try{
        const result=await describe(recording,panel);
        if(valid){groups.value=result;note.value=""}
    }catch(error){if(valid)note.value=String(error)}
});
function limit(event:Event){
    const input=event.target as HTMLInputElement;
    if(input.validity.valid && Number.isInteger(input.valueAsNumber)) ui.limit=input.valueAsNumber;
    input.value=String(ui.limit);
}
</script>
<template>
<div v-if="ui.panel==='collection'">
<dl><dt>Collection</dt><dd>{{ui.collection}}</dd><dt>Recordings</dt><dd>{{catalog?.data.length}}</dd>
<dt>SanPy2 version</dt><dd>{{catalog?.version}}</dd><dt>Layout version</dt><dd>{{catalog?.layout}}</dd>
<dt>Entry point</dt><dd>sanpy2.json</dd></dl></div>
<dl v-else-if="ui.panel==='debug'">
<dt>Selection</dt><dd>{{caption || "None"}}</dd>
<dt>Waveform backend</dt><dd>{{current?.backend ?? "—"}}</dd>
<dt>Recording</dt><dd>{{selectedRow?.filename ?? "—"}}</dd>
<dt>Status</dt><dd>{{ui.status}}</dd>
</dl>
<div v-else-if="ui.panel==='options'">
<label>Cached files <input type="number" min="1" max="8" required :value="ui.limit" @change="limit"></label>
<p>Keep 1–8 recordings open, with up to four recent sweeps each. Older files close first.</p></div>
<div v-else-if="['file','experimental_metadata','parameters'].includes(ui.panel)">
<p v-if="!current">Select a recording.</p>
<template v-else><p>{{selectedRow?.filename}}</p><p>{{note}}</p>
<section v-for="group in groups" :key="group.key">
<h3 v-if="ui.panel==='file'">{{group.key}}</h3>
<p v-if="!group.fields.length">Unavailable</p>
<dl><template v-for="field in group.fields" :key="field.name"><dt :title="field.description">{{field.name}}</dt><dd>{{field.value}}</dd></template></dl>
</section></template></div>
</template>
