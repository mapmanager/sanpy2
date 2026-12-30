import {defaults} from "./features";
import {reactive,computed,shallowRef} from "vue";
import type {Row} from "./reader";

// An implicit first sweep is for display only. Only explicit IDs narrow the pool.
export type Selection = {item: string, sweep?: string, spike?: string};

export function matchingRows(rows: Iterable<Row>, selection: Selection) {
    const ids: string[] = [];
    for (const row of rows) {
        if (row.item_id !== selection.item) continue;
        if (selection.sweep && row.sweep_id && row.sweep_id !== selection.sweep) continue;
        if (selection.spike && row.spike_id && row.spike_id !== selection.spike) continue;
        ids.push(row.row_id);
    }
    return ids;
}

export const ui=reactive({home:true,dark:true,panel:"",pool:false,limit:2,collection:"",status:"",
    dvdt:true,command:true,rightAxis:"" as ""|"dvdt"|"command",
    overlays:[...defaults]});
export const selection=shallowRef<Selection>();
export const displayed=shallowRef<string>();
export const caption=computed(()=>{
    const s=selection.value;
    return s?[s.item,"Sweep "+displayed.value,s.spike && "Spike "+s.spike].filter(Boolean).join(" · "):"";
});
export function status(text:string) {
    ui.status = text;
}
