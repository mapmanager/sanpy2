import {chromium} from "playwright-core";
import assert from "node:assert/strict";
const browser=await chromium.launch(process.env.CHROME_BIN ? {executablePath:process.env.CHROME_BIN} : {channel:"chrome"});
try {
 const p=await browser.newPage();
 p.setDefaultTimeout(6000);
 const requests=[], ranges=[];
 p.on("response",r=>{if(r.url().endsWith(".nwb")) ranges.push(r.status())});
 p.on("pageerror",console.error);
 p.on("request",r=>{if(r.url().includes("/data/")) requests.push(r.url())});
 await p.goto(process.env.BROWSER_URL ?? "http://127.0.0.1:5173/?demo");
 const status=p.locator("#status");
 await status.filter({hasText:"152 recordings"}).waitFor();
 assert.equal(requests.length,3);
 assert.equal(await p.innerText("#collection-name"),"001261-nwb");
 const header=p.locator("#catalog th").filter({hasText:"Spike Count"});
 await header.click();
 assert.equal(await header.getAttribute("aria-sort"),"ascending");
 await header.click();
 assert.equal(await header.getAttribute("aria-sort"),"descending");
 await p.locator("#catalog th").first().click();
 assert.equal(requests.length,3);
 await p.click("#menu");
 await p.locator("#overlays").waitFor();
 await p.keyboard.press("Escape");
 await p.locator("#overlays").waitFor({state:"hidden"});
 await p.locator("#catalog tbody button").first().click();
 await p.locator("#plots canvas").nth(2).waitFor();
 console.log(await status.textContent(),requests.length);
 assert(ranges.includes(206) && ranges.every(n=>n===206 || n===304));
 const n=requests.length;
 const github=p.getByRole("link",{name:"SanPy2 on GitHub"});
 assert.equal(await github.getAttribute("href"),"https://github.com/mapmanager/sanpy2");
 assert.equal(await github.getAttribute("target"),"_blank");
 assert.deepEqual(await p.locator("nav button").evaluateAll(nodes=>nodes.map(b=>b.id)),
    ["collection","files","file","experimental_metadata","parameters","times","inspect","pooled","debug","options"]);
 await p.click("#debug");
 assert.match(await p.innerText(".drawer"),/Waveform backend\s+nwb/);
 await p.click("#debug");
 assert.equal(requests.length,n);
 await p.click("#next");
 await p.waitForSelector("#sweep:enabled");
 const m=requests.length;
 assert(m>n);
 await p.click("#back");
 await p.waitForSelector("#sweep:enabled");
 assert.equal(requests.length,m);
 console.log("Requests",n,m,requests.length);
 assert(requests.every(s=>!s.includes("pooled")));
 const b=await p.locator(".u-over").first().boundingBox();
 await p.mouse.move(b.x+50,b.y+45);
 await p.mouse.down();
 await p.mouse.move(b.x+210,b.y+45,{steps:5});
 await p.mouse.up();
 // Identical canvas output after a round trip checks that the zoom survived.
 const images=()=>p.locator("#plots canvas").evaluateAll(nodes=>nodes.map(c=>c.toDataURL()));
 const original=await images();
 const toggle=name=>p.getByRole("button",{name,exact:true}).click();
 async function overlay(name){
    await p.locator(".u-over").first().click({button:"right"});
    await p.getByRole("radio",{name,exact:true}).check();
    await p.locator('[name="vm-axis"]:checked').waitFor({state:"hidden"});
 }
 await toggle("dV/dt plot");
 await toggle("Current command plot");
 assert.equal(await p.locator("#plots canvas").count(),1);
 await overlay("dV/dt (mV/ms)");
 await toggle("Current command plot");
 await overlay("Current command (pA)");
 await toggle("dV/dt plot");
 await overlay("None");
 assert.deepEqual(await images(),original);
 assert.equal(requests.length,m);
 await p.click("#fit");
 await p.selectOption("#sweep","14");
 await p.waitForSelector("#spike:enabled");
 const before=requests.length;
 const canvas=await p.locator("#plots canvas").first().elementHandle();
 await p.selectOption("#spike","0");
 await p.click("#menu");
 await p.getByText("Show all",{exact:true}).click();
 await p.keyboard.press("Escape");
 assert.match(await p.innerText("#selection"),/Spike 0/);
 await p.click("#files");
 assert.equal(await p.locator(".catalog:visible tr.selected").count(),2);
 await p.click("#pooled");
 assert(await p.locator(".drawer").isVisible());
 for(const [label,button] of [["Resize file list","Top file list"],["Resize left panel","File List"],["Resize pooled analysis","Pool analysis"]]){
    const bar=p.getByRole("separator",{name:label});
    await bar.press("Enter");
    assert(await bar.isHidden());
    await p.getByRole("button",{name:button,exact:true}).click();
    assert(await bar.isVisible());
 }
 for(const [width,height] of [[1024,600],[1280,720]]){
    await p.setViewportSize({width,height});
    await p.waitForFunction(()=>{
        const host=document.querySelector("#plots");
        return [...host.querySelectorAll("canvas")].reduce((sum,c)=>sum+c.clientHeight,0)===host.clientHeight;
    });
    assert(await p.evaluate(()=>[...document.querySelectorAll("html,main,#recording,#center,#plots")]
        .every(el=>el.scrollHeight<=el.clientHeight)));
 }
 await p.click("#pooled");
 assert.equal(requests.length,before);
 await p.click("#inspect");
 await p.locator(".features").first().waitFor();
 await p.waitForFunction(()=>!document.querySelector(".drawer").innerText.includes("Loading issues"));
 await p.click('[title="Zoom to spike"]');
 await p.click('[title="Next spike"]');
 assert.match(await p.innerText("#selection"),/Spike 1/);
 assert(await canvas.evaluate(el=>el.isConnected));
 assert.equal(requests.length,before+1);
 assert(requests.at(-1).endsWith("issues.csv"));
 await p.locator("#catalog section").press("ArrowDown");
 await p.locator("#selection").filter({hasText:"R000002"}).waitFor();
 await p.waitForSelector("#sweep:enabled");
 console.log(await status.textContent());
} finally {await browser.close()}
