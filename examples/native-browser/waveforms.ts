import {open, openIndexed, type Sweep as NwbSweep} from "@mapmanager/nwb-reader";
import * as zarr from "zarrita";
import {relative, type Source} from "./source";

type Link = {path: string, units: string};
export type Sweep = {attributes_path: string, sweep_id: number, arrays: Record<string, Link>};

type SavedSource = {response_name:string, response_start_sample:number, response_sample_count:number,
    current_calibration?:{series_name:string}};

// Resolve the saved series only when the first uncached sweep is requested.
export function openNwb(source:Source,url:URL,identifier:string,sweeps:Sweep[]){
    let session: Awaited<ReturnType<typeof openIndexed>> | undefined;
    let fallback: Awaited<ReturnType<typeof open>> | undefined;
    function close(){session?.close();fallback?.close();session=fallback=undefined}
    const input=()=>source.file ? source.file(url) : url;
    async function verify(reader: NonNullable<typeof session> | NonNullable<typeof fallback>){
        if((await reader.readMetadata()).identifier!==identifier) throw Error("NWB identifier mismatch");
    }
    return {close, async read(id:number, ref?:SavedSource){
        try {
            const command=ref?.current_calibration?.series_name;
            if(ref?.response_name && command && ref.response_start_sample===0){
                if(!session){
                    session=await openIndexed(await input(),{cacheSize:0});
                    await verify(session);
                }
                const sweep=await session.readSweep({response:ref.response_name,command,sweepNumber:id});
                if(sweep.response.samples.length!==ref.response_sample_count) throw Error("NWB response length mismatch");
                return signals(sweep);
            }
            if(!fallback){
                fallback=await open(await input(),{cacheSize:0});
                await verify(fallback);
            }
            const refs=fallback.listSweeps();
            const ids=new Map(refs.map(r=>[r.sweepNumber,r.id]));
            if(refs.length!==sweeps.length || ids.size!==refs.length || sweeps.some(s=>!ids.has(s.sweep_id)))
                throw Error("NWB sweep mismatch");
            return signals(await fallback.readSweep(ids.get(id)!));
        } catch(error){close();throw error}
    }};
}

function signals({response,command}:NwbSweep) {
    if (response.unit !== "V" || (command && command.unit !== "A")) throw Error("Expected current clamp");
    const origin = response.timeSeconds[0];
    const signal = (trace: typeof response, scale: number) => ({
        x: Array.from(trace.timeSeconds, t => t - origin),
        y: Array.from(trace.samples, v => v * scale)
    });
    return {voltage: signal(response, 1e3), current: command ? signal(command, 1e12) : null};
}

export async function zarrSignals(source: Source, base: URL, sweep: Sweep) {
    async function samples(link: Link, units: string) {
        if (link.units !== units) throw Error("Unexpected signal units");
        const url = relative(base, link.path + "/");
        const file = source.file;
        const store = file ? {
            async get(key: string) {
                try {
                    const chunk = await file(relative(url, key.slice(1)));
                    return new Uint8Array(await chunk.arrayBuffer());
                } catch (error) {
                    if (error instanceof DOMException && error.name === "NotFoundError") return undefined;
                    throw error;
                }
            }
        } : new zarr.FetchStore(url.href);
        const array = await zarr.open.v3(store, {kind: "array"});
        if (array.shape.length !== 1 || array.dtype !== "float64") throw Error("Expected 1D float64");
        const chunk = await zarr.get(array);
        return Array.from(chunk.data as Float64Array);
    }
    async function pair(time: Link, values: Link, units: string) {
        const [x, y] = await Promise.all([samples(time, "s"), samples(values, units)]);
        if (x.length !== y.length) throw Error("Mismatched signal lengths");
        return {x, y};
    }
    const a = sweep.arrays;
    const [voltage, current] = await Promise.all([
        pair(a.voltage_time_s, a.voltage_mv, "mV"),
        a.current_pa || a.current_time_s ? pair(a.current_time_s, a.current_pa, "pA") : null
    ]);
    return {voltage, current};
}
