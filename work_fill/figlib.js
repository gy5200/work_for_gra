const fs = require('fs');
const path = require('path');
const OUT = process.argv[2] || '.';
const FONT = '"Times New Roman","SimSun",serif';
const STYLE = `<style>
text{font-family:${FONT};fill:#000}
.t{font-size:13px}
.s{font-size:11.5px}
.m{font-size:12px}
.n{fill:#fff;stroke:#000;stroke-width:1.2}
.e{stroke:#000;stroke-width:1.2;fill:none}
.bu{fill:#fff;stroke:#000;stroke-width:1.1}
.dsh{fill:none;stroke-width:1.2;stroke-dasharray:5,4}
.box{fill:#fff;stroke:#000;stroke-width:1.2}
.boxg{fill:#f4f4f4;stroke:#000;stroke-width:1.2}
.tblr{fill:none;stroke:#000;stroke-width:1.2}
.arr{stroke:#000;stroke-width:1.2;fill:none}
</style>`;
const DEFS = '<defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#000"/></marker></defs>';

class Fig {
  constructor(){ this.E=''; this.N=''; this.B=''; this.T=''; this.X=''; }
  node(x,y,label,r=17){ this.N+=`<circle class="n" cx="${x}" cy="${y}" r="${r}"/>`; this.T+=`<text class="t" x="${x}" y="${y+4.6}" text-anchor="middle">${label}</text>`; return this; }
  pi(x,y,label){ this.T+=`<text class="t" x="${x}" y="${y+4.6}" text-anchor="middle">${label}</text>`; return this; }
  edge(x1,y1,x2,y2,o={}){
    const r1 = o.r1===undefined?17:o.r1, r2 = o.r2===undefined?17:o.r2;
    const dx=x2-x1, dy=y2-y1, L=Math.hypot(dx,dy), ux=dx/L, uy=dy/L;
    this.E+=`<line class="e" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`;
    if(o.bs) this.B+=`<circle class="bu" cx="${x1+ux*(r1+4.5)}" cy="${y1+uy*(r1+4.5)}" r="3.6"/>`;
    if(o.be) this.B+=`<circle class="bu" cx="${x2-ux*(r2+4.5)}" cy="${y2-uy*(r2+4.5)}" r="3.6"/>`;
    return this;
  }
  text(x,y,s,cls='t',anchor='middle'){ this.T+=`<text class="${cls}" x="${x}" y="${y}" text-anchor="${anchor}">${s}</text>`; return this; }
  dashed(x,y,w,h,color='#1f4e79'){ this.X+=`<rect class="dsh" x="${x}" y="${y}" width="${w}" height="${h}" rx="8" stroke="${color}"/>`; return this; }
  box(x,y,w,h,lines,cls='box'){
    this.X+=`<rect class="${cls}" x="${x}" y="${y}" width="${w}" height="${h}" rx="3"/>`;
    const n=lines.length;
    lines.forEach((s,i)=>{ this.T+=`<text class="s" x="${x+w/2}" y="${y+h/2+(i-(n-1)/2)*15+4}" text-anchor="middle">${s}</text>`; });
    return this;
  }
  line(x1,y1,x2,y2,cls='e'){ this.E+=`<line class="${cls}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`; return this; }
  arrow(x1,y1,x2,y2){ this.E+=`<line class="arr" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" marker-end="url(#ah)"/>`; return this; }
  table(x,y,cols,rows,cw=38,rh=18){
    const w=cols.length*cw, h=(rows.length+1)*rh;
    this.X+=`<rect class="tblr" x="${x}" y="${y}" width="${w}" height="${h}"/>`;
    for(let i=1;i<cols.length;i++) this.line(x+i*cw,y,x+i*cw,y+h);
    for(let j=1;j<=rows.length;j++) this.line(x,y+j*rh,x+w,y+j*rh);
    cols.forEach((c,i)=> this.text(x+i*cw+cw/2, y+13, c, 's'));
    rows.forEach((r,j)=> r.forEach((c,i)=> this.text(x+i*cw+cw/2, y+(j+1)*rh+13, String(c), 's')));
    return this;
  }
  svg(w,h){
    const body=[this.E,this.X,this.N,this.B,this.T].join('');
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${STYLE}${DEFS}<rect width="${w}" height="${h}" fill="#fff"/>${body}</svg>`;
  }
}
function emit(name,w,h,svgText){
  const html='<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff}svg{display:block}</style></head><body>'+svgText+'</body></html>';
  fs.writeFileSync(path.join(OUT,name+'.html'), html, 'utf8');
  console.log(name+' '+w+'x'+h);
}
module.exports = { Fig, emit };
