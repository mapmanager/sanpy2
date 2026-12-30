<script setup lang="ts">
import {computed,ref} from "vue";
import {current} from "./workspace";
import {ui} from "./selection";
import {color,controls,defaults} from "./features";
const groups=computed(()=>controls(current.value?.fields??{}));
const panel=ref<HTMLElement>();
function open(e:MouseEvent){
    const el=panel.value!;
    if(el.matches(":popover-open"))return el.hidePopover();
    const b=(e.currentTarget as HTMLElement).getBoundingClientRect();
    const below=innerHeight-b.bottom>=b.top;
    el.style.maxHeight=Math.max(100,(below?innerHeight-b.bottom:b.top)-10)+"px";
    el.showPopover();
    el.style.left=Math.max(0,Math.min(b.left,innerWidth-el.offsetWidth-5))+"px";
    el.style.top=(below?b.bottom+3:b.top-el.offsetHeight-3)+"px";
}
function all(){
    ui.overlays=["epochs","threshold",...[...groups.value.values()].flatMap(g=>[...g.keys()])];
}
</script>
<template>
<button id="menu" title="Overlays" aria-label="Overlays" popovertarget="overlays" @click.prevent="open"><slot/></button>
<div popover="auto" ref="panel" id="overlays">
<h2>Overlays</h2>
<button @click="all">Show all</button> <button @click="ui.overlays=[]">Hide all</button>
<button @click="ui.overlays=[...defaults]">Reset defaults</button>
<label><input type="checkbox" value="epochs" v-model="ui.overlays">Epochs</label>
<label><input type="checkbox" value="threshold" v-model="ui.overlays" :disabled="current?.settings?.filter_method!=='none'">dV/dt threshold (unfiltered only)</label>
<section v-for="[group,items] in groups" :key="group">
<h3>{{group.replaceAll('_',' ')}}</h3>
<label v-for="[key,field] in items" :key="key" :title="field.description">
<input type="checkbox" :value="key" v-model="ui.overlays">
<span :style="{color:color(key,ui.dark)}">●</span> {{field.gui_axis_label||field.title}}
</label></section></div>
</template>
