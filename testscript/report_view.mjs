import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const page=vm.createContext({actions:{},URL});
for(const name of ['js/utils','components/tables','components/readable','components/reportPlots','components/report','components/sources','components/activity']){
 vm.runInContext(readFileSync(new URL('../frontend/public/'+name+'.js',import.meta.url),'utf8'),page);
}
const text='## 结论\n测试\n## 分析\n|行业|涨幅|\n|---|---|\n|甲|+3%|\n|乙|-2%|\n## 数据完整性\nquery_data 读取 quotes，money_flow 未更新\n## 风险\n<script>';
const counts={day:'2020-12-25',rising:3,flat:0,falling:2,total:5,unknown:0};
const html=page.rich(text,{...counts,history:[counts,{...counts,day:'2020-12-24'}]});
assert.match(html,/breadthTrack/);
assert.match(html,/2020-12-24/);
assert.match(html,/class="negative"/);
assert.match(html,/主力资金/);
assert.doesNotMatch(html,/query_data|quotes|money_flow|<script>/);
assert.equal(page.comparisonPlot(['名称','代码'],[['甲','002212'],['乙','600001']]),'');
assert.equal(page.comparisonPlot(['名称','涨幅'],[['甲','10%'],['乙','未更新']]),'');
assert.equal(page.comparisonPlot(['名称','金额'],[['甲','10元'],['乙','2亿元']]),'');
assert.match(page.rich('[来源](https://example.org/quotes)'),/href="https:\/\/example.org\/quotes"/);
const call={id:1,name:'query_data',params:{dataset:'limit_up',fields:['code','pct'],order_by:[{field:'pct',direction:'desc'}]}};
const details=page.activityBody({activity:{steps:[{id:1}],calls:[call]}});
assert.doesNotMatch(details,/query_data|limit_up|order_by|pct|fields|dataset/);
assert.match(details,/涨停股票/);
assert.match(details,/涨跌幅/);

const sources=page.sourceList({sources:[{id:1,dataset:'quotes',date:'2020-12-25'},
 {id:2,url:'https://example.org/filing',title:'公司公告',summary:'<script>'},
 {id:3,url:'javascript:alert(1)'},{id:1,dataset:'quotes'}]});
assert.equal(sources.length,2);
const report=page.rich('收盘[1] [公告](https://example.org/filing) [99]',null,true,sources);
assert.equal(report.match(/class="citation"/g).length,2);
assert.match(report,/收盘行情/);
assert.doesNotMatch(report,/<script>/);
assert.match(report,/\[99\]/);
assert.match(page.sourceCard(sources[1]),/noopener noreferrer/);

const longTurn={activity:{steps:Array.from({length:60},(_,i)=>({title:'步骤'+i})),calls:[]}};
assert.match(page.activityBody(longTurn),/查看更早的 28 个步骤/);
assert.doesNotMatch(page.activityBody(longTurn),/步骤0</);
assert.match(page.activityBody(longTurn,64),/步骤0</);
assert.equal(page.sourceList({activity:{}}).length,0);

const group={rows:[{name:'甲'.repeat(210),code:'<script>'}],total:35,offset:1};
assert.equal(Array.from(page.evidencePreview([group])).length,201);
assert.doesNotMatch(page.evidenceTable(group,0),/<script>/);
assert.match(page.evidenceTable(group,0),/匹配 35 条/);

const activity={calls:[],steps:[],stage:'分析研究问题'};
assert.match(page.activityView({activity}),/aria-expanded="true"/);
for(const state of [{writing:true},{answer:'已完成'},{error:'已中断'}]){
 assert.match(page.activityView({activity,...state}),/aria-expanded="false"/);
}
