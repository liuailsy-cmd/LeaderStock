'use strict';
function breadthPlot(data){
 if(!data?.total)return '';
 const groups=[['rising','上涨'],['flat','平盘'],['falling','下跌'],['unknown','无数据']]
  .filter(([k])=>k!=='unknown'||data[k]>0);
 const history=data.history?.length>1?'<details><summary>查看近 '+data.history.length+' 个收盘日的涨跌家数</summary>'+
  table(['行情日','上涨','平盘','下跌','无数据'],data.history.map(r=>[r.day,r.rising,r.flat,r.falling,r.unknown].map(esc)))+'</details>':'';
 return '<figure class="reportPlot"><figcaption>全市场涨跌分布<small>本地收盘行情 · '+esc(data.day)+' · '+esc(data.total)+' 只</small></figcaption>'+
  '<div class="breadthTrack" aria-hidden="true">'+groups.map(([k])=>'<i class="'+k+'" style="width:'+100*data[k]/data.total+'%"></i>').join('')+'</div>'+
  '<div class="breadthKey">'+groups.map(([k,label])=>'<span><i class="'+k+'"></i>'+label+' <b>'+esc(data[k])+'</b> 只</span>').join('')+'</div>'+history+'</figure>';
}

// Compare a single, consistently measured column. The original table stays visible.
function comparisonPlot(headers,rows){
 if(rows.length<2||rows.length>12||rows.some(r=>r.length!==headers.length))return '';
 const labels=rows.map(row=>row[0]);
 if(new Set(labels).size!==rows.length||labels.some(l=>!l||l.length>25))return '';
 for(let j=1;j<headers.length;j++){
  const title=headers[j];
  if(/代码|日期|时间|排名|序号/.test(title))continue;
  const points=rows.map(row=>row[j].match(/^([+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(%|％|家|只|板|次|元|亿|亿元|万元|天|倍|个百分点)?$/));
  if(points.some(p=>!p)||new Set(points.map(p=>p[2])).size!==1)continue;
  if(!points[0][2]&&!/数量|家数|只数|涨跌幅|收益率|换手率|连板|成交额|涨幅|跌幅|[（(](?:%|元|亿元|万元|家|只|板)[)）]/.test(title))continue;
  const values=points.map(p=>Number(p[1].replaceAll(',','').replace('−','-')));
  if(values.some(n=>!Number.isFinite(n))||new Set(values).size<2)continue;
  const min=Math.min(0,...values),max=Math.max(0,...values),range=max-min;
  if(!Number.isFinite(range))continue;
  const zero=-min/range*100;
  return '<figure class="reportPlot"><figcaption>'+esc(title)+'对比<small>按原表顺序</small></figcaption>'+
   values.map((n,i)=>'<div class="comparison"><span>'+esc(labels[i])+'</span><div aria-hidden="true">'+
    '<i class="'+(n<0?'negative':'positive')+'" style="left:'+(zero+Math.min(0,n)/range*100)+'%;width:'+Math.abs(n)/range*100+'%"></i>'+
    '<b style="left:'+zero+'%"></b></div><strong>'+esc(points[i][0])+'</strong></div>').join('')+'</figure>';
 }
 return '';
}
