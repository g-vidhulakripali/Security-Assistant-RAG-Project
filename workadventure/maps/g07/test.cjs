const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
process.chdir(__dirname);
const map = JSON.parse(fs.readFileSync("room/map.tmj"));
const cells = name => map.layers.find(l => l.name === name).data.flatMap((id,i)=>id?[i]:[]);
const walls = new Set(cells("walls"));
const reachable = new Set([cells("start")[0]]);
for(const p of reachable) {
    for(const q of [p-1,p+1,p-map.width,p+map.width]){
        if(q>=0 && q<map.width*map.height && !walls.has(q) && Math.abs(p%map.width-q%map.width)<=1)
            reachable.add(q);
    }
}
const used = new Set();
const desks = Array.from({length:21},(_,i)=>"user-"+(i+1));
for(const name of ["start","laboratory",...desks]){
    assert(cells(name).length);
    for(const p of cells(name)){
        assert(reachable.has(p) && !used.has(p),name);
        used.add(p);
    }
}
console.log("All 21 seats, spawns and exit reachable without overlap");
const html = fs.readFileSync("preview.html","utf8");
const elements = {};
let tick;
class Image {set src(v){this.onload()}}
const document = {querySelector(s){return elements[s]??={
    getContext:()=>({drawImage(){},fillRect(){}}),
    getBoundingClientRect:()=>({top:0,left:0,width:1280,height:896}),
    querySelector:t=>document.querySelector(t),showModal(){this.open=true}
}}};
vm.runInNewContext(html.split("<script>")[1].split("</script>")[0],
    {document,Image,setInterval:f=>tick=f});
for(const name of desks){
    const p=cells(name)[0];
    elements.canvas.onclick({clientX:p%40*32+4,clientY:Math.floor(p/40)*32+4});
    for(let i=0;i<100;i++)tick();
    assert(elements["#status"].textContent.startsWith("Desk "+name.slice(5).padStart(2,"0")));
}
console.log("Standalone preview walked to every seat");

async function test(){
    let action,closed=0,requests=0,delay=false,finish,denied=false;
    const enter={},leave={},urls=[],machines=[];
    const listener=store=>key=>({subscribe:f=>store[key]=f});
    const WA={
        onInit:async()=>{},player:{tags:[],id:7,userRoomToken:"test"},
        room:{onEnterLayer:listener(enter),onLeaveLayer:listener(leave)},
        ui:{displayActionMessage:options=>{action=options.callback;return {remove(){}}}},
        chat:{sendChatMessage(){}},
        nav:{async openCoWebSite(url){
            urls.push(new URL(url).pathname);
            machines.push(new URL(url).searchParams.get("path"));
            if(delay)await new Promise(resolve=>finish=resolve);
            return {async close(){closed++}};
        }}
    };
    const source=fs.readFileSync("room/script.js","utf8");
    vm.runInNewContext(source.replace('const campus = "";','const campus = "https://campus.invalid";'),{
        WA,URL,URLSearchParams,AbortController,
        fetch:async()=>{requests++;return {ok:!denied,text:async()=>"dummy"}}
    });
    await new Promise(setImmediate);
    assert.deepEqual(Object.keys(enter),desks);
    assert.deepEqual(Object.keys(leave),desks);
    enter["user-1"]();await action();assert.equal(requests,0);
    WA.player.tags.push("hacking");
    enter["user-2"]();denied=true;await action();assert.equal(urls.length,0);
    denied=false;await action();
    assert.deepEqual(urls,["/ctf/","/websockify/index.html"]);
    assert.equal(machines.at(-1),"7");
    leave["user-2"]();assert.equal(closed,2);
    delay=true;enter["user-3"]();const pending=action();
    await new Promise(setImmediate);
    leave["user-3"]();finish();await pending;
    assert.equal(closed,3);assert.equal(urls.length,3);
    console.log("Mock campus access, retry, panel cleanup and late response passed");
    delay=false;
    WA.player.tags=["hacking-guest","hacking"];
    for (const [index,desk] of desks.entries()) {
        enter[desk]();await action();
        assert.equal(machines.at(-1),"kali-test-"+(index+10));
        leave[desk]();
    }
    assert.deepEqual(urls.slice(3),desks.map(()=>"/websockify/index.html"));
    assert.equal(closed,24);
    console.log("All 21 guest destinations matched the course template without a scoreboard");
    let exam=false;
    WA.controls={disablePlayerProximityMeeting(){exam=true}};
    WA.player.tags=["exam"];
    WA.room.mapURL="http://maps.workadventure.localhost/g07/map.tmj";
    vm.runInNewContext(source,{WA,AbortController});
    await new Promise(setImmediate);
    assert(exam);
    WA.player.tags=[];
    for (const desk of desks) {
        enter[desk]();
        await action();
        assert.equal(urls.at(-1),"/vnc.html");
        leave[desk]();
    }
    assert.equal(closed,45);
    assert.equal(urls.length,45);
    WA.room.mapURL="https://example.invalid/g07/map.tmj";
    vm.runInNewContext(source,{WA,AbortController});
    await new Promise(setImmediate);
    enter["user-1"]();await action();
    assert.equal(urls.length,45);
    console.log("Local desktop opens and closes at all desks, disabled on external maps");
}
test().catch(e=>{console.error(e);process.exitCode=1});
