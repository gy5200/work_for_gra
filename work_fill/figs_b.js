const { Fig, emit } = require('./figlib.js');

/* ---------- 图 2-3 重替换示例 ---------- */
{
  const f = new Fig();
  // 替换前
  f.pi(40,70,'a').pi(40,140,'b').pi(40,230,'c');
  f.node(150,100,'n1').node(150,180,'n2').node(265,140,'R');
  f.N += '<circle class="n" cx="150" cy="280" r="17" style="fill:#eeeeee"/>';
  f.T += '<text class="t" x="150" y="284.6" text-anchor="middle">x</text>';
  f.edge(40,70,150,100,{r1:0});
  f.edge(40,70,150,180,{r1:0});
  f.edge(40,140,150,100,{r1:0});
  f.edge(40,230,150,180,{r1:0});
  f.edge(150,100,265,140,{be:true});
  f.edge(150,180,265,140,{be:true});
  f.edge(40,140,150,280,{r1:0,be:true});
  f.edge(40,230,150,280,{r1:0,be:true});
  f.line(282,140,315,140);
  f.B += '<circle class="bu" cx="286.5" cy="140" r="3.6"/>';
  f.text(320,144,'R','s','start');
  f.dashed(112,68,180,140,'#a33');
  f.text(202,58,'MFFC：3 个节点','s','start');
  f.text(175,300,'已有节点 x = b + c（除子）','s','start');
  f.text(190,330,'(a) 替换前：R = a·b + a·c','s');
  // 箭头
  f.arrow(390,160,440,160);
  f.text(415,150,'重替换','s');
  // 替换后
  f.pi(470,120,'a');
  f.N += '<circle class="n" cx="470" cy="200" r="17" style="fill:#eeeeee"/>';
  f.T += '<text class="t" x="470" y="204.6" text-anchor="middle">x</text>';
  f.node(580,160,'R');
  f.edge(470,120,580,160,{r1:0});
  f.edge(470,200,580,160,{});
  f.line(597,160,630,160);
  f.text(635,164,'R','s','start');
  f.text(600,232,'新增 1 个节点，删除 3 个节点','s');
  f.text(600,250,'净减少 2 个节点','s');
  f.text(545,330,'(b) 替换后：R = a·x','s');
  emit('fig2-3', 700, 345, f.svg(700,345));
}

/* ---------- 图 2-4 resub 对单个节点的搜索流程 ---------- */
{
  const f = new Fig();
  const rows = [
    ['常量检查（Quit）：0 个新节点','box'],
    ['相等节点检查（Divs0）：0 个新节点','box'],
    ['N = 0 或 m = 1 ？','boxg'],
    ['除子分类（DivsS）：不产生替换','box'],
    ['单节点搜索（Divs1）：1 个新节点','box'],
    ['N = 1 或 m = 2 ？','boxg'],
    ['三文字搜索（Divs12）：2 个新节点','box'],
    ['两文字项推导（DivsD）：不产生替换','box'],
    ['双节点搜索（Divs2）：2 个新节点','box'],
    ['N = 2 或 m = 3 ？','boxg'],
    ['三节点搜索（Divs3）：3 个新节点','box'],
    ['搜索结束','box']
  ];
  const X=270, W=235, H=28, G=14, Y0=48;
  const y = i => Y0 + i*(H+G);
  rows.forEach((r,i)=> f.box(X, y(i), W, H, [r[0]], r[1]));
  for(let i=0;i<rows.length-1;i++) f.arrow(X+W/2, y(i)+H, X+W/2, y(i+1)-1);
  [2,5,9].forEach(i=>{
    f.arrow(X+W, y(i)+H/2, X+W+55, y(i)+H/2);
    f.box(X+W+60, y(i), 165, H, ['是：结束，不替换'],'boxg');
    f.text(X+W/2+12, y(i)+H+11, '否','s');
  });
  const hit=[0,1,4,6,8,10];
  hit.forEach(i=> f.line(X, y(i)+H/2, X-22, y(i)+H/2));
  f.line(X-22, y(0)+H/2, X-22, y(10)+H/2);
  f.arrow(X-22, y(4)+H/2, X-70, y(4)+H/2);
  f.box(30, y(4)-8, 165, 44, ['找到替换：','应用并更新网络'],'box');
  f.text(60, y(0)+H/2+4, '命中','s','start');
  f.text(30, y(11)+H+26, '注：m 为最大无扇出锥的大小，N 为允许新增的节点数；灰底框为提前结束的条件。','s','start');
  emit('fig2-4', 780, y(11)+H+45, f.svg(780, y(11)+H+45));
}

/* ---------- 图 2-5 GBDT 的推理路径 ---------- */
{
  const f = new Fig();
  f.box(20,127,88,38,['特征向量 x'],'box');
  const trees=[150,225,300];
  trees.forEach((cx,i)=>{
    f.arrow(108,146, cx-30, 146);
    const pts={r:[cx,95],l:[cx-18,135],rr:[cx+18,135],ll:[cx-27,178],lr:[cx-9,178],rl:[cx+9,178],rr2:[cx+27,178]};
    const E=(a,b,w)=>{ f.E += '<line class="e" style="stroke-width:'+w+'" x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+'"/>'; };
    E(pts.r,pts.l,1.1); E(pts.r,pts.rr,1.1);
    E(pts.l,pts.ll,1.1); E(pts.l,pts.lr,1.1);
    E(pts.rr,pts.rl,1.1); E(pts.rr,pts.rr2,1.1);
    E(pts.r,pts.l,2.4); E(pts.l,pts.lr,2.4);
    Object.values(pts).forEach(p=>{ f.N += '<circle class="n" cx="'+p[0]+'" cy="'+p[1]+'" r="6"/>'; });
    f.text(pts.lr[0], pts.lr[1]+19, ['0.12','-0.08','0.05'][i], 's');
    f.text(cx, 72, '树 '+(i+1), 's');
  });
  f.text(370,150,'…','t');
  f.arrow(335,146,385,146);
  f.box(390,127,110,38,['z = Σ f_k(x)'],'box');
  f.arrow(505,146,540,146);
  f.box(545,127,130,38,['p = 1/(1+e^(−z))'],'box');
  f.arrow(680,146,712,146);
  f.box(717,127,98,38,['p < 阈值 ？'],'boxg');
  f.arrow(815,140,845,95);
  f.box(850,70,92,36,['继续搜索'],'box');
  f.arrow(815,152,845,197);
  f.box(850,180,92,36,['跳过剩余搜索'],'box');
  f.text(832,92,'否','s');
  f.text(832,196,'是','s');
  f.text(20,262,'注：树中加粗的路径是样本 x 经过的路径；推理时每棵树只需沿一条路径比较特征值与阈值。','s','start');
  emit('fig2-5', 960, 280, f.svg(960,280));
}
