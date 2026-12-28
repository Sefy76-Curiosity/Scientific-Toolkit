/* runs after the page's own script; uses its functions ($, el, say, api, toast, info, load, sel, cur, queue, confirm...) */
(()=>{
const B=window.TkAndroid;                       // the app; absent when the page is tested in an ordinary browser
const post=(p,body,h)=>api(p,{method:"POST",headers:h||JSONH,body:body===undefined?"{}":typeof body==="string"||body instanceof Blob?body:JSON.stringify(body)}).then(r=>r.json());

/* files the page makes: hand them to the app, which asks where to keep or share them */
function give(f){if(B)B.save(f.path,f.name);else toast("Made "+f.name)}
if(B)window.saveBlob=(blob,name)=>{post("/phone/out?name="+encodeURIComponent(name),blob,{"Content-Type":"application/octet-stream"}).then(give).catch(e=>toast("Could not save: "+e.message))};

/* "Waiting to send" only shows when something really is waiting (a record the table did not take) */
const q0=window.queue;
window.queue=async()=>{const q=await q0();document.documentElement.classList.toggle("waiting",q.length>0);return q};
window.queue();

/* a section of its own for what only a stand-alone phone needs */
const body=el("div",{className:"body"}),bar=el("button",{className:"bar",textContent:"\u{1F4F1} This phone"}),sec=el("div",{className:"sec"},bar,body);
body.hidden=true;sec.dataset.sec="phone";document.querySelector('.sec[data-sec="queue"]').after(sec);
bar.onclick=()=>{const open=!sec.classList.contains("open");
  document.querySelectorAll(".sec").forEach(s=>{s.classList.remove("open");s.querySelector(".body").hidden=true});
  if(open){sec.classList.add("open");body.hidden=false;refresh()}};
const btn=(t,f,c)=>el("button",{type:"button",textContent:t,onclick:f,className:c||""});
const msg=el("div",{className:"msg",id:"phmsg"}),count=el("p",{className:"small"});
const tell=(t,bad)=>say("phmsg",t,bad);
async function act(f){tell("");try{await f()}catch(e){tell(e.message,1)}try{await info()}catch(e){}refresh()}
const del=btn("Delete the ticked rows",()=>{
  const rows=[...sel].map(i=>{const k=cur.indices.indexOf(i);return[i,k>=0?String(cur.rows[k].Sample_ID??""):null]});
  if(!rows.length){tell("Tick rows in the table first.",1);return}
  if(rows.some(r=>r[1]===null)){tell("Some ticked rows are on another page or hidden by the search. Tick only rows you can see.",1);return}
  if(!confirm("Delete "+rows.length+" row"+(rows.length===1?"":"s")+"? Undo brings them back."))return;
  act(async()=>{const r=await post("/phone/delete",{rows});sel.clear();tell(r.deleted+" deleted.")})});
const undo=btn("Undo",()=>act(async()=>{await post("/phone/undo");sel.clear();tell("Undone.")}));
const clear=btn("Empty the table",()=>{if(confirm("Remove every row from the table on this phone? Undo brings them back until the app is closed. Save the project first if you need it."))
  act(async()=>{await post("/phone/clear");sel.clear();tell("The table is empty.")})});
const saveP=btn("Save as a project file",()=>act(async()=>give(await post("/phone/project"))));
const openI=el("input",{type:"file",hidden:true});
openI.onchange=()=>{const f=openI.files[0];openI.value="";if(!f)return;
  if(cur.all&&!confirm("Replace the "+cur.all+" rows on this phone with "+f.name+"? Undo brings them back."))return;
  act(async()=>{const r=await post("/phone/open_project",f,{"Content-Type":"application/octet-stream"});sel.clear();page=0;tell(r.rows+" rows opened.")})};
const addr=el("input",{placeholder:"Address from its Server Mode window",autocapitalize:"off",autocomplete:"off",inputMode:"url"});
const pw=el("input",{type:"password",placeholder:"Password from the same window",autocomplete:"off"});
async function link(what){
  sendB.disabled=getB.disabled=true;tell(what==="send"?"Sending...":"Getting the desktop's table...");
  try{const r=await post("/phone/desktop/"+what,{address:addr.value,password:pw.value});
    if(what==="send")tell(`${r.added} new, ${r.edited} changed, ${r.same} already there.`+(r.problems.length?" Look at: "+r.problems.join("; ")+(r.more?` and ${r.more} more`:""):""),r.problems.length>0);
    else tell(r.label+(r.photos?`, ${r.photos} photos`:"")+".");
  }catch(e){tell(e.message,1)}
  sendB.disabled=getB.disabled=false;try{await info()}catch(e){}refresh()}
const sendB=btn("Send this table to the desktop",()=>link("send"),"primary"),getB=btn("Get the desktop's table",()=>link("get"));
body.append(count,msg,el("div",{className:"stack"},del,undo,saveP,el("label",{className:"btn"},"Open a project file\u2026",openI),clear),
  el("p",{className:"small",textContent:"Everything is kept inside this app and works without a connection. Removing the app removes its data, so save a project file now and then. The desktop opens the same file with File > Open Project."}),
  el("details",{},el("summary",{textContent:"Desktop Toolkit (optional)"}),el("div",{className:"stack",style:"margin-top:8px"},addr,pw,sendB,getB),
    el("p",{className:"small",textContent:"On the computer: start Server Mode, tick network access or a tunnel, and copy its address and password here. Nothing is sent until you press a button."})));
let first=true;
async function refresh(){try{const s=await (await api("/phone/state")).json();
  count.textContent=s.rows+(s.rows===1?" row":" rows")+" in the table on this phone, saved automatically.";undo.disabled=!s.can_undo;undo.textContent=s.can_undo?"Undo: "+s.undo:"Undo";
  if(first){first=false;addr.value=s.desktop||"";if(s.load_error)toast(s.load_error)}}catch(e){}}
refresh();
})();
