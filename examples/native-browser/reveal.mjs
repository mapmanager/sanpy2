// Local development only. Never use source provenance as a filesystem path.
import {execFile} from "node:child_process";
import {realpath,stat} from "node:fs/promises";
import {join,dirname} from "node:path";

export function reveal(root){
    return async (req,res)=>{
        const origin="http://127.0.0.1:"+req.socket.localPort;
        if(req.method!=="POST" || req.headers.origin!==origin || req.headers["x-sanpy-reveal"]!=="1")
            return res.writeHead(403).end();
        const path=new URL(req.url,origin).searchParams.get("path");
        if(!/^recordings\/[\w.-]+\.zarr\/sanpy2\.json$/.test(path)) return res.writeHead(400).end();
        try{
            const target=join(await realpath(root),path);
            if(await realpath(target)!==target || !(await stat(target)).isFile()) throw Error();
            const dir=dirname(target);
            const [app,...args]=process.platform==="darwin" ? ["open","-R",dir] :
                process.platform==="win32" ? ["explorer.exe","/select,",dir] : ["xdg-open",dir];
            execFile(app,args,error=>res.writeHead(error?500:204).end());
        }catch{res.writeHead(404).end()}
    };
}
