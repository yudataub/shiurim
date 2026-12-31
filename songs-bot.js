// בוט השירים (31.12.2026): "תמצא לי שיר שמתאים לשמואל א פרק ד" – חיפוש בכל שירי המאגר לפי תיאור, מוטיבים, אירועים ומילים.
// הנתונים: songs-bot.enc (מוצפן בקוד המאגר, נבנה ב-C:\shiurim-audio\songs-bot\build.py). השרת: kol-bot /songs (private_songs.js).
// הקוד שבין SEARCH-START ל-SEARCH-END רץ גם במחשב של הבעלים (C:\kol-topics\pc-bots\site_pc_agent.mjs) – לשמור על הסימנים.
(function(){
"use strict";
// SEARCH-START
var D=null,BY={};
function norm(s){
  return String(s||"").replace(/[֑-ׇ]/g,"").replace(/[״"׳'`]/g,"").replace(/[־–—-]/g," ")
    .replace(/ך/g,"כ").replace(/ם/g,"מ").replace(/ן/g,"נ").replace(/ף/g,"פ").replace(/ץ/g,"צ").toLowerCase();
}
var STOP={};"של על את עם אל לא כי או גם זה זו הוא היא הם אני שיר שירים מתאים שמתאים פרק ספר מה יש כל אשר לי לו".split(" ").forEach(function(w){STOP[norm(w)]=1;});
function stem(w){   // בלי אותיות שימוש ובלי י/ו באמצע: "והגלות" = "גלות", "עקידה" = "עקדה"
  if(w.length>=5&&/^(וה|וב|ול|ומ|וש|שה|כש|מה|וכ)/.test(w))w=w.slice(2);
  else if(w.length>=4&&/^[והבלמשכ]/.test(w))w=w.slice(1);
  var k=w.replace(/[יו]/g,"");return k.length>=2?k:w;
}
function toks(s){return norm(s).split(/[^א-תa-z0-9]+/).filter(function(w){return w.length>1&&!STOP[w];});}
// כל שיר: [k, שם, מקור, תיאור, מוטיבים, אירועים, זמנים, אופי, לא-ודאי, מילים, מקור-בטוח, [[id, שם ההקלטה, מדור]…]]
function LOAD(d){
  D=d;D.df={};
  D.n=d.items.map(function(x){
    BY[x[0]]=x;
    var w={},add=function(s,p){toks(s).forEach(function(t){[[t,1],["~"+stem(t),.6],["~"+t.replace(/[יו]/g,""),.7]].forEach(function(f){if(!(w[f[0]]>=p*f[1]))w[f[0]]=p*f[1];});});};
    add(x[9],1.2);add(x[3],2);add(x[6].join(" "),2);add(x[7],1);add(x[2],3);add(x[5].join(" "),3);add(x[4].join(" "),3);
    add(x[1]+" "+x[11].map(function(r){return r[1]+" "+r[2];}).join(" "),3);
    Object.keys(w).forEach(function(t){D.df[t]=(D.df[t]||0)+1;});
    return w;
  });
}
function card(x,full){
  var r={song:x[1],recordings:x[11].slice(0,full?12:4).map(function(a){return {id:"s"+a[0],name:a[1],section:a[2]};}),about:x[3],motifs:x[4].join(", "),fits:x[5].join(" · "),mood:x[7]};
  if(x[11].length>4&&!full)r.more_recordings=x[11].length-4;
  if(x[2])r.source=x[2]+(x[10]?"":" (זיהוי משוער)");
  if(x[6].length)r.occasions=x[6].join(", ");
  if(x[8])r.unsure="התיאור לפי שם השיר בלבד";
  if(x[9])r.words=full?x[9]:x[9].replace(/\s+/g," ").slice(0,110)+(x[9].length>110?"…":"");
  else r.words_note="המילים עצמן אינן אצלי, רק התיאור";
  return r;
}
function findOne(q,u){
  var qs=toks(q),N=D.items.length,mood=u.mood?toks(u.mood):[],sec=u.section?norm(u.section):"",occ=u.occasion?toks(u.occasion):[];
  var W=qs.map(function(t){var a=[t,"~"+t.replace(/[יו]/g,""),"~"+stem(t)];return a.map(function(f){return [f,Math.log(1+N/(1+(D.df[f]||N)))];});});
  var out=[];
  D.items.forEach(function(x,i){
    var w=D.n[i],s=0,h=0;
    W.forEach(function(a){var b=0;a.forEach(function(f){var v=(w[f[0]]||0)*f[1];if(v>b)b=v;});if(b){h++;s+=b;}});
    if(!h)return;
    if(sec&&!x[11].some(function(r){return norm(r[2]+" "+r[3]).indexOf(sec)>=0;}))return;
    if(mood.length&&!mood.some(function(m){return norm(x[7]).indexOf(m)>=0;}))s*=.55;
    if(occ.length&&!occ.some(function(m){return norm(x[6].join(" ")+" "+x[4].join(" ")).indexOf(m)>=0;}))s*=.5;
    if(x[8])s*=.7;
    s*=.35+.65*h/W.length;
    out.push([s,x]);
  });
  return out.sort(function(a,b){return b[0]-a[0];});
}
function findSongs(u){
  if(!D)return {error:"הנתונים עוד נטענים"};
  var qs=(Array.isArray(u.queries)?u.queries:[u.queries||u.query]).filter(Boolean).map(String).slice(0,8);
  if(!qs.length)return {error:"חסרות מילות חיפוש"};
  var per=qs.length>4?7:qs.length>1?9:15,seen={},res=qs.map(function(q){
    var all=findOne(q,u),list=[];
    for(var i=0;i<all.length&&list.length<per;i++){var x=all[i][1];if(seen[x[0]]){if(i<5)list.push({song:x[1],already_shown:"s"+x[11][0][0]});continue;}seen[x[0]]=1;list.push(card(x));}
    return {query:q,found:all.length,songs:list};
  });
  return {results:res};
}
function readSongs(u){
  if(!D)return {error:"הנתונים עוד נטענים"};
  var ids=(Array.isArray(u.ids)?u.ids:[u.ids||u.id]).slice(0,8);
  return {songs:ids.map(function(id){var n=+String(id).replace(/\D/g,""),x=D.items.filter(function(x){return x[11].some(function(r){return r[0]===n;});})[0];return x?card(x,1):{id:id,error:"אין שיר כזה"};})};
}
var BOOKS={"בראשית":"Genesis","שמות":"Exodus","ויקרא":"Leviticus","במדבר":"Numbers","דברים":"Deuteronomy","יהושע":"Joshua","שופטים":"Judges","שמואל א":"I Samuel","שמואל ב":"II Samuel","מלכים א":"I Kings","מלכים ב":"II Kings","ישעיהו":"Isaiah","ישעיה":"Isaiah","ירמיהו":"Jeremiah","ירמיה":"Jeremiah","יחזקאל":"Ezekiel","הושע":"Hosea","יואל":"Joel","עמוס":"Amos","עובדיה":"Obadiah","יונה":"Jonah","מיכה":"Micah","נחום":"Nahum","חבקוק":"Habakkuk","צפניה":"Zephaniah","חגי":"Haggai","זכריה":"Zechariah","מלאכי":"Malachi","תהילים":"Psalms","תהלים":"Psalms","משלי":"Proverbs","איוב":"Job","שיר השירים":"Song of Songs","רות":"Ruth","איכה":"Lamentations","קהלת":"Ecclesiastes","אסתר":"Esther","דניאל":"Daniel","עזרא":"Ezra","נחמיה":"Nehemiah","דברי הימים א":"I Chronicles","דברי הימים ב":"II Chronicles"};
function readChapter(u){
  var b=String(u.book||"").replace(/['"׳״]/g,"").replace(/\s+/g," ").trim(),e=BOOKS[b],c=+u.chapter;
  if(!e||!(c>0))return Promise.resolve({error:"ספר או פרק לא מוכר. הספרים: "+Object.keys(BOOKS).join(", ")});
  return fetch("https://www.sefaria.org/api/v3/texts/"+encodeURIComponent(e)+"."+c+"?version="+encodeURIComponent("hebrew|Tanach with Text Only")).then(function(r){return r.json();}).then(function(j){
    var t=j.versions&&j.versions[0]&&j.versions[0].text;if(!t||!t.length)return {error:"הפרק לא נמצא"};
    return {book:b,chapter:c,verses:t.map(function(v,i){return (i+1)+". "+String(v).replace(/<[^>]*>/g,"").replace(/&[a-z]+;/g," ");}).join("\n")};
  }).catch(function(){return {error:"טקסט הפרק לא נטען – המשך לפי הידע שלך על הפרק"};});
}
function overview(){
  if(!D)return {error:"הנתונים עוד נטענים"};
  var s={},n=0;D.items.forEach(function(x){x[11].forEach(function(r){n++;var k=r[3]+(r[2]?" / "+r[2]:"");s[k]=(s[k]||0)+1;});});
  return {songs:D.items.length,recordings:n,sections:s};
}
var TOOLS={find_songs:findSongs,read_songs:readSongs,read_chapter:readChapter,overview:overview};
// SEARCH-END

var API="https://kol-bot.kol-bot.workers.dev/songs",ERR={daily_limit:"הגענו למכסת השאלות היומית. נסו שוב מחר.",busy:"הבוט עמוס כרגע. נסו שוב בעוד רגע.",no_key:"הבוט במנוחה כרגע. נסו שוב מאוחר יותר.",locked:"קוד הגישה של המאגר השתנה. רעננו את הדף והכניסו אותו שוב.",bad_request:"השאלה ארוכה מדי. נסו לקצר."};
var SAY={find_songs:function(i){return "🔎 "+[].concat(i.queries||[]).join(" · ");},read_songs:function(){return "📜 קורא את מילות השירים";},read_chapter:function(i){return "📖 "+(i.book||"")+" "+(i.chapter||"");},overview:function(){return "🗂 מה יש במאגר";}};
var EX=["תמצא לי שיר שמתאים לשמואל א פרק ד","שיר על אמא שמתפללת על הילד שלה","שיר שקט לסעודה שלישית","שיר לשיעור על עקידת יצחק","שיר קצבי על אהבת התורה","שיר שמחזק ברגע קשה"];
var H=null,box=null,log=[],history=[],busy=false,ready=null;
function code(){try{return localStorage.getItem("shiurim.mk")||"";}catch(e){return "";}}
function load(){
  if(ready)return ready;
  ready=fetch("songs-bot.enc?v="+(H.ver||"")).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(x){return H.open(code(),x);}).then(LOAD);
  ready.catch(function(){ready=null;});
  return ready;
}
// התשובה: טקסט פשוט עם **הדגשה**, כותרות ותבליטים; [שם](s123) = שיר מהמאגר. מתחת לכל פסקה – שורת הנגן של השירים שבה
function md(t,ids){
  var out="",list=false;
  String(t).split("\n").forEach(function(l){
    var here=[],h=/^\s*#{1,4}\s+(.*)$/.exec(l),b=/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/.exec(l),s=H.esc(h?h[1]:b?b[1]:l);
    s=s.replace(/\[([^\]]+)\]\(s(\d+)\)/g,function(m,n,i){i=+i;if(!H.byId(i))return n;if(ids.indexOf(i)<0){ids.push(i);here.push(i);}return "<b>"+n+"</b>";})
      .replace(/\s*\(?\bs(\d{1,5})\b\)?/g,function(m,i){i=+i;if(!H.byId(i))return m;if(ids.indexOf(i)<0){ids.push(i);here.push(i);}return "";})
      .replace(/\[([^\]]+)\]\([^)]*\)/g,"$1").replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/\*\*/g,"");
    if(!s.trim())return;
    out+=h?"<h4>"+s+"</h4>":"<p"+(b?' class="li"':"")+">"+s+"</p>";
    if(here.length)out+='<div class="group sbg">'+here.map(function(i){return H.row(H.byId(i));}).join("")+"</div>";
  });
  return out;
}
function trimmed(){
  var st=[];history.forEach(function(m,i){if(m.role==="user"&&typeof m.content==="string")st.push(i);});
  return st.length>4?history.slice(st[st.length-4]):history;
}
function call(){
  return fetch(API,{method:"POST",headers:{"Content-Type":"application/json","X-Key":code()},body:JSON.stringify({messages:trimmed()})}).then(function(r){
    if(!r.ok||(r.headers.get("Content-Type")||"").indexOf("event-stream")<0)return r.json().catch(function(){return {};}).then(function(e){throw new Error(e.error||"server");});
    var rd=r.body.pipeThrough(new TextDecoderStream()).getReader(),buf="",B=[],J={},stop=null;
    function ev(e){
      if(e.type==="kt_error")throw new Error(e.error);
      if(e.type==="content_block_start"){B[e.index]=JSON.parse(JSON.stringify(e.content_block));if(B[e.index].type==="tool_use")J[e.index]="";}
      else if(e.type==="content_block_delta"){var b=B[e.index],d=e.delta;
        if(d.type==="text_delta")b.text+=d.text;else if(d.type==="input_json_delta")J[e.index]+=d.partial_json;
        else if(d.type==="thinking_delta")b.thinking+=d.thinking;else if(d.type==="signature_delta")b.signature=d.signature;}
      else if(e.type==="content_block_stop"&&e.index in J){try{B[e.index].input=JSON.parse(J[e.index]||"{}");}catch(x){B[e.index].input={};}}
      else if(e.type==="message_delta")stop=e.delta.stop_reason;
    }
    return (function step(){return rd.read().then(function(v){
      if(v.done)return {content:B.filter(Boolean),stop:stop};
      buf+=v.value;var c;while((c=buf.indexOf("\n\n"))>=0){var l=buf.slice(0,c);buf=buf.slice(c+2);if(l.indexOf("data: ")===0)ev(JSON.parse(l.slice(6)));}
      return step();
    });})();
  });
}
function draw(){
  if(!box||!box.isConnected)return;
  var c=box.querySelector("#sbLog");
  c.innerHTML=log.length?log.map(function(m){
    if(m.me)return '<div class="sbm me">'+H.esc(m.me)+"</div>";
    if(m.err)return '<div class="sbm err">'+H.esc(m.err)+"</div>";
    if(m.wait)return '<div class="sbm"><div class="sbs">'+m.steps.map(function(s){return "<span>"+H.esc(s)+"</span>";}).join("")+'<span class="sbd">'+m.wait+"</span></div></div>";
    m.ids=[];var h=md(m.t,m.ids);
    return '<div class="sbm">'+h+(m.ids.length>1?'<button class="more sbp" data-ids="'+m.ids.join(",")+'">▶ נגן את כל ההצעות</button>':"")+"</div>";
  }).join(""):'<div class="sbm"><p>אפשר לכתוב כאן פרק בתנ"ך, נושא, רגש או אירוע, ואחשוב אילו שירים מהמאגר מתאימים ולמה.</p><div class="sbx">'+EX.map(function(x){return "<button>"+H.esc(x)+"</button>";}).join("")+"</div></div>";
  box.querySelector("#sbGo").disabled=busy;
  var q=[];log.forEach(function(m){(m.ids||[]).forEach(function(i){if(q.indexOf(i)<0)q.push(i);});});H.queue(q);
}
function end(){var e=box&&box.isConnected&&box.querySelector("#sbLog").lastElementChild;if(e)e.scrollIntoView({block:"start",behavior:"smooth"});}
function ask(t){
  t=String(t||"").trim();if(busy||!t)return;
  busy=true;var from=history.length,m={wait:"חושב…",steps:[]};
  log.push({me:t},m);history.push({role:"user",content:t});draw();end();
  var slow=setTimeout(function(){if(m.wait){m.wait="קורא, מחפש ומשווה בין השירים… (בדרך כלל עד חצי דקה)";draw();}},6000);
  function round(n){
    return call().then(function(r){
      history.push({role:"assistant",content:r.content});
      var uses=r.content.filter(function(b){return b.type==="tool_use";});
      if(r.stop!=="tool_use"||!uses.length){m.t=r.content.filter(function(b){return b.type==="text";}).map(function(b){return b.text;}).join("\n").trim()||"לא התקבלה תשובה. נסו לנסח אחרת.";return;}
      if(n>=8)throw new Error("busy");
      return Promise.all(uses.map(function(u){
        var i=u.input||{};m.steps.push((SAY[u.name]||function(){return "";})(i));draw();
        return load().then(function(){return TOOLS[u.name]?TOOLS[u.name](i):{error:"unknown tool"};}).catch(function(){return {error:"החיפוש נכשל"};}).then(function(o){return {type:"tool_result",tool_use_id:u.id,content:JSON.stringify(o)};});
      })).then(function(res){history.push({role:"user",content:res});return round(n+1);});
    });
  }
  round(0).catch(function(e){m.err=ERR[e.message]||"משהו השתבש. נסו שוב בעוד רגע.";history=history.slice(0,from);}).then(function(){clearTimeout(slow);m.wait="";busy=false;draw();end();});
}
function mic(b,inp){
  var SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){b.remove();return;}
  var r=null;b.onclick=function(){
    if(r){r.stop();return;}
    r=new SR();r.lang="he-IL";r.interimResults=true;b.classList.add("on");
    r.onresult=function(e){inp.value=Array.prototype.map.call(e.results,function(x){return x[0].transcript;}).join(" ");};
    r.onend=r.onerror=function(){r=null;b.classList.remove("on");inp.focus();};r.start();
  };
}
window.SongsBot={render:function(view,h){
  H=h;
  view.innerHTML='<div class="crumbs"><a class="back" href="#">→ כל הנושאים</a></div><div class="vh"><div class="em">🤖</div><div><h2>מצא לי שיר</h2><div class="meta">בוט שמכיר את כל שירי המאגר וחושב מה מתאים</div></div></div>'+
    '<div id="sb"><div id="sbLog" aria-live="polite"></div><form id="sbF"><input id="sbQ" aria-label="השאלה לבוט" placeholder="למשל: שיר שמתאים לשמואל א פרק ד" autocomplete="off" maxlength="1500"><button type="button" id="sbM" aria-label="הקלטה" title="לדבר במקום לכתוב">🎤</button><button id="sbGo">שליחה</button></form></div>';
  box=view.querySelector("#sb");var f=box.querySelector("#sbF"),q=box.querySelector("#sbQ");
  f.onsubmit=function(e){e.preventDefault();var t=q.value;if(busy)return;q.value="";ask(t);};
  mic(box.querySelector("#sbM"),q);
  box.addEventListener("click",function(e){var b=e.target.closest(".sbx button,.sbp");if(!b)return;e.stopPropagation();if(b.dataset.ids){var a=b.dataset.ids.split(",").map(Number);H.queue(a);H.play(H.byId(a[0]));}else ask(b.textContent);});
  load().catch(function(){});draw();view.scrollIntoView();
}};
})();
