<script setup lang="ts">
import {h,ref,watch} from "vue";
import {Scan,ChartSpline,SquareActivity,PanelTop,Files,Activity,Clock,ZoomIn,ChartScatter,Menu,Library,FileText,FlaskConical,SlidersHorizontal,Settings,Bug,Sun,Moon,GitBranch,type IconNode} from "lucide";
import Overlays from "./Overlays.vue";
import Splitter from "./Splitter.vue";
import Spike from "./Spike.vue";
import {visibleSweep,spike,selectSpike} from "./workspace";
import {ui,caption} from "./selection";
import {charts} from "./plots";
import {refreshTheme} from "./pool";
import Catalog from "./Catalog.vue";
import Panels from "./Panels.vue";
const axisMenu=ref<HTMLElement>();
function vmMenu(e:MouseEvent){
    if(!charts[0]?.root.contains(e.target as Node))return;
    e.preventDefault();
    const menu=axisMenu.value!;
    menu.showPopover();
    menu.style.left=Math.max(0,Math.min(e.clientX,innerWidth-menu.offsetWidth))+"px";
    menu.style.top=Math.max(0,Math.min(e.clientY,innerHeight-menu.offsetHeight))+"px";
}
const filesOpened=ref(false);
const list=ref(true),width=ref(290),height=ref(172),right=ref(Math.round(innerWidth*.4));
const tools=[
    ["collection","Collection",Library],
    ["files","File List",Files],
    ["file","File metadata",FileText],
    ["experimental_metadata","Experimental metadata",FlaskConical],
    ["parameters","Detection parameters",SlidersHorizontal],
    ["times","Epochs",Clock],
    ["inspect","Selected Spike",Activity],
    ["pooled","Pool analysis",ChartScatter],
    ["debug","Debug",Bug],
    ["options","Options",Settings]
] as const;
const Icon=({node}:{node:IconNode})=>h("svg",{viewBox:"0 0 24 24",stroke:"currentColor","stroke-width":1.8,fill:"none","aria-hidden":true},
    node.map(([tag,attrs])=>h(tag,attrs)));
function toggle(id:string){
    if(id==="files")filesOpened.value=true;
    if(id==="pooled")ui.pool=!ui.pool;
    else ui.panel=ui.panel===id?"":id;
}
function step(dir:number){
    const rows=visibleSweep.value?.events;
    if(!rows || !spike.value)return;
    const row=rows[rows.indexOf(spike.value)+dir];
    if(row)selectSpike.value?.(row.spike_id);
}
watch(()=>ui.dark,dark=>{
    document.documentElement.dataset.theme=dark?"dark":"light";
    charts.forEach(chart=>chart.redraw(false,true));
    refreshTheme();
},{immediate:true});
</script>
<template>
<header>
<a class="brand" href="#home" @click.prevent="ui.home=true">SanPy2</a>
<strong id="collection-name" :title="ui.collection">{{ui.collection}}</strong>
<button class="theme" :title="ui.dark?'Light theme':'Dark theme'" :aria-label="ui.dark?'Light theme':'Dark theme'" @click="ui.dark=!ui.dark"><Icon :node="ui.dark?Sun:Moon"/></button>
<a class="github" href="https://github.com/mapmanager/sanpy2" target="_blank" rel="noopener noreferrer"
 title="Open SanPy2 on GitHub in a new tab" aria-label="SanPy2 on GitHub"><Icon :node="GitBranch"/></a>
</header>
<div class="home" v-show="ui.home">
<h1>Explore a recording collection</h1>
<p>Review voltage, dV/dt and command current one sweep at a time. Select a point in pooled analysis to find its recording.</p>
<button v-if="ui.collection" @click="ui.home=false">Resume {{ui.collection}}</button>
<button id="open">Open Local</button><input type="file" id="folder" webkitdirectory multiple hidden>
<button id="demo">Open hosted collection</button>
<p>Choose the SanPy2 folder containing <code>sanpy2.json</code>. Local files stay on this computer.</p>
</div>
<main v-show="!ui.home">
<nav><button v-for="[id,label,icon] in tools" :key="id" :id="id" :title="label" :aria-label="label" :aria-pressed="id==='pooled'?ui.pool:ui.panel===id" @click="toggle(id)"><Icon :node="icon"/></button></nav>
<aside class="drawer" v-show="ui.panel" :style="{width:width+'px'}">
<h2>{{tools.find(t=>t[0]===ui.panel)?.[1]}}</h2>
<Catalog v-if="filesOpened" :active="ui.panel==='files'" v-show="ui.panel==='files'"/>
<Spike/>
<div v-if="ui.panel==='times'" id="epochs">
<p v-if="!visibleSweep">Select a recording.</p>
<p v-for="e in visibleSweep?.epochs" :key="e.epoch_id">{{e.epoch_id}} · {{e.role}} {{e.start_s.toFixed(4)}} – {{e.stop_s.toFixed(4)}} s</p></div>
<Panels/></aside>
<Splitter v-show="ui.panel" v-model="width" @collapse="ui.panel=''" label="Resize left panel"/>
<div id="recording">
<Catalog :active="list" id="catalog" v-show="list" :style="{height:height+'px'}"/>
<Splitter v-show="list" horizontal v-model="height" @collapse="list=false" label="Resize file list"/>
<div id="center"><div class="toolbar">
<button title="Top file list" aria-label="Top file list" :aria-pressed="list" @click="list=!list"><Icon :node="PanelTop"/></button>
<button id="back" title="Previous sweep">‹</button>
<label>Sweep <select id="sweep" disabled></select></label><button id="next" title="Next sweep">›</button><button id="fit" title="Fit sweep" aria-label="Fit sweep"><Icon :node="Scan"/></button>
<button title="dV/dt plot" aria-label="dV/dt plot" :aria-pressed="ui.dvdt" @click="ui.dvdt=!ui.dvdt"><Icon :node="ChartSpline"/></button>
<button title="Current command plot" aria-label="Current command plot" :disabled="!visibleSweep?.current" :aria-pressed="ui.command && !!visibleSweep?.current" @click="ui.command=!ui.command"><Icon :node="SquareActivity"/></button>
<Overlays><Icon :node="Menu"/></Overlays>
<button title="Previous spike" :disabled="!spike||spike===visibleSweep?.events[0]" @click="step(-1)">‹</button>
<label>Spike <select id="spike" :disabled="!visibleSweep?.events.length" :value="spike?.spike_id??''" @change="selectSpike?.(($event.target as HTMLSelectElement).value||undefined)">
<option value="">None</option><option v-for="s in visibleSweep?.events" :key="s.spike_id" :value="s.spike_id">{{s.spike_id}}</option></select></label>
<button title="Next spike" :disabled="!spike||spike===visibleSweep?.events.at(-1)" @click="step(1)">›</button>
<button title="Zoom to spike" aria-label="Zoom to spike" :disabled="!spike" @click="selectSpike?.(spike?.spike_id,true)"><Icon :node="ZoomIn"/></button></div>
<div id="plots" @contextmenu="vmMenu"></div>
<div ref="axisMenu" class="context" popover="auto" @change="axisMenu?.hidePopover()">
<h2>Vm · Right axis</h2>
<label><input type="radio" name="vm-axis" v-model="ui.rightAxis" value="">None</label>
<label><input type="radio" name="vm-axis" v-model="ui.rightAxis" value="dvdt">dV/dt (mV/ms)</label>
<label><input type="radio" name="vm-axis" v-model="ui.rightAxis" value="command" :disabled="!visibleSweep?.current">Current command (pA)</label>
</div></div></div>
<Splitter v-show="ui.pool" reverse v-model="right" @collapse="ui.pool=false" label="Resize pooled analysis"/>
<aside v-show="ui.pool" class="poolwrap" :style="{width:right+'px'}">
<section id="pool" hidden><div>
<label>Table <select id="pool-table"></select></label> <button id="reload">Refresh table</button>
<button id="expand">Full screen</button> <span id="pool-status" role="status"></span>
</div><div id="workspace"></div></section>
</aside></main>
<footer><strong id="selection">{{caption}}</strong><span id="status" role="status">{{ui.status}}</span></footer>
</template>
