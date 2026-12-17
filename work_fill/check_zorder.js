const fs=require('fs');
const files=process.argv.slice(2);
let bad=0;
files.forEach(fp=>{
  const html=fs.readFileSync(fp,'utf8');
  const svg=html.slice(html.indexOf('<svg'), html.indexOf('</svg>')+6);
  const lastOpaque=Math.max(svg.lastIndexOf('<rect class="box"'), svg.lastIndexOf('<rect class="boxg"'));
  const firstText=svg.indexOf('<text');
  const tableOpaque=svg.indexOf('<rect class="box" x=')>=0 && svg.indexOf('class="tblr"')<0;
  const issues=[];
  if(lastOpaque>firstText) issues.push('opaque rect drawn after text (text would be hidden)');
  if(svg.indexOf('class="tblr"')<0 && svg.indexOf('this.X')>=0) issues.push('no transparent table rect');
  const name=fp.split(/[\\/]/).pop();
  console.log(name+'  lastOpaqueRect@'+lastOpaque+'  firstText@'+firstText+'  issues='+issues.length);
  issues.forEach(i=>{ console.log('    '+i); bad++; });
});
console.log(bad===0 ? 'Z-ORDER OK' : 'Z-ORDER PROBLEMS: '+bad);
