/* Functions that also run in the offline test suite. */
function productSnapshot(page) {
    const url=new URL(page.url), id=url.searchParams.get('id');
    if(!/(^|\.)(tmall|taobao)\.com$/.test(url.hostname)||!/^\d{6,20}$/.test(id||''))throw Error('请在含商品 ID 的已登录商品页使用');
    const text=page.text.replace(/\u00a0/g,' ').replace(/\r/g,'');
    const rows=text.split('\n').map(x=>x.trim()).filter(Boolean);
    const list=rows.filter(x=>/^\d{2,4}\s*[x×*]\s*\d{2,4}(?:\s*[x×*]\s*\d+)?\s*cm$/i.test(x));
    const attrs={};
    if(list.length)attrs['页面规格']=[...new Set(list)].join(' / ');
    for(const key of ['材质','品牌','是否组装','型号','风格','可定制选项','颜色分类','升降方式','板材厚度','升降范围']){
        const candidate=page.pairs.find(pair=>pair[0]===key&&pair[1]&&pair[1].length<500);
        if(candidate)attrs[key]=candidate[1];
    }
    let excerpt=page.selection;
    if(!excerpt){
        const n=rows.lastIndexOf('参数信息');
        if(n>=0){
            const end=rows.findIndex((v,i)=>i>n&&/^(图文详情|问大家|用户评价|本店推荐)$/.test(v));
            if(end>n)excerpt=rows.slice(n,end).join(' ').slice(0,1800);
        }
    }
    return {id,title:page.title.replace(/-tmall\.com天猫.*$/i,''),attrs,excerpt:excerpt.slice(0,2000)};
}
function tableValues(rows,names){
    const head=rows.find(row=>names.every(n=>row.some(c=>c.split(/[\s（(]/)[0]===n)));
    if(!head)return [];
    const idx=names.map(n=>head.findIndex(c=>c.split(/[\s（(]/)[0]===n));
    return rows.slice(rows.indexOf(head)+1).filter(r=>r.length===head.length).map(r=>idx.map(i=>r[i]));
}
function fromTable(tables,kind,period){
    const names=kind==='terms'?['关键词','搜索人数','支付转化率']:['销售额'];
    const rows=tables.flatMap(t=>tableValues(t,names));
    if(kind==='terms'){
        const valid=rows.filter(r=>/^[\d.,]+万?$/.test(r[1])&&/^[\d.]+%$/.test(r[2]));
        return [[...names,'周期'],...valid.map(r=>[...r,period])];
    }
    const valid=[...new Set(rows.flat().filter(v=>/^[\d.,]+[万亿]?$/.test(v)))];
    return [['月份','销售额'],...(valid.length===1?[[period,valid[0]]]:[])];
}
if(typeof module!=='undefined')module.exports={productSnapshot,fromTable};
