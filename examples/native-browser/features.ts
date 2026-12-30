import type {Row} from "./reader";

type Plot={signal:"vm"|"dvdt",x:string,y:string} &
    ({geometry:"point"}|{geometry:"segment",x2:string,y2:string});
type Field={gui_axis_label?:string,title:string,description:string,gui_category:string,
    units?:string,feature_group?:string,plots?:Plot[]};
export type Fields=Record<string,Field>;
export type Mark={id:string,key:string,signal:Plot["signal"],x:number,y:number,x2?:number,y2?:number};
export const defaults=["epochs","threshold","threshold_mv","peak_mv","upstroke_dvdt","hw50_s"];

// A width and its endpoints share a control, but each geometry stands alone.
function control(name:string){
    return name.replace(/(hw\d+)_(rising|falling)_s$/,"$1_s");
}
export function controls(fields:Fields){
    const groups=new Map<string,Map<string,Field>>();
    for(const [name,field] of Object.entries(fields)){
        if(!field.plots?.length) continue;
        const key=control(name),group=field.feature_group || "Other";
        if(!groups.has(group)) groups.set(group,new Map());
        groups.get(group)!.set(key,fields[key]??field);
    }
    return groups;
}
export function marks(fields:Fields,rows:Row[]){
    const result:Mark[]=[];
    for(const [name,field] of Object.entries(fields)){
        for(const p of field.plots??[]) for(const row of rows){
            const value=(k:string)=>row[k]?.trim()?Number(row[k]):NaN;
            const mark:Mark={id:row.spike_id,key:control(name),signal:p.signal,x:value(p.x),y:value(p.y)};
            if(!Number.isFinite(mark.x)||!Number.isFinite(mark.y)) continue;
            if(p.geometry==="segment"){
                mark.x2=value(p.x2);mark.y2=value(p.y2);
                if(!Number.isFinite(mark.x2)||!Number.isFinite(mark.y2)) continue;
            }
            result.push(mark);
        }
    }
    return result;
}
export function distance(x:number,y:number,m:Mark){
    const dx=(m.x2??m.x)-m.x,dy=(m.y2??m.y)-m.y;
    const t=Math.min(1,Math.max(0,((x-m.x)*dx+(y-m.y)*dy)/(dx*dx+dy*dy||1)));
    return Math.hypot(x-m.x-t*dx,y-m.y-t*dy);
}
export function label(field:Field){
    return field.gui_axis_label || field.title.replace(/ (S|Mv|Hz|Dvdt)$/,suffix=>suffix===" Dvdt"?" dV/dt":"");
}
export function display(key:string,field:Field,raw:string){
    if(!raw) return "—";
    if(!field.units) return raw;
    const ms=field.units==="s" && /(?:hw\d+|latency|isi)_s$/.test(key);
    const n=Number(raw)*(ms?1000:1);
    return Number(n.toPrecision(7))+" "+(ms?"ms":field.units);
}
const colors:Record<string,string[]>={threshold_mv:["#ff785d","#bf3718"],peak_mv:["#81afff","#2362ce"],
    upstroke_dvdt:["#f9cf62","#926100"],downstroke_dvdt:["#bb98ff","#603aba"],
    trough_mv:["#71df98","#167342"],fast_ahp_mv:["#ff98ca","#af276e"]};
export function color(key:string,dark:boolean){
    return (colors[key]??["#fba86d","#a64405"])[dark?0:1];
}
