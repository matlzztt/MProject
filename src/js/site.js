(function(){
  const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const mobile=()=>innerWidth<700;
  let Z=10;
  let tidy=null;

  // slide footers, like the deck
  const sls=[...document.querySelectorAll('.sl')];
  sls.forEach((s,i)=>{const f=document.createElement('div');f.className='sl-foot px mono';
    f.innerHTML='<span class="brand"><svg class="mark"><use href="#mark"/></svg>matlzztt</span><span class="nm">'+s.dataset.name+'</span><span><b>'+String(i+1).padStart(2,'0')+'</b> / '+String(sls.length).padStart(2,'0')+'</span>';
    s.appendChild(f)});
  const prog=document.getElementById('prog');
  addEventListener('scroll',()=>{const h=document.documentElement.scrollHeight-innerHeight;prog.style.width=(h>0?scrollY/h*100:0)+'%'},{passive:true});

  // apps open full screen over the site, routed on the hash
  const decode=id=>{const b=atob(document.getElementById(id).textContent.trim());const u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return new TextDecoder().decode(u)};
  // B5: the badge was hard-coded to a green "Live" for every app, next to the
  // words "live hardware temperatures". Each app now says what it actually is.
  // S7: the card is the registry. Its href names apps/<key>/, and its data-*
  // attributes carry the title and badge, so adding a project is one edit.
  const APPS={};
  document.querySelectorAll('a.app-card[href^="#"]').forEach(c=>{
    APPS[c.getAttribute('href').slice(1)]={title:c.dataset.appTitle,badge:c.dataset.badge,real:c.dataset.real==='1'};
  });
  const view=document.getElementById('appview'),vf=view.querySelector('.av-frame'),
        vt=view.querySelector('.av-title'),vb=view.querySelector('.live-label');
  // A4: an app opened from its card gets its own history entry ({app:key}),
  // so Back - the phone's included - closes the app instead of leaving the
  // site. A5: while it is open, everything behind it is inert, so Tab cannot
  // walk out of the dialog into a page nobody can see; closing hands focus
  // back to whatever opened it.
  let lastY=0,current=null,opener=null,bg=[];
  function openApp(key){
    const app=APPS[key];if(!app||current===key)return;
    if(current===null){lastY=scrollY;opener=document.activeElement}
    current=key;vt.textContent=app.title;vf.innerHTML='';
    vb.textContent=app.badge;view.dataset.real=app.real?'1':'0';
    const f=document.createElement('iframe');f.title=app.title+' — '+app.badge;f.src='apps/'+key+'/index.html';vf.appendChild(f);
    f.addEventListener('load',()=>{try{f.contentWindow.addEventListener('keydown',e=>{if(e.key==='Escape')view.querySelector('.av-close').click()})}catch(_){}});
    if(!bg.length){bg=[...document.body.children].filter(e=>e!==view&&!e.inert);bg.forEach(e=>e.inert=true)}
    view.inert=false;view.hidden=false;document.documentElement.classList.add('app-open');requestAnimationFrame(()=>{if(current!==null)view.classList.add('in')});
    view.querySelector('.av-close').focus({preventScroll:true});
  }
  function closeApp(){
    if(current===null)return;current=null;
    bg.forEach(e=>e.inert=false);bg=[];
    // The app goes now, not after the fade: one still loading can call focus()
    // as it starts (thermo does) and pull focus into a frame about to be
    // removed, which drops it on <body>. Inert keeps Tab out of the fading bar.
    vf.innerHTML='';view.inert=true;
    view.classList.remove('in');document.documentElement.classList.remove('app-open');
    scrollTo(0,lastY);
    // Focus goes back now, and again once the fade is over if the browser
    // dropped it on <body> in between (Chrome can, as the removed frame's
    // focus is cleaned up). Only ever back to the card - never stolen from
    // something the visitor has moved to since.
    const o=opener&&opener!==document.body&&opener.isConnected?opener:null;opener=null;
    if(o)o.focus({preventScroll:true});
    setTimeout(()=>{if(current!==null)return;view.hidden=true;
      if(o&&o.isConnected&&(!document.activeElement||document.activeElement===document.body))o.focus({preventScroll:true})},reduce?0:350);
  }
  // The close button and Escape step back over the app's own entry when there
  // is one; an app reached by a pasted link has none, so its hash is dropped.
  function requestClose(){
    if(current===null)return;
    if(history.state&&history.state.app===current){history.back();return}
    try{history.replaceState(null,'',location.pathname+location.search)}catch(_){}
    closeApp();
  }
  function route(){const k=location.hash.slice(1);APPS[k]?openApp(k):closeApp()}
  view.querySelector('.av-close').addEventListener('click',requestClose);
  addEventListener('keydown',e=>{if(e.key==='Escape'&&current!==null)requestClose()});
  addEventListener('popstate',route);
  addEventListener('hashchange',route);
  document.querySelectorAll('.app-card').forEach(c=>c.addEventListener('click',e=>{e.preventDefault();const k=c.getAttribute('href').slice(1);if(current===k)return;try{history.pushState({app:k},'','#'+k)}catch(_){}openApp(k)}));
  if(APPS[location.hash.slice(1)])openApp(location.hash.slice(1));
  const plays=[...document.querySelectorAll('[data-play]')].map(root=>{
    const items=[...root.querySelectorAll(':scope > .obj')].map(el=>({el,root,
      ox:+el.dataset.x, oy:+el.dataset.y, mx:el.dataset.mx!==undefined?+el.dataset.mx:+el.dataset.x, my:el.dataset.my!==undefined?+el.dataset.my:+el.dataset.y,
      r0:+(el.dataset.r||0), spring:el.hasAttribute('data-spring'),
      fx:null, fy:null, r:+(el.dataset.r||0), x:0,y:0,vx:0,vy:0,tilt:0,raf:0}));
    return {root,items};
  });
  function bounds(it){
    const W=it.root.clientWidth,H=it.root.clientHeight,w=it.el.offsetWidth,h=it.el.offsetHeight;
    if(it.spring) return {minX:-w*.4,maxX:W-w*.25,minY:-h*.3,maxY:H-h*.3,W,H,w,h};
    return {minX:0,maxX:Math.max(0,W-w),minY:0,maxY:Math.max(0,H-h),W,H,w,h};
  }
  function home(it){const m=mobile();return {fx:m?it.mx:it.ox,fy:m?it.my:it.oy}}
  function place(it){
    const b=bounds(it);
    const f=it.fx===null?home(it):{fx:it.fx,fy:it.fy};
    if(it.spring){it.x=b.minX+(b.maxX-b.minX)*Math.min(1,f.fx/1.3);it.y=b.minY+(b.maxY-b.minY)*f.fy}
    else{it.x=b.maxX*f.fx;it.y=b.maxY*f.fy}
    draw(it);
  }
  function draw(it){it.el.style.transform='translate3d('+it.x.toFixed(1)+'px,'+it.y.toFixed(1)+'px,0) rotate('+(it.r+it.tilt).toFixed(2)+'deg)'}
  function save(it){const b=bounds(it);if(it.spring)return;it.fx=b.maxX?it.x/b.maxX:0;it.fy=b.maxY?it.y/b.maxY:0}
  function layout(){plays.forEach(p=>p.items.forEach(place))}

  plays.forEach(p=>p.items.forEach(it=>{
    const el=it.el;
    el.addEventListener('pointerdown',e=>{
      if(e.button>0)return;
      e.preventDefault();
      cancelAnimationFrame(it.raf);el.classList.remove('anim');
      el.setPointerCapture(e.pointerId);el.classList.add('grab');el.style.zIndex=++Z;
      let lx=e.clientX,ly=e.clientY,lt=performance.now();const sx=e.clientX-it.x,sy=e.clientY-it.y;
      it.vx=it.vy=0;
      const move=ev=>{
        const b=bounds(it),t=performance.now(),dt=Math.max(1,t-lt);
        const nx=Math.min(b.maxX,Math.max(b.minX,ev.clientX-sx)),ny=Math.min(b.maxY,Math.max(b.minY,ev.clientY-sy));
        it.vx=.6*it.vx+.4*((ev.clientX-lx)/dt*16);it.vy=.6*it.vy+.4*((ev.clientY-ly)/dt*16);
        it.x=nx;it.y=ny;it.tilt=reduce?0:Math.max(-14,Math.min(14,it.vx*.8));
        lx=ev.clientX;ly=ev.clientY;lt=t;draw(it);
        if(it.root.closest('.cover'))tidy.hidden=false;
      };
      const up=()=>{
        el.removeEventListener('pointermove',move);el.removeEventListener('pointerup',up);el.removeEventListener('pointercancel',up);
        el.classList.remove('grab');
        if(it.spring){springBack(it);return}
        if(reduce){it.tilt=0;draw(it);save(it);return}
        coast(it);
      };
      el.addEventListener('pointermove',move);el.addEventListener('pointerup',up);el.addEventListener('pointercancel',up);
    });
  }));
  function coast(it){
    const step=()=>{
      const b=bounds(it);
      it.x+=it.vx;it.y+=it.vy;it.vx*=.92;it.vy*=.92;it.tilt*=.85;
      if(it.x<b.minX){it.x=b.minX;it.vx=-it.vx*.55}if(it.x>b.maxX){it.x=b.maxX;it.vx=-it.vx*.55}
      if(it.y<b.minY){it.y=b.minY;it.vy=-it.vy*.55}if(it.y>b.maxY){it.y=b.maxY;it.vy=-it.vy*.55}
      draw(it);
      if(Math.abs(it.vx)+Math.abs(it.vy)+Math.abs(it.tilt)>.08)it.raf=requestAnimationFrame(step);else{it.tilt=0;draw(it);save(it)}
    };
    it.raf=requestAnimationFrame(step);
  }
  function springBack(it){
    const sx=it.x,sy=it.y;it.fx=null;place(it);const tx=it.x,ty=it.y;it.x=sx;it.y=sy;
    if(reduce){it.x=tx;it.y=ty;it.tilt=0;draw(it);return}
    let vx=0,vy=0;
    const step=()=>{vx=(vx+(tx-it.x)*.06)*.86;vy=(vy+(ty-it.y)*.06)*.86;it.x+=vx;it.y+=vy;it.tilt*=.9;draw(it);
      if(Math.abs(tx-it.x)+Math.abs(ty-it.y)+Math.abs(vx)+Math.abs(vy)>.3)it.raf=requestAnimationFrame(step);else{it.x=tx;it.y=ty;it.tilt=0;draw(it)}};
    it.raf=requestAnimationFrame(step);
  }
  function animateTo(p,fn){
    p.items.forEach(it=>{cancelAnimationFrame(it.raf);fn(it);if(!reduce)it.el.classList.add('anim');place(it);});
    setTimeout(()=>p.items.forEach(it=>it.el.classList.remove('anim')),950);
  }
  const hero=plays[0];
  tidy=document.querySelector('[data-reset]');
  tidy.onclick=()=>{animateTo(hero,it=>{it.fx=null;it.fy=null;it.r=it.r0});tidy.hidden=true};
  let rt;addEventListener('resize',()=>{clearTimeout(rt);rt=setTimeout(layout,80)});
  layout();
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(layout);
  addEventListener('load',layout);

})();

/* stacked tabs */
(()=>{
  const secs=[...document.querySelectorAll('body > .sl, body > .foot')], NS=secs.length-1, rail=document.getElementById('tabs');
  const mob=matchMedia('(max-width:700px)'),on=()=>!mob.matches;
  // A2: derived, never measured mid-scroll. getBoundingClientRect().bottom is only
  // the pinned height while the page is at the top; reading it during a scroll
  // wrote a large negative `top` onto every section.
  const navEl=document.querySelector('.nav');
  const navh=()=>navEl.offsetHeight+(parseFloat(getComputedStyle(navEl).top)||0);
  const tabs=secs.map((s,i)=>{
    s.style.zIndex=i+1;if(s.classList.contains('foot'))return null;
    const a=document.createElement('a');a.className='tab px'+(s.classList.contains('dark')?' dk':'');if(s.id)a.href='#'+s.id;
    a.innerHTML='<b>'+String(i+1).padStart(2,'0')+' / '+(s.dataset.name||'')+'</b><span>'+String(i+1).padStart(2,'0')+' / '+String(NS).padStart(2,'0')+'</span>';
    a.addEventListener('click',e=>{e.preventDefault();go(s);mark(s)});rail.appendChild(a);return a});
  let tops=[];
  // Rail geometry comes from CSS (--tab-slim, --tab-last) and is read once per
  // measure(), at rest - never during a scroll or a hover transition (S2, S2b).
  const root=document.documentElement;
  const cssPx=name=>parseFloat(getComputedStyle(root).getPropertyValue(name))||0;
  let SL=0,LT=0,bodySize='';
  const sizeKey=r=>Math.round(r.width)+'x'+Math.round(r.height);
  function measure(){
    SL=cssPx('--tab-slim');LT=cssPx('--tab-last');
    secs.forEach(s=>{s.style.position='relative';s.style.top=''});
    document.body.classList.toggle('stack',on());
    if(!on()){secs.forEach(s=>{s.style.position='';s.style.removeProperty('--c')});tops=secs.map(s=>{let t=0,e=s;while(e){t+=e.offsetTop;e=e.offsetParent}return t});land();return}
    tops=secs.map(s=>{let t=0,e=s;while(e){t+=e.offsetTop;e=e.offsetParent}return t});
    secs.forEach(s=>{s.style.position='';s.style.top=Math.min(navh(),innerHeight-s.offsetHeight)+'px'});
    bodySize=sizeKey(document.body.getBoundingClientRect());
    tick();land();
  }
  // A3: every trigger funnels into one measure() per frame. The ResizeObserver
  // ignores the body size measure() itself left behind, so measuring cannot
  // re-trigger itself.
  let queued=false;
  function schedule(){if(queued)return;queued=true;requestAnimationFrame(()=>{queued=false;measure()})}
  function go(s,instant){const i=secs.indexOf(s),o={top:0};if(instant)o.behavior='instant';
    o.top=on()?Math.max(0,tops[i]-navh()-Math.max(0,i-1)*SL-(i?LT:0)+1):Math.max(0,tops[i]-navh());scrollTo(o)}
  // A4: section links scroll the stack themselves, so they also write the
  // section into the address bar - replaced, not pushed, so Back still leaves
  // the page rather than replaying every click. #top clears it.
  function mark(s){try{history.replaceState(null,'',s.id&&s.id!=='top'?'#'+s.id:location.pathname+location.search)}catch(_){}}
  // A link to a section (/#contact) lands like a click would. The browser's own
  // jump cannot: positions only settle once measure() has stacked the page, so
  // every measure() re-lands until the visitor takes over or the intro is done.
  let pending=(()=>{const t=document.getElementById(decodeURIComponent(location.hash.slice(1)));return t&&t.id!=='top'&&secs.includes(t)?t:null})();
  function land(){if(pending)go(pending,true)}
  ['wheel','touchstart','keydown','pointerdown'].forEach(ev=>addEventListener(ev,()=>{pending=null},{once:true,passive:true}));
  setTimeout(()=>{pending=null},3000);
  function tick(){
    if(!on())return;
    const y=scrollY, nh=navh();
    let last=-1;
    secs.forEach((s,i)=>{
      const nxt=secs[i+1];
      // how much of this section the next one is covering (0..1)
      let c=0;
      if(nxt){const vt=tops[i+1]-y; c=Math.min(1,Math.max(0,(innerHeight-vt)/(innerHeight-nh)))}
      s.style.setProperty('--c',c.toFixed(3));
      const passed=nxt&&(tops[i+1]-y)<=nh+railOffset(i)+2;
      if(tabs[i])tabs[i].classList.toggle('on',!!passed);if(passed)last=i;
    });
    tabs.forEach((t,i)=>t&&t.classList.toggle('last',i===last));
  }
  function railOffset(i){return Math.max(0,i)*SL+LT}
  addEventListener('scroll',tick,{passive:true});
  addEventListener('resize',schedule);
  addEventListener('load',schedule);
  setTimeout(schedule,2600); // after the 2.4 s intro
  new ResizeObserver(es=>{if(sizeKey(es[es.length-1].contentRect)!==bodySize)schedule()}).observe(document.body);
  document.querySelectorAll('a[href^="#"]').forEach(a=>{const t=document.getElementById(a.getAttribute('href').slice(1));
    if(t&&secs.includes(t))a.addEventListener('click',e=>{e.preventDefault();go(t);mark(t)})});
  measure();
})();

/* footer hard pulse */
(()=>{
  const f=document.getElementById('foot'),st=f.querySelector('.foot-stage'),C=['#FF4A1C','#FFC400','#00C48C','#2E6BFF'];
  f.addEventListener('click',e=>{
    if(e.target.closest('a'))return;
    C.forEach((c,i)=>{const r=document.createElementNS('http://www.w3.org/2000/svg','svg');r.setAttribute('class','f-hard');
      r.innerHTML='<use href="#mark"/>';r.style.stroke=c;r.style.animationDelay=(i*.07)+'s';st.insertBefore(r,st.firstChild);
      r.addEventListener('animationend',()=>r.remove())});
    f.classList.remove('hit');void f.offsetWidth;f.classList.add('hit');setTimeout(()=>f.classList.remove('hit'),180);
    const h=f.querySelector('.foot-hint');if(h)h.remove();
  });
  f.querySelector('a[href="#top"]').addEventListener('click',e=>{e.preventDefault();scrollTo({top:0});try{history.replaceState(null,'',location.pathname+location.search)}catch(_){}});
})();
