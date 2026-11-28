(function(){
  var phoneDigits=String(WHATSAPP).replace(/\D/g,"");
  var card=function(icon,title,text,href){var t=href?"a":"div";return "<"+t+" class=\"ccard\""+(href?" href=\""+href+"\"":"")+"><i>"+icon+"</i><div><b>"+title+"</b><span>"+text+"</span></div></"+t+">"};
  document.getElementById("info").innerHTML=
    card("✉️","Email",STORE.email,"mailto:"+STORE.email)+
    card("💬","WhatsApp",STORE.phone,"https://wa.me/"+phoneDigits)+
    card("📍","Location",STORE.address)+
    card("🕒","Hours",STORE.hours||"Mon to Sat");
  var form=document.getElementById("cf"),ok=document.getElementById("cok"),via="wa";
  form.addEventListener("click",function(e){var b=e.target.closest("button[data-via]");if(b)via=b.dataset.via});
  form.addEventListener("submit",function(e){
    e.preventDefault();
    var f=form.elements,name=f.name.value.trim(),msg=f.msg.value.trim();
    if(!name||!msg){ok.style.color="#e11d48";ok.textContent="Please enter your name and a message.";return}
    var body="Hello MyStore,\n\n"+msg+"\n\nName: "+name+(f.phone.value.trim()?"\nPhone: "+f.phone.value.trim():"")+"\nTopic: "+f.topic.value;
    ok.style.color="#16a34a";
    if(via==="mail"){location.href="mailto:"+STORE.email+"?subject="+encodeURIComponent("MyStore: "+f.topic.value)+"&body="+encodeURIComponent(body);ok.textContent="Opening your email app…"}
    else{window.open("https://wa.me/"+phoneDigits+"?text="+encodeURIComponent(body),"_blank","noopener");ok.textContent="Opening WhatsApp…"}
  });
})();
