"""Offline HTML additions, with bounded lists and no untrusted active content."""
import html,json
from pathlib import Path

def esc(x):return html.escape(str(x))

def render(db,body,cursor,rate,counts):
    labels={'correction':'参考纠错线索','dispute':'待判分歧','conflict':'数据冲突','limited':'计算受限',
            'needs_data':'待补证据','routine':'普通压缩','pending':'排队中','rejected':'未通过'}
    def item(r):
        detail=json.loads(r['detail'] or '{}')
        ev=json.loads(r['evidence'])
        other=(ev.get('reference') or {}).get('code','无参考')
        diff=''
        if 'n' in detail:
            diff=f"<p>n = {detail['n']}　候选 {esc(detail.get('candidate'))}　参考 {esc(detail.get('reference'))}　独立值 {esc(detail.get('expected') or '未知')}</p>"
        return f"""<details><summary>{esc(r['uid'])} · {esc(r['reason'])} · {r['length']} 条</summary>
        <p>{esc(ev['name'])}</p>{diff}<small>{esc(r['utc'])} · 额外对照 {detail.get('extra_checked',0)} 项 · {esc(detail.get('source') or '无独立判定')}</small>
        <div class="pair"><div>候选<pre>{esc(r['code'])}</pre></div><div>参考<pre>{esc(other)}</pre></div></div></details>"""
    sections=[]
    for status,label in labels.items():
        if counts.get(status,0):
            rows=db.execute("""SELECT q.*,r.detail FROM review_queue q LEFT JOIN reviews r USING(uid,hash)
                WHERE q.status=? ORDER BY q.ticket DESC LIMIT 20""",(status,))
            sections.append(f'<section><h2>{label} · {counts[status]}</h2>'+''.join(map(item,rows))+'</section>')
    wit=''.join(f'<tr><td>{esc(u)}</td><td>{n}</td><td>{esc(v)}</td><td>{esc(s[:28])}</td></tr>'
        for u,n,v,s in db.execute('SELECT * FROM witnesses ORDER BY rowid DESC LIMIT 100'))
    ops=''.join(f'<tr><td>{m}</td><td>{t:,}</td><td>{w}</td></tr>' for m,t,w in db.execute('SELECT * FROM operators ORDER BY mode'))
    history=''.join(f'<li>{esc(u)} · {esc(steps)}</li>' for u,steps in db.execute(
        "SELECT uid,group_concat(length,' → ') FROM (SELECT uid,length FROM results ORDER BY rowid) GROUP BY uid HAVING count(*)>1 LIMIT 100"))
    nav="""<style>body{max-width:1080px;background:#f2f5f4;color:#192e35}
    h1{font-size:clamp(2rem,6vw,3.6rem);letter-spacing:-.04em}h2{font-size:1.3rem}
    section,article{background:white;border:1px solid #d6e0dc}summary{cursor:pointer;padding:.5rem 0;color:#146158}
    pre{background:#122f36;color:#d3f5eb;font:15px/1.6 monospace;border-radius:8px}
    nav{display:flex;flex-wrap:wrap;gap:1rem;padding:1rem 0;border-bottom:2px solid #15695b}
    nav a{text-decoration:none;font-weight:bold}td{font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
    .pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,345px),1fr));gap:1rem}
    .pair div{min-width:0}small{color:#52696b}</style>
    <nav><b>Σ　LODA / 3.0</b><a href="#collection">收藏</a><a href="#lab">鉴定室</a><a href="#cases">反例</a><a href="#history">演化</a></nav>"""
    more=f"""<section id="history"><h2>算法演化 · 指令数</h2><ul>{history}</ul>
    <details><summary>算子反馈 · 编号 / 工单 / 晋升</summary><table>{ops}</table></details></section>
    <h2 id="lab">鉴定室 · 各类最近 20 条</h2>{''.join(sections)}
    <section id="cases"><h2>反例库 · 最近 100 个判定点</h2><table><tr><th>数列</th><th>输入</th><th>期望值</th><th>来源</th></tr>{wit}</table></section>"""
    return body.replace('<main>', '<main>'+nav).replace('<article>','<article id="collection">',1).replace('</main>',more+'</main>')
