<script setup lang="ts">
import {computed,ref,watch} from "vue";
import {current,spike} from "./workspace";
import {ui} from "./selection";
import {display,label} from "./features";
import type {Row} from "./reader";
const collapsed=ref<string[]>([]);
const groups=computed(()=>{
    const groups=new Map<string,string[]>();
    for(const [name,f] of Object.entries(current.value?.fields??{})){
        const category=f.gui_category||"Other";
        if(!groups.has(category)) groups.set(category,[]);
        groups.get(category)!.push(name);
    }
    return groups;
});
const issues=ref<Row[]>([]),note=ref("");
watch([spike,()=>ui.panel],async([row,panel],_,cleanup)=>{
    let valid=true;
    cleanup(()=>{valid=false});
    issues.value=[];
    if(!row || panel!=="inspect" || !current.value)return;
    note.value="Loading issues…";
    try{
        const all=await current.value.issues();
        if(!valid)return;
        issues.value=all.filter(i=>i.owner==="spike" && i.sweep_id===row.sweep_id &&
            i.spike_id===row.spike_id && (!i.epoch_id || i.epoch_id===row.epoch_id));
        note.value=issues.value.length?"":"No spike issues";
    }catch(error){if(valid)note.value=String(error)}
});
function toggle(name:string){
    collapsed.value=collapsed.value.includes(name)?collapsed.value.filter(k=>k!==name):[...collapsed.value,name];
}
</script>
<template>
<div v-if="ui.panel==='inspect'">
<p v-if="!spike || !current">Select a spike from the toolbar or click a plotted feature.</p>
<template v-else>
<strong>Sweep {{spike.sweep_id}} · Spike {{spike.spike_id}}</strong>
<p v-if="note">{{note}}</p>
<p v-for="issue in issues" :key="issue.issue_id">{{issue.severity}} · {{issue.feature}} · {{issue.description}}</p>
<details v-for="[name,keys] in groups" :key="name" :open="!collapsed.includes(name)">
<summary @click.prevent="toggle(name)">{{name}}</summary>
<dl class="features"><template v-for="k in keys" :key="k">
<dt :title="k+' — '+current.fields[k].description">{{label(current.fields[k])}}</dt>
<dd :title="spike[k]">{{display(k,current.fields[k],spike[k])}}</dd>
</template></dl></details>
</template></div>
</template>
