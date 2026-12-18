"use strict";
const TOPS = ["全部","Gemini","GPT","Muse","Grok","Cursor","Codex","接码","虚拟卡","中转站","邮箱","其他"];
const PAGE = 60;
let DATA = {updatedAt:"", sources:[], listings:[]};
let state = {top:"全部", sub:"", q:"", source:"", sort:"rec", instock:true, page:1};

function topOf(x){
  const c = x.category || "";
  if (/^(gemini|antigravity|student-verification)/.test(c)) return "Gemini";
  if (/^(gpt|sora)/.test(c)) return "GPT";
  if (/^claude/.test(c)) return "Muse";
  if (/^(grok|supergrok|x-premium|x-free)/.test(c)) return "Grok";
  if (/^cursor/.test(c)) return "Cursor";
  if (/^codex/.test(c)) return "Codex";
  if (/^(phone-verification|kyc|verification-service)/.test(c)) return "接码";
  if (/^(vcc|gift-card|apple-gift-card)/.test(c)) return "虚拟卡";
  if (/^api-gateway/.test(c)) return "中转站";
  if (/^(gmail|outlook|icloud|email|apple-id)/.test(c)) return "邮箱";
  return "其他";
}
const isStudent = x => x.category === "student-verification" || (x.title||"").includes("学生");
const esc = s => String(s ?? "").replace(/[&<>"']/g, m => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
const fmtPrice = p => "¥" + (Number.isInteger(p) ? p : p.toFixed(2).replace(/0$/,""));
const fmtTime = t => { if(!t) return "—"; const d=new Date(t); return isNaN(d)?t:d.toLocaleString("zh-CN",{hour12:false}); };

function baseFilter(x){
  if (state.instock && !x.inStock) return false;
  if (state.source && x.source !== state.source) return false;
  if (state.q){
    const hay = (x.title+" "+x.shop+" "+x.categoryLabel+" "+x.source+" "+(x.terms||"")).toLowerCase();
    if (!state.q.toLowerCase().split(/\s+/).every(w => hay.includes(w))) return false;
  }
  return true;
}
function chipHTML(label, items, on, dataAttr){
  const inStock = items.filter(x=>x.inStock);
  const min = inStock.length ? Math.min(...inStock.map(x=>x.price)) : null;
  return `<button class="chip${on?" on":""}" ${dataAttr}>${esc(label)}${min!==null?`<small>${fmtPrice(min)}起</small>`:""} <span class="cnt">${items.length}</span></button>`;
}
function renderCats(){
  const pool = DATA.listings.filter(baseFilter);
  document.getElementById("topCats").innerHTML = TOPS.map(t =>
    chipHTML(t, t==="全部"?pool:pool.filter(x=>x._top===t), state.top===t, `data-top="${t}"`)).join("");
  const subEl = document.getElementById("subCats");
  if (state.top === "全部"){ subEl.innerHTML = ""; return; }
  const inTop = pool.filter(x=>x._top===state.top);
  const groups = new Map();
  for (const x of inTop){
    if (!groups.has(x.categoryLabel)) groups.set(x.categoryLabel, []);
    groups.get(x.categoryLabel).push(x);
  }
  let subs = [...groups.entries()].sort((a,b)=>b[1].length-a[1].length);
  let html = chipHTML("全部"+state.top, inTop, state.sub==="", `data-sub=""`);
  if (state.top === "Gemini"){
    const stu = DATA.listings.filter(x=>baseFilter(x) && isStudent(x));
    html += chipHTML("学生优惠", stu, state.sub==="__student__", `data-sub="__student__"`);
  }
  html += subs.map(([label,items]) => chipHTML(label, items, state.sub===label, `data-sub="${esc(label)}"`)).join("");
  subEl.innerHTML = html;
}
function filtered(){
  let items = DATA.listings.filter(baseFilter);
  if (state.sub === "__student__") items = items.filter(isStudent);
  else {
    if (state.top !== "全部") items = items.filter(x=>x._top===state.top);
    if (state.sub) items = items.filter(x=>x.categoryLabel===state.sub);
  }
  const by = {
    "price-asc": (a,b)=>a.price-b.price,
    "price-desc": (a,b)=>b.price-a.price,
    "stock-desc": (a,b)=>(b.stock||0)-(a.stock||0),
    "rec": (a,b)=>(b.inStock-a.inStock)||((b.sourceCount||1)-(a.sourceCount||1))||(a.price-b.price)
  }[state.sort];
  return items.sort(by);
}
function cardHTML(x){
  const student = isStudent(x);
  return `<article class="card">
    <div class="badges"><span class="badge">${esc(x.categoryLabel)}</span><span class="badge src">${esc(x.source)}</span>${x.terms?`<span class="badge">${esc(x.terms)}</span>`:""}${student?`<span class="badge risk">代认证风险</span>`:""}</div>
    <h3>${esc(x.title)}</h3>
    <div class="price">${fmtPrice(x.price)} <small>${x.inStock?("库存 "+(x.stock??"有货")):"缺货"}</small></div>
    <div class="meta">店铺：${esc(x.shop)}${x.platform?"（"+esc(x.platform)+"）":""}<br>观察时间：${fmtTime(x.observedAt)}${x.sourceCount>1?`<br>${x.sourceCount} 个来源同款 · 已取最低价`:""}${student?`<br><span class="warn">学生优惠类商品：可能掉订阅/封号，勿交密码验证码</span>`:""}</div>
    <a class="buy${x.inStock?"":" off"}" href="${esc(x.buyUrl)}" target="_blank" rel="noopener noreferrer nofollow">${x.inStock?"去购买":"暂时缺货"}</a>
  </article>`;
}
function render(){
  renderCats();
  document.getElementById("studentCard").hidden = state.sub !== "__student__";
  const items = filtered();
  const pages = Math.max(1, Math.ceil(items.length / PAGE));
  state.page = Math.min(state.page, pages);
  const slice = items.slice((state.page-1)*PAGE, state.page*PAGE);
  document.getElementById("grid").innerHTML = slice.map(cardHTML).join("") || "<p>没有符合条件的报价，换个筛选试试。</p>";
  document.getElementById("resultLine").textContent = `共 ${items.length} 条报价`;
  document.getElementById("pageInfo").textContent = `第 ${state.page} / ${pages} 页`;
  document.getElementById("prev").disabled = state.page <= 1;
  document.getElementById("next").disabled = state.page >= pages;
}
function renderStats(){
  const L = DATA.listings;
  const stats = [
    [L.length, "报价总数"],
    [L.filter(x=>x.inStock).length, "有货报价"],
    [new Set(L.map(x=>x.shop)).size, "店铺数"],
    [fmtTime(DATA.updatedAt), "数据更新时间"]
  ];
  document.getElementById("stats").innerHTML = stats.map(([v,l])=>`<div class="stat"><b>${esc(v)}</b><span>${l}</span></div>`).join("");
  const sel = document.getElementById("source");
  for (const s of DATA.sources){
    const o = document.createElement("option"); o.value = s.name; o.textContent = `${s.name}（${s.count}）`; sel.appendChild(o);
  }
  document.getElementById("sourceList").innerHTML = DATA.sources.map(s =>
    `<div class="source-item"><a href="${esc(s.url||"#")}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a><br>${s.count} 条报价 · ${s.shops} 家店铺<br>更新：${fmtTime(s.fetchedAt)}</div>`).join("");
}
async function init(){
  try{
    const r = await fetch("data/listings.json");
    DATA = await r.json();
  }catch(e){
    document.getElementById("resultLine").textContent = "数据加载失败：请通过 http 服务打开本站（见 README），不要直接双击 index.html。";
    return;
  }
  for (const x of DATA.listings) x._top = topOf(x);
  renderStats(); render();
}
document.getElementById("topCats").addEventListener("click", e=>{
  const b = e.target.closest("[data-top]"); if(!b) return;
  state.top = b.dataset.top; state.sub = ""; state.page = 1; render();
});
document.getElementById("subCats").addEventListener("click", e=>{
  const b = e.target.closest("[data-sub]"); if(!b) return;
  state.sub = b.dataset.sub; state.page = 1; render();
});
let timer;
document.getElementById("q").addEventListener("input", e=>{
  clearTimeout(timer); timer = setTimeout(()=>{ state.q = e.target.value.trim(); state.page = 1; render(); }, 200);
});
document.getElementById("source").addEventListener("change", e=>{ state.source = e.target.value; state.page = 1; render(); });
document.getElementById("sort").addEventListener("change", e=>{ state.sort = e.target.value; state.page = 1; render(); });
document.getElementById("instock").addEventListener("change", e=>{ state.instock = e.target.checked; state.page = 1; render(); });
document.getElementById("prev").addEventListener("click", ()=>{ state.page--; render(); window.scrollTo({top:0,behavior:"smooth"}); });
document.getElementById("next").addEventListener("click", ()=>{ state.page++; render(); window.scrollTo({top:0,behavior:"smooth"}); });
init();
