import {read,relative} from "./source";
import type {Selected} from "./reader";

type Field={title?:string,description?:string,units?:string};
export async function describe(recording:Selected,panel:string){
    const {source,url,schemas,settings,schema}=recording;
    const detection=panel==="parameters";
    const attrs=detection ? {} : await recording.metadata();
    const keys=panel==="file"?["acquisition","source"]:[panel];
    return Promise.all(keys.map(async key=>{
        const path=detection?schema:schemas[key];
        const values=detection?settings:attrs[key];
        if(!path || !values) return {key,fields:[]};
        const fields:Record<string,Field>=JSON.parse(await read(source,relative(url,path))).properties;
        return {key,fields:Object.entries(values).map(([name,value])=>{
            const field=fields[name];
            return {name:field?.title??name,description:field?.description,
                value:value==null?"—":typeof value==="object"?JSON.stringify(value):[value,field?.units].join(" ").trim()};
        })};
    }));
}
