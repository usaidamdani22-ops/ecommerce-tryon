const $=s=>document.querySelector(s),S=MyStore,fmt=S.fmt,esc=S.esc;
/* shop filters; also settable from the URL (index.html?q=watch&cat=Electronics&sort=asc&min=1000&max=5000&saved=1) and by the assistant */
let cat="All",term="",sort="",min=0,max=0,saved=false;
const imgTag=(p,cls)=>`<img src="images/${esc(p.img)}" alt="${esc(p.name)}" loading="lazy" data-fallback="${cls||"im"}" data-file="${esc(p.img)}">`;
const tryBtn=p=>p.tryon?`<button class="add try" data-tryon-garment="images/${esc(p.img)}"${p.gender?` data-tryon-gender="${esc(p.gender)}"`:""}${p.chart?` data-tryon-chart="${esc(p.chart)}"`:""}>✨ Try on</button>`:"";
const favBtn=p=>{const on=S.isSaved(p.id);return `<button class="fav${on?" on":""}" data-fav="${p.id}" aria-pressed="${on}" aria-label="${on?"Remove":"Save"} ${esc(p.name)} ${on?"from":"to"} wishlist">${on?"♥":"♡"}</button>`};
const off=p=>p.old>p.price?Math.round((1-p.price/p.old)*100):0;

function chips(){
  const cats=["All",...S.categories()];
  let h=cats.map(c=>`<button class="chip ${c===cat?"on":""}" data-c="${esc(c)}" aria-pressed="${c===cat}">${esc(c)}</button>`).join("");
  if(min||max)h+=`<button class="chip fx" data-clear="price" aria-label="Clear price filter">${min&&max?`${fmt(min)} – ${fmt(max)}`:min?`From ${fmt(min)}`:`Up to ${fmt(max)}`} ✕</button>`;
  if(saved)h+=`<button class="chip fx" data-clear="saved" aria-label="Show all products">♥ Saved only ✕</button>`;
  $("#chips").innerHTML=h;
}
function grid(){
  const list=S.filter({cat,term,sort,min,max,saved});
  const filtered=cat!=="All"||term||min||max||saved;
  $("#grid").innerHTML=list.length?list.map(p=>`<article class="p" id="p-${p.id}" data-pid="${p.id}"><div class="im">${off(p)?`<span class="badge">${off(p)}% off</span>`:""}${favBtn(p)}${imgTag(p)}</div><div class="b"><span class="cat">${esc(p.cat)}</span><h3><button class="pn" data-view="${p.id}">${esc(p.name)}</button></h3><div class="price">${fmt(p.price)}${p.old?`<span class="old">${fmt(p.old)}</span>`:""}</div><button class="add" data-id="${p.id}">Add to cart</button>${tryBtn(p)}</div></article>`).join("")
    :`<p class="empty">${saved&&!S.saved().length?"You have no saved items yet. Tap ♡ on a product to save it.":"No products match your search. Try another word."}${filtered?` <button class="linkbtn" data-clear="all">Show all products</button>`:""}</p>`;
}
const render=()=>{chips();grid()};
let tt;const toast=m=>{const t=$("#toast");t.textContent=m;t.classList.add("on");clearTimeout(tt);tt=setTimeout(()=>t.classList.remove("on"),1800)};
function drawCart(){
  const lines=S.cartLines();
  $("#items").innerHTML=lines.length?lines.map(({product:p,qty,subtotal})=>`<div class="it">${imgTag(p,"ph")}<div class="n">${esc(p.name)}<div class="q"><button data-m="${p.id}" aria-label="One less ${esc(p.name)}">−</button><span aria-label="Quantity">${qty}</span><button data-p="${p.id}" aria-label="One more ${esc(p.name)}">+</button></div></div><b>${fmt(subtotal)}</b></div>`).join(""):`<p class="empty">Your cart is empty. Add a product to start.</p>`;
  $("#tot").textContent=fmt(S.cartTotal());$("#cnt").textContent=S.cartCount();
}
const drawSaved=()=>{$("#savedcnt").textContent=S.saved().length;$("#savedbtn").setAttribute("aria-pressed",saved)};
let back=null;
const show=on=>{
  const d=$("#drawer");if(on===d.classList.contains("on"))return;
  d.classList.toggle("on",on);$("#ov").classList.toggle("on",on);d.inert=!on;d.setAttribute("aria-hidden",!on);document.body.classList.toggle("cart-open",on);
  if(on){back=document.activeElement;$("#close").focus()}else if(back&&back.focus&&document.contains(back))back.focus();
};

/* quick view: product details in a native dialog */
function view(id){
  const p=S.find(id);if(!p)return false;
  const qv=$("#qv"),inCart=S.qtyOf(p.id);
  qv.innerHTML=`<form method="dialog" class="qvx"><button class="x" aria-label="Close details">×</button></form><div class="qvb"><div class="qvi">${imgTag(p,"ph")}</div><div class="qvt"><span class="cat">${esc(p.cat)}</span><h2 id="qv-t">${esc(p.name)}</h2><div class="price">${fmt(p.price)}${p.old?`<span class="old">${fmt(p.old)}</span>`:""}${off(p)?` <span class="badge static">${off(p)}% off</span>`:""}</div>${p.desc?`<p>${esc(p.desc)}</p>`:""}<p class="note">Cash on delivery${inCart?` · ${inCart} in your cart`:""}</p><button class="add" data-id="${p.id}">Add to cart</button><button class="add try" data-fav="${p.id}" aria-pressed="${S.isSaved(p.id)}">${S.isSaved(p.id)?"♥ Saved":"♡ Save to wishlist"}</button>${tryBtn(p)}</div></div><section class="recommendations" id="python-recommendations"><div class="rec-heading"><h3>Recommended for you</h3><span>Python AI/ML · Scikit-learn</span></div><p class="note">Finding similar products…</p></section>`;
  if(!qv.open)qv.showModal();
  const requestedId=String(p.id);
  fetch(`/api/recommendations?product_id=${encodeURIComponent(requestedId)}&limit=4`)
    .then(response=>{if(!response.ok)throw new Error("Recommendation service unavailable");return response.json();})
    .then(data=>{
      if(!qv.open||String(S.find(id)?.id)!==requestedId)return;
      const section=$("#python-recommendations");
      if(!section)return;
      const items=data.recommendations||[];
      section.innerHTML=`<div class="rec-heading"><h3>Recommended for you</h3><span>Python AI/ML · TF-IDF + cosine similarity</span></div>${items.length?`<div class="rec-grid">${items.map(({product:r,reason})=>`<article class="rec-card"><button class="rec-open" data-view="${r.id}" aria-label="View ${esc(r.name)}">${imgTag(r,"ph")}<b>${esc(r.name)}</b></button><span>${fmt(r.price)}</span><small>${esc(reason)}</small><button class="add" data-id="${r.id}">Add to cart</button>${tryBtn(r)}</article>`).join("")}</div>`:"<p class=\"note\">No similar products found.</p>"}`;
    })
    .catch(()=>{const section=$("#python-recommendations");if(section)section.innerHTML='<div class="rec-heading"><h3>Recommended for you</h3><span>Python AI/ML · Scikit-learn</span></div><p class="note">Start the MyStore Python server and install requirements to load recommendations.</p>';});
  return true;
}

document.addEventListener("click",e=>{
  const clickedImage=e.target.closest(".p .im img");
  if(clickedImage){const card=clickedImage.closest("[data-pid]");if(card)view(card.dataset.pid);return;}
  const t=e.target.closest("button,[data-view]");if(!t)return;
  const d=t.dataset;
  if(d.tryonGarment&&t.closest("#qv"))$("#qv").close(); /* the try-on widget must not open underneath the details dialog */
  if(d.c){cat=d.c;render()}
  if(d.clear){if(d.clear==="price"){min=max=0}else if(d.clear==="saved"){saved=false;drawSaved()}else{cat="All";term="";sort="";min=max=0;saved=false;$("#q").value="";$("#sort").value="";drawSaved()}render()}
  if(d.id){const r=S.add(d.id,1);toast(r.ok?"Added to cart":r.message)}
  if(d.p){const r=S.setQty(d.p,S.qtyOf(d.p)+1);if(!r.ok)toast(r.message)}
  if(d.m)S.setQty(d.m,S.qtyOf(d.m)-1);
  if(d.fav){const r=S.isSaved(d.fav)?S.unsave(d.fav):S.save(d.fav);toast(r.ok?(S.isSaved(d.fav)?"Saved to wishlist":"Removed from wishlist"):r.message)}
  if(d.view)view(d.view);
});
$("#savedbtn").onclick=()=>{saved=!saved;drawSaved();render();if(saved)$("#shop").scrollIntoView({block:"start"})};
$("#open").onclick=()=>show(true);$("#close").onclick=()=>show(false);$("#ov").onclick=()=>show(false);
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&$("#drawer").classList.contains("on")&&!$("#qv").open)show(false)});
$("#qv").addEventListener("click",e=>{if(e.target===e.currentTarget)e.currentTarget.close()});
$("#sort").onchange=e=>{sort=e.target.value;grid()};
$("#q").oninput=e=>{term=e.target.value.toLowerCase().trim();grid()};
for(const id of ["nm","ph","ad"])$("#"+id).addEventListener("input",()=>S.setDetails(getDetails()));
const getDetails=()=>({name:$("#nm").value,phone:$("#ph").value,address:$("#ad").value});
function fillDetails(d){const map={name:"#nm",phone:"#ph",address:"#ad"};for(const k in map)if(d&&typeof d[k]==="string"&&d[k].trim())$(map[k]).value=d[k].trim();S.setDetails(getDetails())}
$("#go").onclick=()=>{const r=S.placeOrder(getDetails());if(!r.ok)alert(r.message)};
S.on(what=>{if(what==="cart")drawCart();else{drawSaved();render();if($("#qv").open&&$("#qv [data-id]"))view($("#qv [data-id]").dataset.id)}});

/* URL filters */
(()=>{const u=new URLSearchParams(location.search),c=u.get("cat");
  if(c&&S.categories().includes(c))cat=c;
  if(u.get("q")){term=u.get("q").slice(0,80).toLowerCase().trim();$("#q").value=u.get("q").slice(0,80)}
  if(["asc","desc"].includes(u.get("sort"))){sort=u.get("sort");$("#sort").value=sort}
  min=Math.max(0,Number(u.get("min"))||0);max=Math.max(0,Number(u.get("max"))||0);saved=u.get("saved")==="1";
})();
fillDetails(S.getDetails());

/* the shop's actions, for the assistant (js/assistant.js). Every function reports what really happened. */
S.ui={
  getFilters:()=>({cat,term,sort,min,max,saved}),
  applyFilters(f){
    f=f||{};
    if("cat" in f){const c=f.cat||"All";if(c!=="All"&&!S.categories().includes(c))return{ok:false,message:`There is no "${c}" category.`};cat=c}
    if("term" in f){term=String(f.term||"").slice(0,80).toLowerCase().trim();$("#q").value=term}
    if("sort" in f){sort=["asc","desc"].includes(f.sort)?f.sort:"";$("#sort").value=sort}
    if("min" in f)min=Math.max(0,Number(f.min)||0);
    if("max" in f)max=Math.max(0,Number(f.max)||0);
    if(min&&max&&min>max)[min,max]=[max,min];
    if("saved" in f){saved=!!f.saved;drawSaved()}
    render();$("#shop").scrollIntoView({behavior:"smooth",block:"start"});
    return{ok:true,count:S.filter({cat,term,sort,min,max,saved}).length};
  },
  showProduct(id){
    if(!S.find(id))return false;
    let el=document.getElementById("p-"+S.find(id).id);
    if(!el){cat="All";term="";min=max=0;saved=false;$("#q").value="";drawSaved();render();el=document.getElementById("p-"+S.find(id).id)}
    if(!el)return false;
    el.scrollIntoView({behavior:"smooth",block:"center"});el.classList.remove("flash");void el.offsetWidth;el.classList.add("flash");
    return true;
  },
  viewProduct:view,
  closeView:()=>{if($("#qv").open)$("#qv").close()},
  tryOnButton:id=>{const p=S.find(id);return p?document.querySelector(`#p-${p.id} [data-tryon-garment]`):null},
  openCart:()=>show(true),closeCart:()=>show(false),isCartOpen:()=>$("#drawer").classList.contains("on"),
  getDetails,fillDetails
};
$("#drawer").inert=true;$("#drawer").setAttribute("aria-hidden","true");
render();drawCart();drawSaved();
