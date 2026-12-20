(o)=>{
 const R=__vs.renderer(),sc=__vs.scene(),cam0=__vs.camera();
 const W=480,H=320,rt=new THREE.WebGLRenderTarget(W,H,{depthBuffer:true});rt.depthTexture=new THREE.DepthTexture(W,H);rt.depthTexture.type=THREE.UnsignedIntType;
 const meshes=[],saved=[];
 const vis=x=>{for(let y=x;y;y=y.parent)if(!y.visible)return false;return true};
 const hid=[];sc.traverse(m=>{if(m.isMesh&&vis(m)){meshes.push(m)}else if((m.isLine||m.isPoints||m.isSprite)&&m.visible){hid.push(m);}});hid.forEach(m=>m.visible=false);
 const desc=m=>{const mt=Array.isArray(m.material)?m.material[0]:m.material;m.geometry.computeBoundingBox();const bb=m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);const sz=new THREE.Vector3(),c=new THREE.Vector3();bb.getSize(sz);bb.getCenter(c);
  return (m.name?m.name+' ':'')+(mt.color?'#'+mt.color.getHexString():'')+(mt.map?'+map':'')+(mt.side==2?' DS':'')+(mt.transparent?' TR':'')+(mt.polygonOffset?' PO':'')+' ['+[sz.x,sz.y,sz.z].map(v=>v.toFixed(2))+'] @'+[c.x,c.y,c.z].map(v=>v.toFixed(1))};
 meshes.forEach((m,i)=>{const id=i+1;saved.push([m.material,m.renderOrder,m.frustumCulled]);const mt=Array.isArray(m.material)?m.material[0]:m.material;
  m.material=new THREE.MeshBasicMaterial({color:new THREE.Color(((id>>16)&255)/255,((id>>8)&255)/255,(id&255)/255),side:mt.side,polygonOffset:mt.polygonOffset,polygonOffsetFactor:mt.polygonOffsetFactor,polygonOffsetUnits:mt.polygonOffsetUnits,toneMapped:false,alphaTest:0});});
 const enc=R.outputEncoding,tm=R.toneMapping,bg=sc.background,fog=sc.fog;R.outputEncoding=THREE.LinearEncoding;R.toneMapping=THREE.NoToneMapping;sc.background=new THREE.Color(0);sc.fog=null;
 const shadow=R.shadowMap.enabled;R.shadowMap.enabled=false;
 const cam=cam0.clone();cam.clearViewOffset&&cam.clearViewOffset();cam.aspect=W/H;
 const read=(near,sign)=>{meshes.forEach((m,i)=>m.renderOrder=sign*(i+1));cam.near=near;cam.updateProjectionMatrix();R.setRenderTarget(rt);R.clear();R.render(sc,cam);const buf=new Uint8Array(W*H*4);R.readRenderTargetPixels(rt,0,0,W,H,buf);R.setRenderTarget(null);return buf};
 const pairs={};let total=0;const shots=[];
 for(const v of o.views){cam.position.set(...v.p);cam.lookAt(...v.t);cam.updateMatrixWorld();
  const A=read(v.near||.3,1),B=read((v.near||.3)/o.weak,-1);
  const cv=document.createElement('canvas');cv.width=W;cv.height=H;const cx=cv.getContext('2d'),im=cx.createImageData(W,H);
  for(let i=0;i<W*H;i++){const y=H-1-Math.floor(i/W),x=i%W,j=(y*W+x)*4;im.data[j]=A[i*4]*0+((A[i*4+2]*37)%200);im.data[j+1]=((A[i*4+2]*91)%200);im.data[j+2]=((A[i*4+2]*53)%200);im.data[j+3]=255;const a=(A[i*4]<<16)|(A[i*4+1]<<8)|A[i*4+2],b=(B[i*4]<<16)|(B[i*4+1]<<8)|B[i*4+2];if(a!==b&&a&&b&&a<=meshes.length&&b<=meshes.length){im.data[j]=255;im.data[j+1]=0;im.data[j+2]=255;total++;const k=Math.min(a,b)+'-'+Math.max(a,b);pairs[k]=(pairs[k]||0)+1}}
  if(o.shots)shots.push((cx.putImageData(im,0,0),cv.toDataURL()))}
 meshes.forEach((m,i)=>{[m.material,m.renderOrder]=saved[i]});R.outputEncoding=enc;R.toneMapping=tm;sc.background=bg;sc.fog=fog;R.shadowMap.enabled=shadow;rt.dispose();hid.forEach(m=>m.visible=true);
 return {shots,total,pairs:Object.entries(pairs).sort((x,y)=>y[1]-x[1]).slice(0,60).map(([k,n])=>{const [a,b]=k.split('-').map(Number);return {n,a:desc(meshes[a-1]),b:desc(meshes[b-1])}})};
}
