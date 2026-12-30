const el=id=>document.getElementById(id);
const message=m=>el('msg').textContent=m;
const clean=v=>String(v).replace(/[\r\n\t]+/g,' ').trim();
const safe=v=>/^[=+@-]/.test(v)?"'"+v:v;
const tsv=rows=>rows.map(r=>r.map(v=>safe(clean(v))).join('\t')).join('\n');
const headers={profile:['维度','分类','占比','周期'],reviews:['日期','评价内容','追评内容','评价ID'],questions:['问题','回答','问题ID']};
const reset=()=>{el('save').disabled=true;el('preview').value='';message('')};
el('mode').onchange=reset;
el('read').onclick=async()=>{
    reset();
    try{
        const mode=el('mode').value,period=clean(el('period').value);
        if(headers[mode]){
            el('preview').value=tsv([headers[mode]])+'\n';
            message('粘贴已获准使用的表格行。画像仅填目标竞品的对比人群比例。');
        }else{
            const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
            const [{result:p}]=await chrome.scripting.executeScript({target:{tabId:tab.id},args:[mode],func:function(mode){
                const host=location.hostname;
                if(mode==='terms'||mode==='sales'){
                    if(!/(^|\.)ecbis\.cn$/.test(host))return {error:'请在 BI 相应数据页使用'};
                    const txt=e=>e.innerText.trim().replace(/\s+/g,' ');
                    const ts=Array.from(document.querySelectorAll('table')).filter(t=>t.getClientRects().length)
                      .map(t=>Array.from(t.rows).slice(0,501).map(r=>Array.from(r.cells,txt)));
                    return {tables:ts};
                }
                if(!/(^|\.)(tmall|taobao)\.com$/.test(host)||!/^\d{6,20}$/.test(new URL(location.href).searchParams.get('id')||''))return {error:'请在商品详情页使用'};
                const selection=window.getSelection().toString().slice(0,2000);
                const pairs=[];
                for(const tr of document.querySelectorAll('table tr,dl')){
                    const cells=Array.from(tr.querySelectorAll('th,td,dt,dd'),n=>n.innerText.trim());
                    for(let i=0;i<cells.length-1;i+=2)pairs.push(cells.slice(i,i+2));
                }
                return {url:location.href,title:document.title,text:mode==='item'?document.body.innerText.slice(0,80000):'',selection,pairs};
            }});
            if(p.error)throw Error(p.error);
            if(p.tables){
                let rows=fromTable(p.tables,mode,period);
                el('preview').value=tsv(rows)+'\n';
                message(rows.length<2?'未识别到唯一有效表格，请从已核对的页面粘贴指定列。':'核对 '+(rows.length-1)+' 行、商品 ID 与实际月份。表格仅覆盖页面已加载部分。');
            }else{
                if(mode==='clip'&&!p.selection)throw Error('请先在页面选中需要的商品参数');
                let d=productSnapshot(p);el('id').value=d.id;
                el('preview').value=JSON.stringify(d,null,2);
                message('识别到 '+Object.keys(d.attrs).length+' 个参数。补核后再保存。摘录仅供复核，不直接作为卖点。');
            }
        }
        el('save').disabled=false;
    }catch(e){message(e.message)}
};
el('save').onclick=()=>{
    try{
        const mode=el('mode').value,id=clean(el('id').value),v=el('preview').value.trim();
        if(mode!=='terms'&&!/^\d{6,20}$/.test(id))throw Error('请填有效商品 ID');
        let name,body;
        if(mode==='item'||mode==='clip'){
            let d=JSON.parse(v);
            if(d.id!==id)throw Error('编号不一致');
            name='capture-'+id+'.json';body=JSON.stringify(d,null,2);
        }else{
            if(!v.includes('\n'))throw Error('只有表头，未记录数据');
            name=mode+(mode==='terms'?'':'-'+id)+'.tsv';
            body='\uFEFF'+tsv(v.split(/\r?\n/).map(r=>r.split('\t')));
        }
        const u=URL.createObjectURL(new Blob([body],{type:'application/octet-stream'}));
        const a=document.createElement('a');a.href=u;a.download=name;a.click();
        setTimeout(()=>URL.revokeObjectURL(u),1500);
        message('下载后在工作台导入 '+name+'。如有同名文件，先核对后合并。');
    }catch(e){message(e.message)}
};
