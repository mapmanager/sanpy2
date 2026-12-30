import {ui,matchingRows,status as report,type Selection} from "./selection";
import {type Row, rows, type Table} from "./reader";
import {read, relative, type Source} from "./source";

type Field = {type?: string, $ref?: string, anyOf?: Field[], gui_axis_label?: string,
    title: string, units?: string, gui_category?: string};
type Input = ReturnType<typeof dataset>;
type Workspace = HTMLElement & {setTheme(theme:"dark"|"light"):void,setData(data: Input): void, replaceData(data: Input): void,
    setSelection(value:{primaryRowId:string|null,selectedRowIds:string[]}):void,
    setControlsCollapsed(collapsed: boolean): void,
    setNicePoolPresets(presets: {schemaVersion: 1, name: string, state: unknown}[]): void,
    applyNicePoolPreset(name: string): void,
    getState(): unknown, setState(state: unknown): void};

const filters = ["item_id", "animal_id", "slice_id", "cell_id", "genotype", "condition",
    "treatment", "user_1", "user_2", "user_3", "detection_coverage", "sweep_id", "detection_status",
    "owner", "code", "severity", "included_in_fi_fit", "role", "waveform_type"];

function axisLabel(name: string, field: Field) {
    const labels: Record<string, string> = {
        start_s: "Start", stop_s: "Stop", height_mv: "Height", item_id: "Recording",
        pre_rms_mv: "Pre RMS", post_rms_mv: "Post RMS", delta_vm_mv: "Post − pre mean",
        delta_rms_mv: "Post − pre RMS", sweep_id: "Sweep", spike_id: "Spike",
        fi_r_squared: "FI R²", fi_slope_hz_per_pa: "FI slope", observed_rheobase_pa: "Rheobase",
        first_last_frequency_ratio: "First / last frequency", first_second_frequency_ratio: "First / second frequency",
        first_spike_latency_s: "First spike latency", delta_current_pa: "Current step",
        max_frequency_hz: "Maximum frequency", resting_mv: "Resting Vm", tau_fit_rmse_mv: "Tau fit RMSE",
        input_resistance_mohm: "Input resistance", frequency_hz: "Frequency"
    };
    const label = labels[name] || field.gui_axis_label || field.title || name;
    const units = field.units;
    if (!units || units === "ratio" || label.endsWith(")") || label.toLowerCase().endsWith(" " + units.toLowerCase()))
        return label;
    return label + " (" + units + ")";
}

// Decode by schema so IDs such as "001" never become numeric.
function dataset(data: Record<string, string>[], schema: {properties: Record<string, Field>, $defs?: Record<string, Field>}) {
    const columns = Object.entries(schema.properties).map(([name, field]) => {
        const value = field.anyOf?.find(v => v.type !== "null") ?? field;
        const type = value.$ref ? schema.$defs?.[value.$ref.split("/").pop()!].type : value.type;
        return {name, type: type === "integer" ? "number" : type,
            categorical: filters.includes(name) || undefined,
            category: field.gui_category, axis_label: axisLabel(name, field)};
    });
    const preFilterColumns = filters.filter(name => Object.hasOwn(schema.properties, name)
        && data.some(row => row[name] !== ""));
    return {preFilterColumns, rowIdColumn: "row_id", schema: columns, rows: data.map(row =>
        Object.fromEntries(columns.map(({name, type}) => {
            const raw = row[name];
            return [name, raw === "" ? null : type === "number" ? Number(raw)
                : type === "boolean" ? raw.toLowerCase() === "true" : raw];
        })))};
}

let generation = 0;
export function setupPools(source: Source, tables: Record<string, Table>, onSelect: (row: Row) => void) {
    ++generation;
    const picker = document.querySelector<HTMLSelectElement>("#pool-table")!;
    const refresh = document.querySelector<HTMLButtonElement>("#reload")!;
    const status = document.querySelector("#pool-status")!;
    const host = document.querySelector("#workspace")!;
    // Scope workspaces to this opening of this collection.
    const states = new Map<string, unknown>();
    let active = "";
    let byId = new Map<string, Row>();
    let selection:Selection|undefined;
    let applying=false;
    function sync(value?:Selection, publish=true){
        selection=value;
        const widget=host.querySelector<Workspace>("nice-pool");
        if(!widget || !value || !publish) return;
        const ids=matchingRows(byId.values(),value);
        applying=true;
        try {widget.setSelection({primaryRowId:ids[0] ?? null,selectedRowIds:ids})}
        finally {applying=false}
    }
    const names = Object.keys(tables).filter(k => k.startsWith("pooled_"));
    document.querySelector<HTMLElement>("#pool")!.hidden = !names.length;
    picker.replaceChildren(new Option("Choose a table", ""), ...names.map(k => new Option(k.slice(7), k)));
    host.replaceChildren();
    status.textContent = "";
    refresh.disabled = true;

    async function show(replace: boolean) {
        const token = ++generation;
        const link = tables[picker.value];
        refresh.disabled = true;
        const widget = host.querySelector<Workspace>("nice-pool");
        if (widget && active) states.set(active, widget.getState());
        if (!replace) host.replaceChildren();
        status.textContent = link ? "Loading…" : "";
        if (!link) {report("");return}
        report("Loading "+picker.value.slice(7)+"…");
        try {
            const [data, json] = await Promise.all([
                rows(source, relative(source.index, link.path)),
                read(source, relative(source.index, link.schema_path)),
                // @ts-expect-error The sibling's standalone element has no declaration file.
                import("../../../mapmanager-web-components/packages/nicepool/dist-element/nicepool-element.js")
            ]);
            if (token !== generation) return;
            if (!data.length) {
                host.replaceChildren();
                status.textContent = "No rows for this table";
                return;
            }
            const input = dataset(data, JSON.parse(json));
            byId = new Map(data.map(row => [row.row_id, row]));
            const current = host.querySelector<Workspace>("nice-pool");
            let warning = "";
            if (current) current.replaceData(input);
            else {
                const widget = document.createElement("nice-pool") as Workspace;
                widget.addEventListener("nicepool-selection-change", event => {
                    const id = (event as CustomEvent).detail.primaryRowId;
                    const row = id == null ? undefined : byId.get(id);
                    if (!applying && row) onSelect(row);
                });
                host.append(widget);
                widget.setTheme(ui.dark?"dark":"light");
                widget.addEventListener("nicepool-theme-change",event=>{ui.dark=(event as CustomEvent).detail==="dark"});
                widget.setControlsCollapsed(true);
                widget.setData(input);
                active = picker.value;
                try {
                    if (link.nicepool_state_path) {
                        const saved = await read(source, relative(source.index, link.nicepool_state_path));
                        if (token !== generation) return;
                        const name = "SanPy2 — " + active.slice(7).replaceAll("_", " ");
                        widget.setNicePoolPresets([{schemaVersion: 1, name, state: JSON.parse(saved)}]);
                        widget.applyNicePoolPreset(name);
                    }
                    if (states.has(active)) widget.setState(states.get(active));
                } catch (error) {
                    if (token !== generation) return;
                    states.delete(active);
                    warning = " · Using widget defaults: " + String(error);
                }
            }
            sync(selection);
            status.textContent = data.length + " rows" + warning;
        } catch (error) {
            if (token === generation) status.textContent = String(error);
        } finally {
            if (token === generation) {refresh.disabled = false;report(status.textContent ?? "")}
        }
    }
    picker.onchange = () => show(false);
    refresh.onclick = () => show(true);
    return sync;
}

export function refreshTheme(){
    document.querySelector<Workspace>("nice-pool")?.setTheme(ui.dark?"dark":"light");
}
