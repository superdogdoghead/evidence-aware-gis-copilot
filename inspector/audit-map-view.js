/* Presentation-only map viewport for local evidence modes. Coordinates remain WGS84. */
"use strict";
class AuditMapView {
  constructor(canvas,onChange){
    this.canvas=canvas; this.onChange=onChange; this.key=null;
    this.center=null; this.baseScale=1; this.scale=1; this.drag=null; this.suppressUntil=0;
    canvas.tabIndex=0; canvas.classList.add("audit-map-viewport");
    canvas.addEventListener("wheel",e=>{
      if(!this.center)return;
      e.preventDefault();
      this.zoomBy(Math.exp(Math.max(-1,Math.min(1,-e.deltaY*.0018))),this._point(e));
    },{passive:false});
    canvas.addEventListener("pointerdown",e=>{
      if(!this.center||e.button!==0)return;
      this.suppressUntil=0;const p=this._point(e);
      this.drag={id:e.pointerId,start:p,center:this.center.slice(),moved:false};
      canvas.setPointerCapture?.(e.pointerId);
    });
    canvas.addEventListener("pointermove",e=>{
      if(!this.drag||e.pointerId!==this.drag.id)return;
      let p=this._point(e),dx=p[0]-this.drag.start[0],dy=p[1]-this.drag.start[1];
      if(!this.drag.moved&&Math.hypot(dx,dy)<5)return;
      this.drag.moved=true;canvas.classList.add("is-dragging");
      this.center=[this.drag.center[0]-dx/this.scale,this.drag.center[1]+dy/this.scale];
      this._redraw();
    });
    const finish=e=>{
      if(!this.drag||e.pointerId!==this.drag.id)return;
      if(this.drag.moved)this.suppressUntil=Date.now()+350;
      this.drag=null;canvas.classList.remove("is-dragging");
      if(canvas.hasPointerCapture?.(e.pointerId))canvas.releasePointerCapture(e.pointerId);
    };
    canvas.addEventListener("pointerup",finish);canvas.addEventListener("pointercancel",finish);
    canvas.addEventListener("lostpointercapture",finish);
    canvas.addEventListener("keydown",e=>{
      if(!this.center)return;
      if(["+","=","-","_","ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home"].includes(e.key)){
        e.preventDefault();
        if(e.key==="+"||e.key==="=")this.zoomBy(1.25);
        else if(e.key==="-"||e.key==="_")this.zoomBy(.8);
        else if(e.key==="Home")this.fit();
        else this.panBy(e.key==="ArrowLeft"?60:e.key==="ArrowRight"?-60:0,e.key==="ArrowUp"?60:e.key==="ArrowDown"?-60:0);
      }
    });
  }
  static mercator(c){
    const lat=Math.max(-85,Math.min(85,c[1]))*Math.PI/180;
    return [c[0],Math.log(Math.tan(Math.PI/4+lat/2))*180/Math.PI];
  }
  static inverse(c){return [c[0],(2*Math.atan(Math.exp(c[1]*Math.PI/180))-Math.PI/2)*180/Math.PI]}
  _point(e){const r=this.canvas.getBoundingClientRect();return [(e.clientX-r.left)*this.canvas.width/r.width,(e.clientY-r.top)*this.canvas.height/r.height]}
  eventPoint(e){return Date.now()<this.suppressUntil?null:this._point(e)}
  _redraw(){if(this.onChange)this.onChange()}
  _fitBounds(lo,hi,maxScale=Infinity){
    const dx=Math.max(hi[0]-lo[0],1e-7),dy=Math.max(hi[1]-lo[1],1e-7);
    this.center=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2];
    this.scale=Math.min(maxScale,Math.min((this.canvas.width-80)/dx,(this.canvas.height-80)/dy));
  }
  setExtent(rawMin,rawMax){
    if(!Array.isArray(rawMin)||!Array.isArray(rawMax)||![...rawMin,...rawMax].every(Number.isFinite))return false;
    const key=[...rawMin,...rawMax].join("|");
    if(key===this.key)return false;
    this.key=key;this.extent=[AuditMapView.mercator(rawMin),AuditMapView.mercator(rawMax)];
    this._fitBounds(...this.extent);this.baseScale=this.scale;return true;
  }
  reset(){this.key=null;this.center=null;this.extent=null;this.drag=null;this.suppressUntil=0}
  fit(){if(!this.extent)return;this._fitBounds(...this.extent);this._redraw()}
  project(c){
    if(!this.center)return [0,0];const p=AuditMapView.mercator(c);
    return [this.canvas.width/2+(p[0]-this.center[0])*this.scale,this.canvas.height/2-(p[1]-this.center[1])*this.scale];
  }
  screenToWgs(p){
    if(!this.center)return [0,0];
    return AuditMapView.inverse([this.center[0]+(p[0]-this.canvas.width/2)/this.scale,this.center[1]-(p[1]-this.canvas.height/2)/this.scale]);
  }
  centerWgs(){return this.center?AuditMapView.inverse(this.center):[0,0]}
  boundsWgs(){return [this.screenToWgs([0,this.canvas.height]),this.screenToWgs([this.canvas.width,0])]}
  metresPerPixel(lat=this.centerWgs()[1]){return 111319.49079327358*Math.max(.01,Math.cos(lat*Math.PI/180))/this.scale}
  zoomRatio(){return this.scale/this.baseScale}
  zoomBy(factor,p=[this.canvas.width/2,this.canvas.height/2]){
    if(!this.center||!Number.isFinite(factor)||factor<=0)return;
    const next=Math.max(this.baseScale*.25,Math.min(this.baseScale*40,this.scale*factor));
    const dx=p[0]-this.canvas.width/2,dy=p[1]-this.canvas.height/2;
    this.center=[this.center[0]+dx/this.scale-dx/next,this.center[1]-dy/this.scale+dy/next];
    this.scale=next;this._redraw();
  }
  panBy(dx,dy){if(!this.center)return;this.center=[this.center[0]-dx/this.scale,this.center[1]+dy/this.scale];this._redraw()}
  // Reveal an out-of-view point by the smallest pan needed, preserving zoom.
  revealPoint(coordinate,padding=40){
    if(!this.center||!Array.isArray(coordinate)||!coordinate.slice(0,2).every(Number.isFinite))return;
    const [x,y]=this.project(coordinate),clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
    const dx=clamp(x,padding,this.canvas.width-padding)-x,dy=clamp(y,padding,this.canvas.height-padding)-y;
    if(dx||dy)this.panBy(dx,dy);
  }
  focusGeometry(g){
    if(!g||!g.coordinates||!this.center)return;
    const lo=[Infinity,Infinity],hi=[-Infinity,-Infinity];
    const walk=c=>{
      if(typeof c[0]==="number"){
        const p=AuditMapView.mercator(c);for(let i=0;i<2;i++){lo[i]=Math.min(lo[i],p[i]);hi[i]=Math.max(hi[i],p[i])}
      }else if(Array.isArray(c))c.forEach(walk);
    };walk(g.coordinates);
    if(!lo.every(Number.isFinite)||!hi.every(Number.isFinite))return;
    this._fitBounds(lo,hi,this.baseScale*40);this._redraw();
  }
}
window.AuditMapView=AuditMapView;
