// Resolve paths only under the declaring document. Never open source provenance.
export function relative(base: URL, path: string) {
    const url = new URL(path, base);
    if (!path || /^[/:]|^[a-z]+:/i.test(path) || !url.href.startsWith(new URL(".", base).href))
        throw Error("Invalid relative link");
    return url;
}

export type Source = {index: URL, name?:string, file?: (url: URL) => Promise<File>};

export async function read(source: Source, url: URL) {
    if (source.file) return (await source.file(url)).text();
    const response = await fetch(url);
    if (!response.ok) throw Error(url.pathname + " HTTP " + response.status);
    if(url.href===source.index.href) source.name=response.headers.get("X-SanPy-Collection") || new URL(".",url).pathname;
    return response.text();
}

// Local URLs are just relative-link bases. Never send local paths over HTTP.
const index = new URL("https://local.invalid/sanpy2.json");

export function localFolder(root: FileSystemDirectoryHandle | FileList): Source {
    if ("getFileHandle" in root) {
        return {index, name:root.name, async file(url) {
            const parts = url.pathname.slice(1).split("/").map(decodeURIComponent);
            if (parts.some(p => !p || /[/\\]/.test(p) || p === "..")) throw Error("Invalid local path");
            let dir = root;
            for (const name of parts.slice(0, -1)) dir = await dir.getDirectoryHandle(name);
            return (await dir.getFileHandle(parts.at(-1)!)).getFile();
        }};
    }
    const files = new Map(Array.from(root, file => [file.webkitRelativePath.split("/").slice(1).join("/"), file]));
    return {index, name:root[0]?.webkitRelativePath.split("/")[0], async file(url) {
        const file = files.get(decodeURIComponent(url.pathname.slice(1)));
        if (!file) throw new DOMException(url.pathname, "NotFoundError");
        return file;
    }};
}
