<script setup lang="ts">
const size=defineModel<number>({required:true});
const props=defineProps<{horizontal?:boolean,reverse?:boolean,label:string}>();
const emit=defineEmits<{collapse:[]}>();
let origin=0,previous=0;
const direction=()=>props.reverse?-1:1;
function coordinate(e:PointerEvent){return (props.horizontal?e.clientY:e.clientX)*direction()}
function start(e:PointerEvent){
    if(e.button!==0)return;
    const bar=e.currentTarget as HTMLElement;
    const panel=(props.reverse?bar.nextElementSibling:bar.previousElementSibling) as HTMLElement;
    previous=size.value;
    origin=coordinate(e)-(props.horizontal?panel.offsetHeight:panel.offsetWidth);
    bar.setPointerCapture(e.pointerId);
}
function move(e:PointerEvent){
    if(!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId))return;
    size.value=Math.max(0,Math.round(coordinate(e)-origin));
}
function finish(e:PointerEvent){
    if(!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId))return;
    if(e.type==="pointercancel")size.value=previous;
    else if(size.value<48){
        size.value=previous;
        emit("collapse");
    }
}
function key(e:KeyboardEvent){
    const keys=props.horizontal?["ArrowUp","ArrowDown"]:["ArrowLeft","ArrowRight"];
    if(e.key==="Home"||e.key==="Enter")return emit("collapse");
    if(!keys.includes(e.key))return;
    e.preventDefault();
    const next=size.value+(keys.indexOf(e.key)?20:-20)*direction();
    if(next<48)emit("collapse");
    else size.value=next;
}
</script>
<template>
<div class="split" role="separator" tabindex="0" :aria-label="label" :aria-valuenow="size"
 title="Drag to resize · Enter to collapse" :aria-orientation="horizontal?'horizontal':'vertical'"
 @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="finish" @keydown="key"></div>
</template>
