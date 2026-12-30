// Run against the same static site as the UI, with no browser or Python imports.
import {browse, select, traces} from "./reader";

const url = new URL("http://127.0.0.1:8764/data/sanpy2.json");
const {data, columns} = await browse({index: url});
if (!data.length || !columns.filename) throw Error("Expected a populated collection");
for (const row of data) {
    const recording = await select({index: url}, row);
    const sweep = recording.sweeps.at(-1);
    if (!sweep) throw Error("Missing sweep");
    const {voltage, current, status} = await traces(recording, sweep);
    if (!voltage.x.length || recording.spikes.length !== Number(row.spike_count))
        throw Error("Empty trace or inconsistent spike count");
    console.log(row.filename, "sweep", sweep.sweep_id, "voltage", voltage.y.length,
        "current", current?.y.length, status);
}
