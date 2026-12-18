(() => {
  const selectors = '.auth-wrap,.mast,.rail,.care>header,.care #visit,.care #signin,.care #manage'
  const reduce = matchMedia('(prefers-reduced-motion: reduce)')
  const ns = 'http://www.w3.org/2000/svg'
  const make = (name, props) => {
    const node = document.createElementNS(ns, name)
    for (const [k,v] of Object.entries(props)) node.setAttribute(k,v)
    return node
  }
  const svg = make('svg',{width:0,height:0,'aria-hidden':true})
  svg.style.position='absolute'
  const defs=make('defs',{})
  svg.append(defs)
  document.body.append(svg)
  const tracked=new Map()
  let uid=0
  // Encode the inward normal of each rounded edge. The central area is neutral.
  function lens(el){
    const w=el.clientWidth,h=el.clientHeight
    if(!w||!h||!CSS.supports('backdrop-filter','url(#rim)')||w*h>1450000)return
    const r=Math.min(parseFloat(getComputedStyle(el).borderRadius),w/2,h/2)
    const edge=tracked.get(el)
    if(!edge||edge.size===w+'x'+h+'x'+r)return
    edge.size=w+'x'+h+'x'+r
    const c=document.createElement('canvas')
    c.width=w;c.height=h
    const ctx=c.getContext('2d')
    ctx.fillStyle='rgb(128,128,0)';ctx.fillRect(0,0,w,h)
    const im=ctx.getImageData(0,0,w,h)
    for(let y=0;y<h;y++){
      for(let x=0;x<w;x++){
        if(y>r+10&&y<h-r-10&&x>10&&x<w-11){x=w-11;continue}
        const dx=x+.5-w/2,dy=y+.5-h/2
        const a=Math.max(0,Math.abs(dx)-w/2+r),b=Math.max(0,Math.abs(dy)-h/2+r)
        const len=Math.hypot(a,b),d=r-len
        if(!len||d<0||d>10)continue
        const f=122*Math.sin(Math.PI*(d/10)**.62)/len
        const i=(y*w+x)*4
        im.data[i]=128-Math.sign(dx)*a*f
        im.data[i+1]=128-Math.sign(dy)*b*f
      }
    }
    ctx.putImageData(im,0,0)
    const filter=make('filter',{id:edge.id,x:0,y:0,width:'100%',height:'100%', 'color-interpolation-filters':'sRGB'})
    filter.append(make('feImage',{href:c.toDataURL(),preserveAspectRatio:'none',result:'map',width:'100%',height:'100%'}),
      make('feDisplacementMap',{in:'SourceGraphic',in2:'map',scale:22,xChannelSelector:'R',yChannelSelector:'G'}))
    edge.filter?.remove()
    defs.append(filter);edge.filter=filter
    el.style.setProperty('--lens','url(#'+edge.id+')')
  }
  function navSlide(){
    const active=document.querySelector('.mast nav button[aria-pressed=true]')
    if(!active)return
    const nav=active.parentElement
    nav.style.setProperty('--left',active.offsetLeft+'px')
    nav.style.setProperty('--width',active.offsetWidth+'px')
    nav.classList.add('ready')
  }
  const resize=new ResizeObserver(entries=>{
    for(const item of entries)lens(item.target)
    navSlide()
  })
  let queued=false
  function sync(){
    if(queued)return
    queued=true
    requestAnimationFrame(()=>{
      queued=false
      for(const [el,e] of tracked)if(!el.isConnected){
        resize.unobserve(el);e.filter?.remove();tracked.delete(el)
      }
      for(const el of document.querySelectorAll(selectors)){
        if(tracked.has(el))continue
        tracked.set(el,{id:'rim-'+ ++uid})
        el.classList.add('liquid-edge')
        resize.observe(el)
      }
      navSlide()
    })
  }
  sync()
  new MutationObserver(sync).observe(document.querySelector('#app')||document.querySelector('.care'),{childList:true,subtree:true,attributes:true,attributeFilter:['aria-pressed','hidden']})
  document.fonts.ready.then(navSlide)
  let frame=0
  document.addEventListener('pointermove',event=>{
    if(reduce.matches||frame||event.pointerType==='touch')return
    frame=requestAnimationFrame(()=>{
      frame=0
      const el=event.target.closest?.('.liquid-edge')
      if(!el)return
      const box=el.getBoundingClientRect()
      el.style.setProperty('--lx',event.clientX-box.left+'px')
      el.style.setProperty('--ly',event.clientY-box.top+'px')
    })
  },{passive:true})
})()
