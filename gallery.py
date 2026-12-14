"""Rank retained results separately from research notes and the review backlog."""
import html,json,re
from adjudicate import trivial

def esc(x): return html.escape(str(x))

def render(db,body,cursor,rate,counts,cards):
    groups={k:[] for k in ['精选','专项对照','其他成果','普通压缩','待核','历史','已拒绝']}
    def add(group,uid,card):
        groups.setdefault(group,[]).append(f'<div class="entry" data-id="{esc(uid)}">{card}</div>')
    curated=set()
    def candidate(r,detail,note):
        ev=json.loads(r['evidence'])
        ref=ev.get('reference') or {}
        difference=''
        if 'n' in detail:
            difference=f"<p>n = {esc(detail['n'])} · 候选 {esc(detail.get('candidate'))} · 参考 {esc(detail.get('reference'))} · 对照 {esc(detail.get('expected') or '未知')}</p>"
        return f"""<article><b>{esc(note)}</b><h2>{esc(r['uid'])} · {esc(ev['name'])}</h2>
        <p>{esc(ref.get('length','—'))} → {r['length']} 条 · {esc(ref.get('steps','—'))} → {r['steps']} 步（初筛）</p>
        {difference}<details><summary>程序对照 · {esc(r['utc'])}</summary><pre>{esc(r['code'])}</pre>
        <pre>{esc(ref.get('code','无参考'))}</pre><small>{esc(r['hash'])}</small></details></article>"""
    for uid,digest,record,note in db.execute('SELECT * FROM curated ORDER BY uid'):
        r=json.loads(record)
        curated.add((uid,digest))
        group='精选' if 'origin' not in r or (uid in ('A290106','A336651') and '/miner/' in r['origin']) else '专项对照'
        add(group,uid,candidate(r,{},'专项复核 · '+note)+f'<a href="exports/{digest}.asm" download>导出 ASM</a>')
    seen=set()
    grades={(u,h):s for u,h,s in db.execute('SELECT * FROM grading')}
    for r,card in cards:
        uid=r['uid']
        ev=json.loads(r['evidence'])
        ref=ev.get('reference') or {}
        note=grades.get((uid,r['hash']),'扩展验证通过')
        group='其他成果'
        if note.startswith('待核'): group='待核'
        elif uid in seen: group='历史'
        elif ref and trivial(r['code'],ref['code']):group='普通压缩'
        elif not ref or (ref['length']>=r['length']+2 and ref['steps']*3>=r['steps']*4):
            group='精选'
            note+=' · '+('快照无参考' if not ref else '结构压缩候选')
        if not note.startswith('待核'):seen.add(uid)
        add(group,uid,card.replace('<article>',f'<article><b>{esc(note)}</b>'))
    labels={'correction':'参考纠错线索','limited':'计算受限','routine':'普通压缩线索','dispute':'分歧','needs_data':'待补数据','pending':'待审','conflict':'证据冲突'}
    for r in db.execute('SELECT q.*,v.detail FROM review_queue q LEFT JOIN reviews v USING(uid,hash) ORDER BY ticket DESC'):
        uid=r['uid']
        if (uid,r['hash']) in curated: continue
        if r['status']=='rejected':
            add('已拒绝',uid,f"<p>{esc(uid)} · {esc(r['reason'])} · {esc(r['hash'][:12])}</p>")
            continue
        label=labels.get(r['status'],r['status'])
        add(label,uid,candidate(r,json.loads(r['detail'] or '{}'),label+' · '+r['reason']))
    sections=[]
    for label,items in groups.items():
        if not items:continue
        opened=' open' if label in ('精选','其他成果') else ''
        sections.append(f'<details class="bucket"{opened}><summary>{label} · {len(items)}</summary><div class="pages"></div>{"".join(items)}</details>')
    witnesses=''.join(f'<li>{esc(u)}({n}) = {esc(v)} · {esc(s)}</li>' for u,n,v,s in db.execute('SELECT * FROM witnesses ORDER BY rowid DESC'))
    page="""<style>body{background:#eef3f1;color:#163133}h1{font-size:2.2rem}summary{cursor:pointer;padding:.55rem 0}
    .bucket>summary{font-size:1.3rem;font-weight:bold;color:#006759}.bucket{border-top:1px solid #bdcfca;padding:.5rem}
    article b{color:#906019}small{overflow-wrap:anywhere}pre{background:#102d33;color:#def9ed}
    input,button{padding:.6rem 1rem;border:1px solid #89aaa2;border-radius:6px;font:inherit}button{cursor:pointer}</style>
    <h1>Σ　数学收藏馆 · 3.2</h1><input id="filter" type="search" placeholder="按编号搜索，如 365164">
    <p>精选按专项复核、快照缺口和压缩幅度排列。普通压缩线索尚未认证。复核记录与自动验证分别统计。</p>"""
    page+=f'<p>专项复核 {len(curated)} · 自动归档 {len(cards)} · 当前工单 {cursor:,} · 活跃吞吐 {rate:.1f}/秒</p>'
    page+=''.join(sections)+f'<details><summary>反例库</summary><ul>{witnesses}</ul></details>'
    page+="""<script>
    const field=document.getElementById('filter');
    for(const bucket of document.querySelectorAll('.bucket')){
      const all=[...bucket.querySelectorAll('.entry')], orig=bucket.open, nav=bucket.querySelector('.pages');
      function draw(p=0){
        const q=field.value.trim().toUpperCase(), items=all.filter(x=>x.dataset.id.includes(q));
        bucket.hidden=!items.length;
        all.forEach(x=>x.hidden=true);
        items.slice(p*12,p*12+12).forEach(x=>x.hidden=false);
        nav.replaceChildren();
        if(items.length>12){
          for(const [label,i] of [['上一页',p-1],['下一页',p+1]]){
            const b=document.createElement('button'); b.textContent=label;b.disabled=i<0||i*12>=items.length;
            b.onclick=()=>{draw(i);bucket.scrollIntoView()};nav.append(b);
          }
          nav.append(' '+(p+1)+' / '+Math.ceil(items.length/12));
        }
      }
      field.addEventListener('input',()=>{bucket.open=!!field.value||orig;draw()});draw();
    }
    </script>"""
    return body.replace('<main>','<main>'+page+'<details><summary>运行统计、旧版隔离与复验记录</summary>').replace('</main>','</details></main>')
