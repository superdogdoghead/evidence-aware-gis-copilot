/* Viewport math only; actual browser gesture tests live in mode acceptance scripts. */
const assert=require("node:assert/strict");global.window={};require("../inspector/audit-map-view.js");
const events={},canvas={width:1000,height:500,classList:{add(){},remove(){}},addEventListener(n,f){events[n]=f},getBoundingClientRect(){return {left:0,top:0,width:500,height:250}},setPointerCapture(){},hasPointerCapture(){return false}};let updates=0;
const view=new window.AuditMapView(canvas,()=>updates++),lo=[-74.009,40.676],hi=[-74.005,40.679];
assert.equal(view.setExtent(lo,hi),true);assert.equal(view.setExtent(lo,hi),false);const initial=view.centerWgs(),ratio=view.zoomRatio(),anchor=[710,180],geo=view.screenToWgs(anchor);
view.zoomBy(2,anchor);assert.equal(view.zoomRatio(),ratio*2);const after=view.project(geo);assert.ok(Math.hypot(after[0]-anchor[0],after[1]-anchor[1])<1e-6);assert.equal(view.setExtent(lo,hi),false);assert.equal(view.zoomRatio(),ratio*2);
view.panBy(60,-80);assert.notDeepEqual(view.centerWgs(),initial);view.fit();assert.equal(view.zoomRatio(),1);assert.deepEqual(view.centerWgs(),initial);
view.focusGeometry({type:"Polygon",coordinates:[[[lo[0],lo[1]],[lo[0]+.0002,lo[1]],[lo[0]+.0002,lo[1]+.0002],[lo[0],lo[1]]]]});assert.ok(view.zoomRatio()>1);assert.ok(view.metresPerPixel()>0);assert.ok(updates>=4);
view.fit();const old=view.centerWgs();events.pointerdown({button:0,pointerId:1,clientX:200,clientY:100});events.pointermove({pointerId:1,clientX:250,clientY:120});events.pointerup({pointerId:1});assert.notDeepEqual(view.centerWgs(),old);assert.equal(view.eventPoint({clientX:250,clientY:120}),null);
view.reset();assert.equal(view.center,null);assert.equal(view.setExtent(lo,hi),true);assert.deepEqual(view.centerWgs(),initial);console.log("AUDIT MAP VIEW MATH PASS");