import {reveal} from "./reveal.mjs";
import vue from "@vitejs/plugin-vue";
import send from "send";
import {resolve,basename} from "node:path";

export default ({mode})=>{
    const root=resolve("../../tmp/native_analysis/001261-"+(mode==="zarr"?"zarr":"nwb"));
    return {
        base:"./",worker:{format:"es"},build:{emptyOutDir:false},
        optimizeDeps:{exclude:["@mapmanager/nwb-reader"]},
        server:{host:"127.0.0.1",port:5173,fs:{allow:[".","../../../mapmanager-web-components/packages/nicepool/dist-element"]}},
        plugins:[vue(),{
            name:"native-collection",
            configureServer(server){
                server.middlewares.use("/__reveal",reveal(root));
                server.middlewares.use("/data",(req,res)=>{
                    const path=req.url.split("?")[0];
                    if(path==="/sanpy2.json") res.setHeader("X-SanPy-Collection",basename(root));
                    if(process.env.PROFILE) res.on("finish",()=>console.log(res.statusCode,path,res.getHeader("content-range")??""));
                    send(req,path,{root,index:false}).pipe(res);
                });
            }
        }]
    };
};
