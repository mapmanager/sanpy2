// Resolve links from the declaring document. Never fetch the original source locator.
import {marks,type Fields} from "./features";
import Papa from "papaparse";
import {read, relative, type Source} from "./source";
import {openNwb, zarrSignals, type Sweep} from "./waveforms";

export type Table = {nicepool_state_path?: string | null, path: string, schema_path: string};
type Collection = {layout_version:number, sanpy2_version:string, kind: "collection", tables: Record<string, Table>};
type Recording = {attributes_path:string, schema_paths:Record<string,string>, nwb_path: string | null, nwb_identifier: string | null, waveform_backend: "nwb" | "zarr", kind: "recording", recording_id: string, sweeps: Sweep[],
    runs: {run_id: string, schema_paths: Record<string,string>, attributes_path: string, results_schema_version: number, tables: {spikes: Table, sweeps: Table, issues?: Table}}[]};
export type Column = {type?:string, anyOf?:{type?:string}[], title: string, description: string, gui_visible_by_default: boolean};
export type Row = Record<string, string>;

async function index(source: Source, url: URL): Promise<Collection | Recording> {
    const doc = JSON.parse(await read(source, url));
    if (doc.format !== "sanpy2" || doc.layout_version !== 2 || doc.csv_null !== "")
        throw Error("Unsupported native format");
    return doc;
}

// Keep CSV strings for display, including leading zeros. Only convert plot fields.
export async function rows(source: Source, url: URL) {
    const result = Papa.parse<Row>(await read(source, url), {header: true, skipEmptyLines: true});
    if (result.errors.length) throw Error(result.errors[0].message);
    return result.data;
}

export async function browse(source: Source) {
    const url = source.index;
    const doc = await index(source, url);
    if (doc.kind !== "collection") throw Error("Expected a collection");
    const table = doc.tables.collection;
    const [data, schema] = await Promise.all([
        rows(source, relative(url, table.path)), read(source, relative(url, table.schema_path))
    ]);
    const columns: Record<string, Column> = JSON.parse(schema).properties;
    const ids = new Set<string>();
    for (const row of data) {
        if (!row.recording_id || row.run_id === undefined || !row.discovery_path || ids.has(row.recording_id))
            throw Error("Missing or duplicate recording link");
        ids.add(row.recording_id);
    }
    return {data, columns, tables: doc.tables,version:doc.sanpy2_version,layout:doc.layout_version};
}

export async function select(source: Source, row: Row) {
    const url = relative(source.index, row.discovery_path);
    const doc = await index(source, url);
    if (doc.kind !== "recording" || doc.recording_id !== row.recording_id)
        throw Error("Recording ID mismatch");
    const run = doc.runs.find(r => r.run_id === row.run_id);
    let spikes: Row[] = [];
    let fields:Fields={};
    let issueRows:Promise<Row[]>|undefined;
    function issues(){
        const table=run?.tables.issues;
        if(!table) return Promise.resolve<Row[]>([]);
        return issueRows ??= rows(source,relative(url,table.path))
            .catch(error=>{issueRows=undefined;throw error});
    }
    const outcomes = new Map<string, Row>();
    if (row.run_id) {
        if (!run) throw Error("Selected run is missing");
        if (run.results_schema_version !== 15)
            throw Error("Expected native schema 15");
        const [events, results, schema] = await Promise.all([
            rows(source, relative(url, run.tables.spikes.path)),
            rows(source, relative(url, run.tables.sweeps.path)),
            read(source,relative(url,run.tables.spikes.schema_path))
        ]);
        const succeeded = results.filter(s => s.detection_status === "ok").length;
        const failed = results.filter(s => s.detection_status === "failed").length;
        const excluded = results.filter(s => s.detection_status === "excluded").length;
        const coverage = succeeded ? (failed ? "partial" : "complete") : (failed ? "failed" : "not_run");
        if (row.spike_count !== (succeeded ? String(events.length) : "") ||
            row.detection_coverage !== coverage || row.detection_excluded_count !== String(excluded) ||
            row.detection_success_count !== String(succeeded) || row.detection_failure_count !== String(failed))
            throw Error("Inconsistent detection summary");
        spikes = events;
        fields=JSON.parse(schema).properties;
        for (const result of results) outcomes.set(result.sweep_id, result);
        if (run.tables.issues && results.some(s => ["failed", "excluded"].includes(s.detection_status))) {
            for (const issue of await issues()) {
                const sweep = outcomes.get(issue.sweep_id);
                if (sweep && issue.owner === "sweep" &&
                    ["detection_failed", "truncated_voltage_response"].includes(issue.code))
                    sweep.error = issue.description;
            }
        }
        if (outcomes.size !== doc.sweeps.length || results.length !== outcomes.size ||
            doc.sweeps.some(s => !outcomes.has(String(s.sweep_id)))) throw Error("Invalid sweep results");
    } else if (row.spike_count || row.detection_success_count || row.detection_failure_count ||
               row.detection_excluded_count || row.detection_coverage !== "not_run") {
        throw Error("Analysis summary has no selected run");
    }
    let nwb;
    if (doc.waveform_backend === "nwb") {
        if (!doc.nwb_path || !doc.nwb_identifier) throw Error("Missing NWB link");
        nwb = openNwb(source, relative(url, doc.nwb_path), doc.nwb_identifier, doc.sweeps);
    } else if (doc.waveform_backend !== "zarr") throw Error("Unknown waveform backend");
    const settings = run && JSON.parse(await read(source, relative(url, run.attributes_path))).attributes.settings.detection;
    let attributes:Promise<Record<string,Record<string,unknown>>>|undefined;
    const metadataPath=doc.attributes_path;
    function metadata(){
        return attributes ??= read(source,relative(url,metadataPath)).then(raw=>JSON.parse(raw).attributes)
            .catch(error=>{attributes=undefined;throw error});
    }
    return {fields,issues,source,url,metadata,schemas:doc.schema_paths,backend:doc.waveform_backend,settings, schema:run?.schema_paths.detection_parameters, sweeps: doc.sweeps, spikes, outcomes, nwb};
}

export type Epoch = {role: string, start_s: number, stop_s: number, epoch_id: number};

export class SweepCache {
    private entries = new Map<string, Awaited<ReturnType<typeof traces>>>();
    async get(recording: Awaited<ReturnType<typeof select>>, sweep: Sweep) {
        const key = recording.url.href + "#" + sweep.sweep_id;
        const data = this.entries.get(key) ?? await traces(recording, sweep);
        this.entries.delete(key);
        this.entries.set(key, data);
        if (this.entries.size > 4) this.entries.delete(this.entries.keys().next().value!);
        return data;
    }
}

export async function traces(recording: Awaited<ReturnType<typeof select>>, sweep: Sweep) {
    const {source, url, spikes, nwb} = recording;
    const metadata=read(source,relative(url,sweep.attributes_path)).then(text=>JSON.parse(text).attributes);
    const [{voltage,current},attrs]=await Promise.all([
        nwb ? metadata.then(a=>nwb.read(sweep.sweep_id,a.nwb_source)) : zarrSignals(source,url,sweep),
        metadata
    ]);
    const epochs: Epoch[]=attrs.epochs.epochs;
    const events=spikes.filter(s=>s.sweep_id===String(sweep.sweep_id));
    for(const s of events){
        if([s.threshold_s,s.threshold_mv].some(v=>!v?.trim()||!Number.isFinite(+v)))
            throw Error("Invalid spike coordinates");
    }
    const result = recording.outcomes.get(String(sweep.sweep_id));
    let status = "No analysis selected";
    if (result && ["failed", "excluded", "not_requested"].includes(result.detection_status)) {
        if (events.length || result.spike_count) throw Error("Unexpected spike results");
        status = result.detection_status === "failed" ? "Detection failed" :
            result.detection_status === "excluded" ? "Sweep excluded" : "Spike detection not requested";
        if (result.error) status += " · " + result.error;
    } else if (result) {
        if (result.detection_status !== "ok" || result.spike_count !== String(events.length))
            throw Error("Invalid sweep status or spike count");
        status = events.length ? events.length + (events.length === 1 ? " spike threshold" : " spike thresholds") : "0 spikes detected";
    }
    return {voltage, current, events, markers:marks(recording.fields,events), status, epochs};
}

export type Selected = Awaited<ReturnType<typeof select>>;

// Each recording owns its worker, range cache and four recent decoded sweeps.
export class RecordingCache {
    private entries=new Map<string,{recording:Selected,cache:SweepCache}>();
    constructor(private source:Source){}
    trim(limit:number){
        while(this.entries.size>limit){
            const key=this.entries.keys().next().value!;
            this.entries.get(key)!.recording.nwb?.close();
            this.entries.delete(key);
        }
    }
    async get(row:Row,limit:number){
        const key=row.recording_id;
        const entry=this.entries.get(key) ?? {recording:await select(this.source,row),cache:new SweepCache()};
        this.entries.delete(key);
        this.entries.set(key,entry);
        this.trim(limit);
        return entry;
    }
}
