// Start the static server first. Use hosted CG562 or supply local collection paths.
import {chromium} from "playwright-core";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import Papa from "papaparse";

// Compare the UI with the selected export, since measurement diagnostics evolve.
async function issueCount(path, pageUrl) {
    async function read(relative) {
        if (path) return readFile(resolve(path, relative), "utf8");
        const response = await fetch(new URL(relative, new URL("data/", pageUrl)));
        assert.ok(response.ok, `${relative}: HTTP ${response.status}`);
        return response.text();
    }
    const index = JSON.parse(await read("sanpy2.json"));
    const csv = await read(index.tables.pooled_issues.path);
    const {data, errors} = Papa.parse(csv, {header: true, skipEmptyLines: true});
    assert.deepEqual(errors, []);
    return data.length;
}

const paths = process.argv.slice(2);
if (!paths.length) paths.push(null);
const browser = await chromium.launch(process.env.CHROME_BIN ? {executablePath: process.env.CHROME_BIN} : {channel: "chrome"});
const page = await browser.newPage();
page.setDefaultTimeout(15000);
const requests = [];
page.on("request", r => requests.push(r.url()));
page.on("pageerror", console.error);
try {
    // The native OS dialog cannot be automated. Use real browser File objects.
    await page.addInitScript(() => {window.showDirectoryPicker = undefined;});
    for (const path of paths) {
        await page.goto(process.env.BROWSER_URL ?? "http://127.0.0.1:8764/");
        if (path) {
            const chosen = page.waitForEvent("filechooser");
            await page.click("#open");
            await (await chosen).setFiles(resolve(path));
        } else await page.click("#demo");
        await page.waitForFunction(() => document.querySelector("#status").textContent.startsWith("3 recordings"));
        await page.locator("#catalog th").first().click({button:"right"});
        assert.ok(await page.locator("th").count() > 20);
        await page.keyboard.press("Escape");
        for (const [name, count] of [["1gadmzr", 13], ["1xthtn", 27], ["mqatfe", 19]]) {
            await page.getByRole("button", {name: new RegExp(name)}).click();
            await page.waitForSelector("#sweep:enabled");
            await page.selectOption("#sweep", "15");
            await page.waitForFunction(n => document.querySelector("#status").textContent
                .includes(n + " spike thresholds"), count);
            assert.equal(await page.locator("#plots canvas").count(), 3);
            console.log(await page.innerText("#status"));
        }
        await page.click("#pooled");
        const workspace = page.locator("nice-pool");
        async function follow(id, expected) {
            await workspace.evaluate((widget, primaryRowId) => {
                widget.dispatchEvent(new CustomEvent("nicepool-selection-change", {
                    detail: {primaryRowId, selectedRowIds: [primaryRowId]}
                }));
            }, id);
            await page.waitForFunction(text => document.querySelector("#selection").textContent.includes(text), expected);
        }
        const issues = await issueCount(path, page.url());
        for (const [name, n] of Object.entries({file:3, sweeps:45, passive:65, epochs:225, qc:45, fi_steps:45, fi:3, issues, spikes:216})) {
            await page.selectOption("#pool-table", "pooled_" + name);
            await page.waitForFunction(() => !document.querySelector("#reload").disabled);
            assert.equal(await page.innerText("#pool-status"), n ? n + " rows" : "No rows for this table");
            if (!n) continue;
            await page.waitForSelector("nice-pool");
            const current = await page.locator("nice-pool").evaluate(w => w.getState());
            assert.equal(current.plots.length, 4);
            assert.ok(current.plots.every(plot => !plot.showHover));
            assert.ok(await page.locator("nice-pool").evaluate(w => w.getControlsCollapsed()));
            assert.ok(await page.getByRole("button", {name: "Restore plots"}).isEnabled());
            if (name === "passive") assert.equal(current.plots[0].preFilters.role, "seal_test");
            if (name === "fi") assert.equal(current.plots[0].groupColumn, "item_id");
            if (name === "qc") await follow("R000003:S10", "R000003 · Sweep 10");
            if (name === "fi") await follow("R000002", "R000002 · Sweep 1");
            if (name === "spikes") await follow("R000001:S9:P0", "Spike 0");
            console.log(name, n);
        }
        const state = await workspace.evaluate(widget => {
            const next = widget.getState();
            next.layout = "1x2";
            next.plots[0].preFilters = {sweep_id: 8};
            widget.setState(next);
            return next;
        });
        for (const [name, n] of [["sweeps", 45], ["spikes", 216]]) {
            await page.selectOption("#pool-table", "pooled_" + name);
            await page.waitForFunction(() => !document.querySelector("#reload").disabled);
            assert.equal(await page.innerText("#pool-status"), n + " rows");
        }
        assert.deepEqual(await workspace.evaluate(widget => widget.getState()), state);
        await page.click("#reload");
        await page.waitForFunction(() => document.querySelector("#pool-status").textContent === "216 rows");
        assert.deepEqual(await workspace.evaluate(widget => widget.getState()), state);
        await page.getByRole("button", {name: "Restore plots"}).click();
        assert.equal(await workspace.evaluate(widget => widget.getState().layout), "2x2");
    }
    if (paths[0]) assert(!requests.some(url => /\.nwb|\.csv|\.json|\.zarr/.test(url)));
} catch (error) {
    console.error(await page.innerText("#status"), await page.innerText("#pool-status"));
    throw error;
} finally {
    await browser.close();
}
