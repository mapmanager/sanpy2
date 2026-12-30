/// <reference types="vite/client" />
/// <reference path="./vue.d.ts" />
import {createApp,watch,nextTick} from "vue";
import Review from "./Review.vue";
import {visibleSweep,selectSpike,spike,catalog,chooseRow,current,localSource,selectedRow} from "./workspace";
import {ui,selection,displayed, status as report, type Selection} from "./selection";
import {setupPools} from "./pool";
import {charts, clear, resize, focusSpike, draw, fit} from "./plots";
import {browse, RecordingCache, type SweepCache, type Row} from "./reader";

import "uplot/dist/uPlot.min.css";
import {localFolder, type Source} from "./source";

createApp(Review).mount("#app");
const pool = document.querySelector<HTMLElement>("#pool")!;
const expand = document.querySelector<HTMLButtonElement>("#expand")!;
expand.hidden = !document.fullscreenEnabled;
expand.onclick = () => document.fullscreenElement ? document.exitFullscreen() : pool.requestFullscreen();
document.onfullscreenchange = () => expand.textContent = document.fullscreenElement ? "Exit full screen" : "Full screen";

const local = document.querySelector<HTMLButtonElement>("#open")!;
const demo = document.querySelector<HTMLButtonElement>("#demo")!;
const folder = document.querySelector<HTMLInputElement>("#folder")!;
const picker=document.querySelector<HTMLSelectElement>("#sweep")!;
const plots=document.querySelector<HTMLElement>("#plots")!;
let recordings:RecordingCache;
let cache:SweepCache;
watch(()=>ui.limit,n=>recordings?.trim(n));
new ResizeObserver(()=>resize(plots)).observe(plots);
function renderSweep(){
    const settings=current.value?.settings;
    if(visibleSweep.value)draw(plots,visibleSweep.value,settings?.filter_method==="none"?settings.dvdt_threshold:undefined);
}
watch(()=>[ui.dvdt,ui.command,ui.rightAxis],renderSweep);
watch([selection,()=>ui.overlays.slice()],()=>charts.forEach(c=>c.redraw(false)));
document.addEventListener("keydown",e=>{
    if(e.key==="Escape" && spike.value && !ui.home && !document.fullscreenElement &&
        !document.querySelector(":popover-open") && !e.defaultPrevented)
        selectSpike.value?.();
});

function resetSweep(){
    clear();
    selection.value=displayed.value=visibleSweep.value=undefined;
}

async function load(action: () => Promise<void>) {
    local.disabled = demo.disabled = picker.disabled = true;
    report("Loading…");
    try {
        await action();
    } catch (error) {
        report(String(error));
    } finally {
        local.disabled = demo.disabled =  false;
        picker.disabled = !picker.options.length;
    }
}

// Only the latest pending click needs a waveform read.
let pending: (() => Promise<void>) | undefined;
async function navigate(action: () => Promise<void>) {
    pending = action;
    if (local.disabled) return;
    while (pending) {
        const next = pending;
        pending = undefined;
        await load(next);
    }
}

function click(id:string, action:()=>void) {
    document.querySelector<HTMLButtonElement>("#"+id)!.onclick = action;
}
click("fit",fit);

for(const dir of [-1,1]) click(dir<0?"back":"next",()=>{
    const i=picker.selectedIndex+dir;
    if(!picker.disabled && picker.options[i]) {
        picker.selectedIndex=i;
        picker.dispatchEvent(new Event("change"));
    }
});
async function start(source: Source) {
    const result=await browse(source);
    const {data,tables}=result;
    recordings?.trim(0);
    recordings=new RecordingCache(source);
    localSource.value=!!source.file || location.hostname!=="127.0.0.1";
    catalog.value=result;
    selectedRow.value=current.value=undefined;
    ui.collection=source.name || "sanpy2.json";
    ui.home=false;
    ui.panel="";
    resetSweep();
    ui.pool=false;
    picker.replaceChildren();
    await nextTick();
    const byItem = new Map(data.map(row => [row.item_id, row]));
    function apply(value:Selection,fromPool=false,zoom=false){
        const event=visibleSweep.value?.events.find(s=>s.spike_id===value.spike);
        if(value.spike && !event)throw Error("No matching spike");
        selection.value=value;
        sync(value,!fromPool);
        if(event)focusSpike(+event.threshold_s,zoom);
    }
    selectSpike.value=(id,zoom)=>{
        if(selectedRow.value && displayed.value)
            apply({item:selectedRow.value.item_id,sweep:displayed.value,spike:id},false,zoom);
    };
    function choose(row: Row, sweep?: string, spike?: string, fromPool=false) {
        const value={item:row.item_id,sweep:sweep||undefined,spike:spike||undefined};
        if(!local.disabled && selectedRow.value===row && visibleSweep.value &&
            displayed.value===(sweep||picker.options[0]?.value)){
            apply(value,fromPool);
            return;
        }
        navigate(async () => {
            resetSweep();
            if(selectedRow.value!==row || !current.value){
                current.value=undefined;
                selectedRow.value=row;
                picker.replaceChildren();
                report("Reading "+row.item_id+"…");
                const entry=await recordings.get(row,ui.limit);
                current.value=entry.recording;
                cache=entry.cache;
                for(const s of entry.recording.sweeps) picker.add(new Option(String(s.sweep_id)));
            }
            picker.value = sweep || picker.options[0]?.value || "";
            if(pending)return;
            const active=current.value;
            const target=active.sweeps.find(s=>String(s.sweep_id)===picker.value);
            if(!target)throw Error("No matching sweep");
            report("Reading sweep "+picker.value+"…");
            const data=await cache.get(active,target);
            if(pending)return;
            displayed.value=picker.value;
            visibleSweep.value=data;
            const settings=active.settings;
            renderSweep();
            apply(value,fromPool);
            report(data.status+(settings && settings.filter_method!=="none"?" · Raw derivative":""));
        });
    }
    picker.onchange = () => {if(selectedRow.value) choose(selectedRow.value,picker.value)};
    const sync=setupPools(source, tables, point => {
        if (pool.hidden || ui.home) return;
        const row = byItem.get(point.item_id);
        if (row) choose(row, point.sweep_id, point.spike_id,true);
    });
    chooseRow.value=choose;
    report(data.length + " recordings · Select a filename");
}

local.onclick = async () => {
    const browser = window as Window & {showDirectoryPicker?: (options: {mode: "read"}) => Promise<FileSystemDirectoryHandle>};
    if (!browser.showDirectoryPicker) return folder.click();
    try {
        const root = await browser.showDirectoryPicker({mode: "read"});
        await load(() => start(localFolder(root)));
    } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) report(String(error));
    }
};
folder.onchange = () => {
    if (!folder.files?.length) return;
    const source = localFolder(folder.files);
    folder.value = "";
    load(() => start(source));
};
demo.onclick = () => load(() => start({index: new URL("data/sanpy2.json", location.href)}));
report("Open a local collection folder containing sanpy2.json or load the hosted data folder.");

if (location.search === "?demo") demo.click();
