const {strict:assert}=require('node:assert'), {productSnapshot,fromTable}=require('./capture/parse');
const item={url:'https://detail.tmall.com/item.htm?id=900000000001',title:'测试款',text:'昵称\n参数信息\n材质\n木材\n120x50x0cm\n图文详情\n其他信息',pairs:[['材质','木材']],selection:''};
let x=productSnapshot(item);assert.equal(x.id,'900000000001');assert.equal(x.attrs.材质,'木材');assert(!x.excerpt.includes('昵称'));assert.equal(x.attrs.页面规格,'120x50x0cm');
assert.throws(()=>productSnapshot({...item,url:'https://abc.invalid/?id=900000000001'}));
let y=fromTable([[['关键词 复制关键词','搜索人数','点击率','支付转化率'],['样本','1.1万','70%','3.45%']]],'terms','2026-11');
assert.deepEqual(y[1],['样本','1.1万','3.45%','2026-11']);
assert.equal(fromTable([[['销售额'],['100'],['200']]],'sales','2026-11').length,1);
assert.deepEqual(fromTable([[['销售额'],['100'],['100']]],'sales','2026-11')[1],['2026-11','100']);
console.log('capture · 8 assertions passed');
