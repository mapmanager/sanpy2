import {color,distance,type Mark} from "./features";
import {selectSpike} from "./workspace";
import {ui,selection} from "./selection";
import uPlot from "uplot";
import {gradient} from "./signals";
import type {traces} from "./reader";

type Data = Awaited<ReturnType<typeof traces>>;
// Derived arrays live only as long as their cached sweep.
const derivatives=new WeakMap<Data,Data["voltage"]>();
function dvdt(data:Data){
    const {x,y}=data.voltage;
    let signal=derivatives.get(data);
    if(!signal){
        signal={x,y:gradient(x,y)};
        derivatives.set(data,signal);
    }
    return signal;
}

export const charts: uPlot[] = [];
// Use one time domain even when command samples extend beyond the response.
let extent:{min:number,max:number};
function setWindow(range:{min:number,max:number}){
    charts.forEach(c=>c.setScale("x",range));
}
export function clear() {
    charts.splice(0).forEach(c => c.destroy());
}
export function fit() {
    if(charts.length)setWindow(extent);
}

export function resize(host:HTMLElement){
    if(!host.clientWidth || !host.clientHeight)return;
    const total=host.clientHeight;
    const vm=charts.length===1?total:Math.round(total*(charts.length===3 ? .46 : .6));
    const derivative=charts.length===3?Math.floor((total-vm)*.45):total-vm;
    const heights=[vm,derivative,total-vm-derivative];
    charts.forEach((c,i)=>c.setSize({width:host.clientWidth,height:heights[i]}));
}

export function focusSpike(time:number,zoom:boolean){
    const chart=charts[0];
    if(!chart)return;
    const {min,max}=chart.scales.x;
    if(!zoom && min!<=time && time<=max!)return;
    const {min:start,max:end}=extent;
    const width=Math.min(end-start,zoom ? .02 : max!-min!);
    const left=Math.max(start,Math.min(end-width,time-width*.35));
    setWindow({min:left,max:left+width});
}

export function draw(host: HTMLElement, data: Data, threshold?: number) {
    // Navigation clears the charts first. Only layout changes retain the time window.
    const {min,max}=charts[0]?.scales.x??{};
    clear();
    const {voltage, current, markers, epochs} = data;
    const x = voltage.x;
    extent={min:x[0],max:x.at(-1)!};
    const derivative=ui.dvdt || ui.rightAxis==="dvdt"?dvdt(data):null;
    const traces={vm:voltage,dvdt:derivative,command:current};
    const labels={vm:"Vm (mV)",dvdt:"dV/dt (mV/ms)",command:"Command (pA)"};
    const right=ui.rightAxis && traces[ui.rightAxis]?ui.rightAxis:"";
    const rightSize=54,rightLabel=22;
    const panels:(keyof typeof traces)[]=["vm"];
    if(ui.dvdt)panels.push("dvdt");
    if(ui.command && current)panels.push("command");
    function panel(kind:keyof typeof traces) {
        const signal=traces[kind]!,label=labels[kind];
        const extra=kind==="vm" && right?right:"";
        const stroke=()=>ui.dark?"#6bd4d9":"#10687b";
        const accent=()=>ui.dark?"#ffba69":"#a04908";
        const series:uPlot.Series[]=[{}, {label,stroke,width:1.25,points:{show:false}}];
        let values:uPlot.AlignedData=[signal.x,signal.y];
        const hits:Mark[]=[];
        const axis={stroke:()=>ui.dark?"#bacbd6":"#304354",grid:{stroke:()=>ui.dark?"#293540":"#e1e8ed"}};
        const axes:uPlot.Axis[]=[
            {...axis,show:kind===panels.at(-1),label:"Time (s)",size:24,labelSize:18},
            {...axis,label,size:60,labelSize:24}
        ];
        if(extra){
            const trace=traces[extra]!;
            // Join on actual timestamps when command and response use different clocks.
            values=trace.x===x?[x,signal.y,trace.y]:uPlot.join([values,[trace.x,trace.y]]);
            series.push({label:labels[extra],scale:extra,stroke:accent,width:1,points:{show:false}});
            axes.push({scale:extra,side:1,label:labels[extra],stroke:accent,grid:{show:false},size:rightSize,labelSize:rightLabel});
        }
        const chart = new uPlot({
            width: host.clientWidth, height: 180,
            scales:{x:{time:false}}, legend:{show:false},
            cursor:{bind:{dblclick:()=>()=>null},sync:{key:"review"},drag:{x:true,y:false,dist:4}},
            // Match the time axis inset on all panels, including those without labels.
            axes,series,padding:[null,right?(extra?0:rightSize+rightLabel):26,null,null],
            hooks:{draw:[u=>{
                const ctx=u.ctx, b=u.bbox, ratio=devicePixelRatio;
                const px=(v:number)=>u.valToPos(v,"x",true);
                const py=(v:number,scale="y")=>u.valToPos(v,scale,true);
                ctx.save();
                ctx.beginPath(); ctx.rect(b.left,b.top,b.width,b.height); ctx.clip();
                if(ui.overlays.includes("epochs")) for(const e of epochs){
                    const left=px(e.start_s), right=px(e.stop_s);
                    ctx.fillStyle=e.role==="stim"?"#26b68b17":e.role==="seal_test"?"#427aea22":"#00000000";
                    ctx.fillRect(left,b.top,right-left,b.height);
                    ctx.fillStyle=ui.dark?"#a1b5c5":"#516779";
                    for(const edge of [left,right]) ctx.fillRect(edge,b.top,ratio,b.height);
                    ctx.textAlign="left"; ctx.font=12*ratio+"px system-ui";
                    if(kind==="vm" && right-left>ctx.measureText(e.role).width+8*ratio)
                        ctx.fillText(e.role,left+4*ratio,b.top+14*ratio);
                }
                if((kind==="dvdt" || extra==="dvdt") && ui.overlays.includes("threshold") && threshold!=null){
                    ctx.fillStyle="#de4924";ctx.fillRect(b.left,py(threshold,extra||"y"),b.width,ratio);
                }
                hits.length=0;
                for(const m of markers){
                    if((m.signal!==kind && m.signal!==extra) || !ui.overlays.includes(m.key))continue;
                    const active=m.id===selection.value?.spike;
                    const scale=m.signal===kind?"y":m.signal;
                    const point={...m,x:px(m.x),y:py(m.y,scale)};
                    ctx.beginPath();
                    ctx.fillStyle=ctx.strokeStyle=color(m.key,ui.dark);
                    if(m.x2!==undefined && m.y2!==undefined){
                        point.x2=px(m.x2);point.y2=py(m.y2,scale);
                        ctx.moveTo(point.x,point.y);ctx.lineTo(point.x2,point.y2);
                        ctx.lineWidth=(active?4:2)*ratio;ctx.stroke();
                    }else{
                        ctx.arc(point.x,point.y,(active?5:3)*ratio,0,2*Math.PI);
                        ctx.fill();
                        if(active){
                            ctx.strokeStyle=ui.dark?"white":"black";
                            ctx.lineWidth=2*ratio;ctx.stroke();
                        }
                    }
                    hits.push(point);
                }
                ctx.restore();
            }]}
        },values,host);
        charts.push(chart);
        let start:PointerEvent|undefined;
        chart.over.onpointerdown=e=>{start=e};
        chart.over.onclick=e=>{
            if(!start || Math.hypot(e.clientX-start.clientX,e.clientY-start.clientY)>4)return;
            const rect=chart.over.getBoundingClientRect(),b=chart.bbox;
            const x=b.left+(e.clientX-rect.left)*b.width/rect.width;
            const y=b.top+(e.clientY-rect.top)*b.height/rect.height;
            let id:string|undefined,best=7*devicePixelRatio;
            for(const hit of hits){
                const d=distance(x,y,hit);
                if(d<best){best=d;id=hit.id}
            }
            if(id || selection.value?.spike)selectSpike.value?.(id,e.detail===2);
        };
        chart.over.onwheel=e=>{
            e.preventDefault();
            const {min,max}=chart.scales.x;
            const delta=Math.sign(e.deltaY||e.deltaX)*(max!-min!)*0.08;
            const shift=Math.max(x[0]-min!,Math.min(x.at(-1)!-max!,delta));
            setWindow({min:min!+shift,max:max!+shift});
        };
    }
    panels.forEach(panel);
    resize(host);
    setWindow(min!=null && max!=null?{min,max}:extent);
}
