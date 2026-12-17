const fs=require('fs');
const files=process.argv.slice(2);
const size={t:13,s:11.5,m:12};
files.forEach(fp=>{
  const html=fs.readFileSync(fp,'utf8');
  const svg=html.slice(html.indexOf('<svg'), html.indexOf('</svg>')+6);
  const W=+svg.match(/width="(\d+)"/)[1], H=+svg.match(/height="(\d+)"/)[1];
  const texts=[...svg.matchAll(/<text class="(\w+)" x="([-\d.]+)" y="([-\d.]+)" text-anchor="(\w+)">([\s\S]*?)<\/text>/g)]
    .map(m=>({cls:m[1],x:+m[2],y:+m[3],anchor:m[4],s:m[5]}));
  const boxes=texts.map(t=>{
    const f=size[t.cls]||12; let w=0;
    for(const ch of t.s){ w += (ch.charCodeAt(0)>255? f : f*0.55); }
    const x1 = t.anchor==='middle'? t.x-w/2 : (t.anchor==='start'? t.x : t.x-w);
    return {x1,x2:x1+w,y1:t.y-f,y2:t.y+3,s:t.s};
  });
  const out=[];
  boxes.forEach((b,i)=>{
    if(b.x1<0||b.x2>W||b.y1<0||b.y2>H) out.push('OUT ['+b.s.slice(0,24)+'] '+b.x1.toFixed(0)+','+b.y1.toFixed(0)+' -> '+b.x2.toFixed(0)+','+b.y2.toFixed(0));
    for(let j=i+1;j<boxes.length;j++){
      const c=boxes[j];
      if(b.x1<c.x2-1&&c.x1<b.x2-1&&b.y1<c.y2-1&&c.y1<b.y2-1) out.push('OVERLAP ['+b.s.slice(0,16)+'] x ['+c.s.slice(0,16)+']');
    }
  });
  const circs=[...svg.matchAll(/<circle class="(?:n|bu)" cx="([-\d.]+)" cy="([-\d.]+)" r="([\d.]+)"/g)].map(m=>({x:+m[1],y:+m[2],r:+m[3]}));
  circs.forEach(c=>{ if(c.x-c.r<0||c.x+c.r>W||c.y-c.r<0||c.y+c.r>H) out.push('CIRCLE OUT '+c.x+','+c.y); });
  console.log(fp.split(/[\\/]/).pop()+'  '+W+'x'+H+'  texts='+texts.length+' circles='+circs.length+' issues='+out.length);
  out.slice(0,14).forEach(o=>console.log('    '+o));
});
