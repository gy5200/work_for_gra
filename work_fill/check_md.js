const fs=require('fs');
const p=process.argv[2];
const lines=fs.readFileSync(p,'utf8').split('\n');
const issues=[];
let figs=0,tabs=0,eqs=0,heads=0;
lines.forEach((s,i)=>{
  const n=i+1;
  if(/^!\[/.test(s)){
    figs++;
    if(lines[i+1]!=='') issues.push('L'+n+' 图片后缺少空行');
    else if(!/^图 2-\d+ /.test(lines[i+2]||'')) issues.push('L'+n+' 图片后不是中文图题: '+(lines[i+2]||''));
  }
  if(/^图 2-\d+ /.test(s)){
    if(lines[i+1]!=='') issues.push('L'+n+' 中文图题后缺少空行');
    else if(!/^Figure 2-\d+ /.test(lines[i+2]||'')) issues.push('L'+n+' 缺少英文图题: '+(lines[i+2]||''));
  }
  if(/^表 2-\d+ /.test(s)){
    tabs++;
    if(lines[i+1]!=='') issues.push('L'+n+' 表题后缺少空行');
    else if(!/^\|---/.test(lines[i+2]||'')) issues.push('L'+n+' 表题后不是表格: '+(lines[i+2]||''));
  }
  if(/（2-\d+）\s*$/.test(s) && !/^图|^表/.test(s)) eqs++;
  if(/^#{1,3} /.test(s)) heads++;
  if(/^\|/.test(s) && !/^\|---/.test(s)){
    const cells=s.split('|').length;
    if(i>0 && /^\|/.test(lines[i-1]) && lines[i-1].split('|').length!==cells) issues.push('L'+n+' 表格列数不一致');
  }
});
console.log('lines='+lines.length+' headings='+heads+' figures='+figs+' tables='+tabs+' equations='+eqs+' issues='+issues.length);
issues.forEach(x=>console.log('  '+x));
