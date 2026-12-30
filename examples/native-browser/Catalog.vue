<script setup lang="ts">
import {computed,ref,watch,nextTick} from "vue";
import {catalog,chooseRow,selectedRow,localSource} from "./workspace";
import {status} from "./selection";
import type {Row} from "./reader";
const props=defineProps<{active:boolean}>();
const query=ref(""),list=ref<HTMLElement>(),menu=ref<HTMLElement>();
const columns=computed(()=>catalog.value?.columns??{});
const visible=ref<string[]>([]);
const keys=computed(()=>["filename",...visible.value.filter(k=>k!=="filename")]);
const sortKey=ref(""),descending=ref(false);
const collator=new Intl.Collator(undefined,{numeric:true,sensitivity:"base"});
const numbers=computed(()=>new Map(catalog.value?.data.map((row,i)=>[row,i+1])));
const rows=computed(()=>{
    const term=query.value.toLowerCase(),key=sortKey.value;
    const result=catalog.value?.data.filter(r=>[r.item_id,r.filename,r.animal_id].join(" ").toLowerCase().includes(term))??[];
    if(!key)return result;
    const field=columns.value[key];
    const numeric=[field,...(field?.anyOf??[])].some(f=>f?.type==="number"||f?.type==="integer");
    return result.sort((a,b)=>{
        const x=a[key],y=b[key];
        if(!x||!y)return Number(!x)-Number(!y);
        return (descending.value?-1:1)*(numeric?Number(x)-Number(y):collator.compare(x,y));
    });
});
function sort(key:string){
    descending.value=!!key && key===sortKey.value && !descending.value;
    sortKey.value=key;
    if(list.value)list.value.scrollTop=0;
}
const target=ref<Row>();
const platform=navigator.platform;
const revealLabel=/Mac/.test(platform)?"Show in Finder":/Win/.test(platform)?"Show in Explorer":"Open containing folder";
function defaults(){
    visible.value=Object.keys(columns.value).filter(key=>columns.value[key].gui_visible_by_default);
}
watch(keys,shown=>{if(sortKey.value && !shown.includes(sortKey.value))sort("")});
watch(catalog,()=>{query.value="";sort("");defaults();menu.value?.hidePopover()},{immediate:true});
watch([selectedRow,()=>props.active],async()=>{
    if(!props.active)return;
    await nextTick();
    const host=list.value,row=host?.querySelector<HTMLElement>(".selected");
    if(!host || !row)return;
    const top=row.getBoundingClientRect().top-host.getBoundingClientRect().top;
    const header=host.querySelector("thead")?.clientHeight??0;
    if(top<header)host.scrollTop+=top-header;
    else if(top+row.offsetHeight>host.clientHeight)host.scrollTop+=top+row.offsetHeight-host.clientHeight;
},{immediate:true});
function choose(row:Row){
    list.value?.focus({preventScroll:true});
    chooseRow.value?.(row);
}
function step(dir:number){
    const i=rows.value.findIndex(row=>row===selectedRow.value);
    const row=rows.value[i<0?0:i+dir];
    if(row) choose(row);
}
function context(e:MouseEvent,row?:Row){
    target.value=row;
    const el=menu.value!;
    el.showPopover();
    el.style.left=Math.max(0,Math.min(e.clientX,innerWidth-260))+"px";
    el.style.top=Math.max(0,Math.min(e.clientY,innerHeight*.25))+"px";
}
async function reveal(){
    const path=target.value?.discovery_path;
    if(!path) return;
    menu.value?.hidePopover();
    try{
        if(!localSource.value && location.hostname==="127.0.0.1"){
            const res=await fetch("/__reveal?path="+encodeURIComponent(path),{method:"POST",headers:{"X-SanPy-Reveal":"1"}});
            if(res.status===204){status("Opened recording location");return}
        }
        await navigator.clipboard.writeText(path);
        status("Copied relative recording path");
    }catch{status(path)}
}
</script>
<template>
<aside class="catalog">
<input aria-label="Search recordings" type="search" v-model="query" placeholder="Search file, animal or ID">
<section ref="list" tabindex="0" title="↑ ↓ to change recording · Right-click for columns"
 @keydown.up.prevent="step(-1)" @keydown.down.prevent="step(1)" @contextmenu.prevent="context($event)">
<table><thead><tr>
<th v-for="key in ['',...keys]" :key="key" :title="key?columns[key]?.description:'Restore collection order'"
 :aria-sort="key===sortKey?(descending?'descending':'ascending'):'none'" @click="sort(key)">
<button type="button">{{key?(columns[key]?.title||key):'#'}}{{key && key===sortKey?(descending?' ↓':' ↑'):''}}</button></th>
</tr></thead>
<tbody><tr v-for="row in rows" :key="row.recording_id" :class="{selected:selectedRow===row}"
 @click="choose(row)" @contextmenu.prevent.stop="context($event,row)">
<td>{{numbers.get(row)}}</td>
<td v-for="key in keys" :key="key"><button v-if="key==='filename'" :title="row.filename">{{row.filename||row.recording_id}}</button><template v-else>{{row[key]}}</template></td>
</tr></tbody></table>
</section>
<div popover="auto" ref="menu" class="context">
<button v-if="target" @click="reveal">{{localSource?'Copy recording path':revealLabel}}</button>
<h2>Columns</h2><button @click="defaults">Schema defaults</button><button @click="visible=[]">Filename only</button>
<template v-for="(field,key) in columns" :key="key"><label v-if="key!=='filename'" :title="field.description">
<input type="checkbox" :value="key" v-model="visible">{{field.title}}</label></template>
</div></aside>
</template>
