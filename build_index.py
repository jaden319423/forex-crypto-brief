#!/usr/bin/env python3
"""重建合并站首页 index.html（FX + CRYPTO 双板块，列表视图 + 日历视图）。

与 forex-brief 本地版的差异：
- 无 WorkBuddy 云服务同步（GitHub Pages 纯静态）
- 页脚抓取状态表改为构建时直接读取 forex_news.json / news_items.json 静态生成
"""
import glob
import html
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))


def collect():
    items = []
    for f in sorted(glob.glob(os.path.join(BASE, '2026-*.html'))) + \
             sorted(glob.glob(os.path.join(BASE, 'weekly-*.html'))) + \
             sorted(glob.glob(os.path.join(BASE, 'crypto-*.html'))):
        fn = os.path.basename(f)
        data = open(f, encoding='utf-8').read()
        h1 = re.search(r'<h1>(.*?)</h1>', data, re.S)
        lede = re.search(r'<div class="lede">(.*?)</div>', data, re.S)
        if not lede:  # 币圈简报综述在 <section class="summary">
            lede = re.search(r'<section class="summary">.*?<p>(.*?)</p>', data, re.S)
        h1s = re.sub(r'<[^>]+>', '', h1.group(1)).strip() if h1 else fn
        ledes = re.sub(r'<[^>]+>', '', lede.group(1)) if lede else ''
        ledes = ledes.replace('今日综述：', '').replace('本期综述：', '').replace('本周综述：', '').strip()
        m = re.match(r'(.{40,110}?[。；])', ledes)
        snippet = m.group(1) if m else ledes[:110]
        date_m = re.match(r'(?:crypto-weekly-|crypto-|weekly-)?(\d{4}-\d{2}-\d{2})', fn)
        date = date_m.group(1) if date_m else fn
        items.append({
            'file': fn,
            'date': date,
            'h1': h1s,
            'snippet': snippet,
            'weekly': fn.startswith('weekly-') or fn.startswith('crypto-weekly-'),
            'crypto': fn.startswith('crypto-'),
            'weekend': '周末合刊' in h1s,
        })
    return items


def esc(s):
    return html.escape(s)


def status_table_html():
    """构建时读取两个抓取 JSON，静态生成页脚状态表（FX 与 CRYPTO 均聚合为一行）。"""
    rows = []
    fetched_at = ''
    fx = os.path.join(BASE, 'forex_news.json')
    cr = os.path.join(BASE, 'news_items.json')
    try:
        d = json.load(open(fx, encoding='utf-8'))
        fetched_at = d.get('fetched_at', '')
        # 按来源缩写聚合计数
        agg = {}      # abbr -> count
        failed = []   # 失败来源
        probes = []   # WAF 探测型来源
        n_urls = 0
        for s in d.get('sources', []):
            n_urls += 1
            abbr = s['source']
            if s.get('probe'):
                probes.append(abbr)
            elif s.get('ok'):
                agg[abbr] = agg.get(abbr, 0) + s.get('count', 0)
            else:
                failed.append(abbr)
        parts = ['%s %d条' % (k, v) for k, v in sorted(agg.items())]
        if probes:
            parts.append('%s WAF拦截·搜索通道' % '、'.join(sorted(set(probes))))
        ok_txt = '✓ 成功 ' + ' · '.join(parts) if parts else '✗ 失败'
        st = '<span style="color:#137333;font-weight:600;">%s</span>' % esc(ok_txt)
        fails = '、'.join(sorted(set(failed)))
        rows.append('<tr><td>FX ×%d 源</td><td>RSS×%d</td><td>%s</td><td>%s</td></tr>'
                    % (n_urls, n_urls, st, esc(fails) if fails else '0'))
    except Exception as e:
        rows.append('<tr><td colspan="4">forex_news.json 读取失败: %s</td></tr>' % esc(str(e)))
    try:
        d = json.load(open(cr, encoding='utf-8'))
        counts = {k: len(v) for k, v in d.get('sources', {}).items()}
        ok = '✓ 成功 ' + ' · '.join('%s %d条' % (k, n) for k, n in sorted(counts.items())) if counts else '✗ 失败'
        fails = '、'.join(sorted({f['source'] for f in d.get('failed', [])}))
        st = '<span style="color:#137333;font-weight:600;">%s</span>' % esc(ok)
        rows.append('<tr><td>CRYPTO ×10 源</td><td>RSS×4 + 网页×6</td><td>%s</td><td>%s</td></tr>'
                    % (st, esc(fails) if fails else '0'))
        if not fetched_at:
            fetched_at = d.get('fetched_at', '')
    except Exception as e:
        rows.append('<tr><td colspan="4">news_items.json 读取失败: %s</td></tr>' % esc(str(e)))
    meta = '抓取时间：<b>%s</b>（北京时间）' % esc(fetched_at) if fetched_at else ''
    return '\n'.join(rows), meta


def gold_section_html():
    """首页「黄金周初行情前瞻」栏目：读取 gold_analysis.json，缺失时返回空。"""
    gp = os.path.join(BASE, 'gold_analysis.json')
    if not os.path.exists(gp):
        return ''
    try:
        d = json.load(open(gp, encoding='utf-8'))
    except Exception:
        return ''
    chg = d.get('week_change_pct')
    chg_html = ''
    if chg is not None:
        color = '#b3261e' if chg >= 0 else '#137333'   # 涨红跌绿（中式行情惯例）
        arrow = '↑' if chg >= 0 else '↓'
        chg_html = (f'<span style="color:{color};font-weight:700;">{arrow} {chg:+.2f}%</span>'
                    f'<span style="color:var(--muted);font-size:12px;">（截至 {d.get("last_date","")} 收盘）</span>')
    return f'''
<div class="gold-zone">
  <div class="zone-title" style="color:#a16207;">🥇 黄金周初行情前瞻 <span style="font-weight:400;font-size:12.5px;color:var(--muted);">（每周一更新）最新 {esc(d.get("updated",""))} · 现货金 {d.get("price","")} 美元/盎司 {chg_html}</span></div>
  <p style="margin:6px 0 0;font-size:14.5px;line-height:1.85;">{esc(d.get("paragraph",""))}</p>
</div>'''


def build(items):
    daily = [i for i in reversed(items) if not i['weekly'] and not i['crypto']]
    weekly = sorted([i for i in items if i['weekly']],
                    key=lambda x: x['date'], reverse=True)
    crypto_daily = [i for i in reversed(items) if i['crypto'] and not i['weekly']]

    weekly_cards = ''
    # 置顶区只展示各类最新一份周报（FX 1 条 + CRYPTO 1 条），历史周报在日历视图查看
    latest_fx_weekly = next((i for i in weekly if not i['crypto']), None)
    latest_cr_weekly = next((i for i in weekly if i['crypto']), None)
    for it in [i for i in (latest_fx_weekly, latest_cr_weekly) if i]:
        cls = 'crypto-card' if it['crypto'] else 'fx-card'
        pill = ('<span class="pill crypto">CRYPTO</span>' if it['crypto']
                else '<span class="pill fx">FX</span>') + ' 每周总结 <span class="pill">WEEKLY</span>'
        weekly_cards += f'''
    <a class="card weekly-card {cls}" href="{it['file']}">
      <div class="card-date">{it['date']} {pill}</div>
      <div class="card-title">{esc(it['h1'])}</div>
      <div class="card-snip">{esc(it['snippet'])}</div>
    </a>'''

    cards = ''
    for idx, it in enumerate(daily):
        pill = '<span class="pill fx">FX</span>'
        pill += '<span class="pill weekend">周末合刊</span>' if it['weekend'] else ''
        extra = ' extra-card' if idx >= 6 else ''
        cards += f'''
    <a class="card fx-card{extra}" href="{it['file']}">
      <div class="card-date">{it['date']}{pill}</div>
      <div class="card-title">{esc(it['h1'])}</div>
      <div class="card-snip">{esc(it['snippet'])}</div>
    </a>'''

    crypto_cards = ''
    for idx, it in enumerate(crypto_daily):
        pill = '<span class="pill crypto">CRYPTO</span>'
        pill += '<span class="pill weekend">周末合刊</span>' if it['weekend'] else ''
        extra = ' extra-card' if idx >= 6 else ''
        crypto_cards += f'''
    <a class="card crypto-card{extra}" href="{it['file']}">
      <div class="card-date">{it['date']}{pill}</div>
      <div class="card-title">{esc(it['h1'])}</div>
      <div class="card-snip">{esc(it['snippet'])}</div>
    </a>'''

    def more_bar(n_total, limit=6):
        if n_total - limit <= 0:
            return ''
        return ('<div class="more-hint">过往报告详见<a href="javascript:void(0)" '
                'onclick="switchView(\'cal\')">日历视图</a></div>')

    fx_more = more_bar(len(daily))
    crypto_more = more_bar(len(crypto_daily))

    status_rows, status_meta = status_table_html()
    issues_json = json.dumps(items, ensure_ascii=False)

    page = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>行业简报 · FX 与 CRYPTO 每日归档</title>
<style>
  :root{
    --bg:#f6f7f9; --card:#ffffff; --ink:#1f2430; --muted:#6b7280;
    --accent:#0f4c81; --accent-soft:#eaf2f9; --line:#e5e8ec; --jp:#b45309;
  }
  *{margin:0;padding:0;box-sizing:border-box;}
  body{background:var(--bg);color:var(--ink);
    font-family:"PingFang SC","Microsoft YaHei","Noto Sans SC","Segoe UI",sans-serif;
    line-height:1.7;font-size:15px;padding:32px 16px 64px;}
  .wrap{max-width:980px;margin:0 auto;}
  header.masthead{background:var(--card);border:1px solid var(--line);border-radius:12px;
    padding:28px 32px 22px;margin-bottom:20px;}
  .kicker{font-size:12px;letter-spacing:.18em;color:var(--accent);font-weight:700;margin-bottom:6px;}
  h1{font-size:26px;line-height:1.3;margin-bottom:8px;}
  .sub{color:var(--muted);font-size:14px;}
  .sub a{color:var(--accent);text-decoration:none;}
  .gold-zone{background:linear-gradient(135deg,#fffbeb,#fef3c7);border:1px solid #fcd34d;border-left:4px solid #f59e0b;border-radius:10px;padding:14px 18px;margin-bottom:18px;}
  .toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:20px;}
  .seg{display:inline-flex;background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden;}
  .seg button{border:none;background:none;padding:7px 18px;font-size:13.5px;color:var(--muted);cursor:pointer;font-family:inherit;}
  .seg button.on{background:var(--accent);color:#fff;}
  .zone-title{font-size:13px;letter-spacing:.12em;color:var(--muted);font-weight:700;margin:0 0 10px 4px;}
  .weekly-zone{margin-bottom:22px;}
  a.card{display:block;background:var(--card);border:1px solid var(--line);border-radius:12px;
    padding:18px 22px;margin-bottom:12px;color:inherit;text-decoration:none;
    transition:border-color .15s, box-shadow .15s;}
  a.card:hover{border-color:var(--accent);box-shadow:0 2px 10px rgba(15,76,129,.08);}
  a.card.weekly-card{border-left:4px solid var(--accent);background:var(--accent-soft);}
  .card-date{font-size:12px;color:var(--muted);margin-bottom:6px;display:flex;align-items:center;gap:8px;}
  .card-title{font-size:16.5px;font-weight:700;margin-bottom:6px;}
  .card-snip{font-size:13.5px;color:var(--muted);display:-webkit-box;-webkit-line-clamp:2;
    -webkit-box-orient:vertical;overflow:hidden;}
  .pill{display:inline-block;font-size:11px;color:#fff;background:var(--accent);border-radius:4px;padding:0 7px;vertical-align:1px;}
  .pill.weekend{background:var(--jp);}
  .pill.crypto{background:#7c3aed;}
  .pill.fx{background:#0e7490;}
  a.card.crypto-card{border-left:4px solid #7c3aed;}
  a.card.fx-card{border-left:4px solid #0e7490;}
  a.card.extra-card{display:none;}
  .more-hint{text-align:center;margin:10px 0 4px;font-size:12px;color:var(--muted);}
  .more-hint a{color:var(--accent);text-decoration:none;font-weight:600;cursor:pointer;}
  .more-hint a:hover{text-decoration:underline;}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;}
  .grid a.card{margin-bottom:0;}
  .cal{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 24px;}
  .cal-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;}
  .cal-head b{font-size:17px;}
  .cal-nav{display:flex;gap:8px;}
  .cal-nav button{border:1px solid var(--line);background:none;border-radius:6px;padding:4px 12px;
    cursor:pointer;color:var(--ink);font-size:14px;font-family:inherit;}
  .cal-nav button:disabled{opacity:.35;cursor:not-allowed;}
  .cal-table{width:100%;border-collapse:collapse;}
  .cal-table th{font-size:12px;color:var(--muted);font-weight:600;padding:6px 0;border-bottom:1px solid var(--line);}
  .cal-table td{vertical-align:top;padding:4px;height:64px;border-bottom:1px dashed var(--line);}
  .cal-day{font-size:12px;color:var(--muted);padding:2px 5px;}
  .cal-table td.off .cal-day{color:#c9cdd4;}
  .cal-table td.today .cal-day{background:var(--jp);color:#fff;border-radius:4px;display:inline-block;}
  .cal-links{display:flex;flex-direction:column;gap:3px;margin-top:2px;}
  .cal-links a{font-size:11.5px;line-height:1.35;color:var(--accent);text-decoration:none;
    background:var(--accent-soft);border-radius:5px;padding:2px 6px;overflow:hidden;
    white-space:nowrap;text-overflow:ellipsis;display:block;}
  .cal-links a.wk{background:var(--jp);color:#fff;}
  .cal-links a.we{color:var(--jp);background:#fdf3e3;}
  .cal-links a.cr{background:#7c3aed;color:#fff;}
  .src-table{width:100%;border-collapse:collapse;font-size:13.5px;margin-bottom:14px;}
  .src-table td,.src-table th{padding:7px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;}
  .src-table th{font-size:12px;color:var(--muted);font-weight:600;}
  .src-table a{color:var(--accent);text-decoration:none;word-break:break-all;}
  footer{text-align:center;color:var(--muted);font-size:12px;margin-top:24px;line-height:1.9;}
  footer a{color:var(--accent);text-decoration:none;}
  .hidden{display:none;}
</style>
</head>
<body>
<div class="wrap">

<header class="masthead">
  <div class="kicker">FOREX &amp; CRYPTO BRIEF ARCHIVE · 行业简报</div>
  <h1>FX 行业简报 与 币圈行业简报</h1>
  <div class="sub">外汇来源：<a href="https://www.financemagnates.com/forex/" target="_blank">Finance Magnates</a> · <a href="https://fxnewsgroup.com/category/forex-news/retail-forex/" target="_blank">FX News Group</a> · <a href="https://financefeeds.com/" target="_blank">FinanceFeeds</a> · <a href="https://www.iosco.org/i-scan/" target="_blank">IOSCO I-SCAN</a>（Fazzaco 经搜索通道收录）｜币圈来源：CoinDesk · The Block · Cointelegraph · Decrypt · DL News · PANews · 律动BlockBeats · Odaily · Foresight News · 深潮TechFlow · 每日 06:30 · 周五每周总结 · 自动抓取编译 · 共 __ISSUES__ 期</div>
</header>

__GOLD__

<div class="toolbar">
  <div class="seg" id="seg-view">
    <button id="btn-list" class="on" onclick="switchView('list')">列表视图</button>
    <button id="btn-cal" onclick="switchView('cal')">日历视图</button>
  </div>
</div>

<div id="list-view">
  <div class="weekly-zone">
    <div class="zone-title">每周总结</div>
    __WEEKLY__
  </div>
  <div class="zone-block">
    <div class="zone-title">FX行业简报 FX（每日 06:30 · 周一为周末合刊 · 周五每周总结）</div>
    <div class="grid">
    __CARDS__
    </div>
    __FX_MORE__
  </div>
  <div class="zone-block">
    <div class="zone-title" style="color:#7c3aed;">币圈行业简报 CRYPTO（每日 06:30 · 周一为周末合刊 · 周五每周总结）</div>
    <div class="grid">
    __CRYPTO__
    </div>
    __CRYPTO_MORE__
  </div>
</div>

<div id="cal-view" class="hidden">
  <div class="cal">
    <div class="cal-head">
      <b id="cal-title">—</b>
      <div class="cal-nav">
        <button id="cal-prev" onclick="calMove(-1)">‹ 上月</button>
        <button id="cal-next" onclick="calMove(1)">下月 ›</button>
      </div>
    </div>
    <table class="cal-table">
      <thead><tr><th>一</th><th>二</th><th>三</th><th>四</th><th>五</th><th>六</th><th>日</th></tr></thead>
      <tbody id="cal-body"></tbody>
    </table>
  </div>
</div>

<footer>
  <div class="zone-title" style="text-align:left;">数据抓取状态（构建时快照）</div>
  <table class="src-table" style="margin-bottom:14px;">
    <thead><tr><th>来源</th><th>通道</th><th>成功抓取</th><th>失败</th></tr></thead>
    <tbody>
__STATUS_ROWS__
    </tbody>
  </table>
  <div style="font-size:12px;color:var(--muted);text-align:left;margin-bottom:10px;">__STATUS_META__</div>
  摘要为中文编译，具体表述以原文为准 · 各期末尾附原文直链 · 由 GitHub Actions 云端自动生成
</footer>

<script>
const ISSUES = __ISSUES_JSON__;

function switchView(v){
  document.getElementById('list-view').classList.toggle('hidden', v!=='list');
  document.getElementById('cal-view').classList.toggle('hidden', v!=='cal');
  document.getElementById('btn-list').classList.toggle('on', v==='list');
  document.getElementById('btn-cal').classList.toggle('on', v==='cal');
}

const byDate = {};
ISSUES.forEach(i => { (byDate[i.date] = byDate[i.date] || []).push(i); });
const dates = Object.keys(byDate).sort();
const minM = dates[0] ? dates[0].slice(0,7) : null;
const nowD = new Date();
const maxM = nowD.getFullYear()+'-'+String(nowD.getMonth()+1).padStart(2,'0');
let curM = maxM;
const todayStr = nowD.getFullYear()+'-'+String(nowD.getMonth()+1).padStart(2,'0')+'-'+String(nowD.getDate()).padStart(2,'0');

function shiftMonth(m, delta){
  const [y, mo] = m.split('-').map(Number);
  const d = new Date(y, mo-1+delta, 1);
  return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0');
}
function calMove(delta){
  const next = shiftMonth(curM, delta);
  if(minM && next < minM) return;
  if(next > maxM) return;
  curM = next; renderCal();
}
function renderCal(){
  const [y, mo] = curM.split('-').map(Number);
  document.getElementById('cal-title').textContent = y+'年'+mo+'月';
  document.getElementById('cal-prev').disabled = !!(minM && curM <= minM);
  document.getElementById('cal-next').disabled = curM >= maxM;
  const first = new Date(y, mo-1, 1);
  let startCol = (first.getDay()+6)%7;
  const daysIn = new Date(y, mo, 0).getDate();
  let html='', row='', col=0;
  for(let i=0;i<startCol;i++){ row+='<td class="off"></td>'; col++; }
  for(let d=1; d<=daysIn; d++){
    const ds = curM+'-'+String(d).padStart(2,'0');
    const iss = byDate[ds] || [];
    let links = '';
    iss.forEach(i=>{
      const cls = i.crypto ? 'cr' : (i.weekly ? 'wk' : (i.weekend ? 'we' : ''));
      const pre = i.crypto ? '币圈·' : 'FX·';
      const label = pre + (i.weekly ? '每周总结' : (i.weekend ? '周末合刊' : '每日简报'));
      links += '<a href="'+i['file']+'" class="'+cls+'" title="'+i.h1.replace(/"/g,'&quot;')+'">'+d+'日 '+label+'</a>';
    });
    const todayCls = ds===todayStr ? ' today' : '';
    row += '<td class="'+(iss.length?'':'off')+todayCls+'"><span class="cal-day">'+d+'</span><div class="cal-links">'+links+'</div></td>';
    col++;
    if(col===7){ html+='<tr>'+row+'</tr>'; row=''; col=0; }
  }
  if(col>0){ for(let i=col;i<7;i++) row+='<td class="off"></td>'; html+='<tr>'+row+'</tr>'; }
  document.getElementById('cal-body').innerHTML = html;
}
renderCal();
</script>

</div>
</body>
</html>'''

    page = (page.replace('__WEEKLY__', weekly_cards)
                .replace('__CARDS__', cards)
                .replace('__CRYPTO__', crypto_cards)
                .replace('__FX_MORE__', fx_more)
                .replace('__CRYPTO_MORE__', crypto_more)
                .replace('__GOLD__', gold_section_html())
                .replace('__ISSUES__', str(len(items)))
                .replace('__ISSUES_JSON__', issues_json)
                .replace('__STATUS_ROWS__', status_rows)
                .replace('__STATUS_META__', status_meta))

    out = os.path.join(BASE, 'index.html')
    open(out, 'w', encoding='utf-8').write(page)
    print('index.html rebuilt:', len(items), 'issues,', len(page), 'bytes')


if __name__ == '__main__':
    build(collect())
