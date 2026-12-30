import {reveal} from "./reveal.mjs";
// Serve only the built site and one saved collection. Support nwb-reader's 0-0 probe.
import {createServer} from "node:http";
import {join} from "node:path";
import send from "send";
const port=Number(process.argv[3]);
createServer((req,res)=>{
    const path=req.url.split("?")[0];
    if(path==="/__reveal") return reveal(join(process.argv[2],"data"))(req,res);
    if(path==="/data/sanpy2.json") res.setHeader("X-SanPy-Collection",process.argv[4] ?? "data");
    if(path.startsWith("/data/")) res.on("finish",()=>
        console.log(res.statusCode,path,res.getHeader("content-range") ?? ""));
    send(req,path,{root:process.argv[2],index:"index.html"}).pipe(res);
}).listen(port,"127.0.0.1",()=>console.log("Open http://127.0.0.1:"+port+"/?demo"));
