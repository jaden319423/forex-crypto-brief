#!/usr/bin/env python3
"""黄金周初行情前瞻：抓取 XAU/USD 日线（stooq 免费 CSV）→ LLM 生成一段话前瞻 → gold_analysis.json。

- 数据：https://stooq.com/q/d/l/?s=xauusd&i=d （日期,开盘,高,低,收盘,成交量）
- 输出 gold_analysis.json: {updated, price, week_change_pct, week_range, paragraph}
- 供 build_index.py 渲染首页「黄金周初行情前瞻」栏目；工作流仅周一（或手动触发）调用。
"""
import json
import os
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
BJT = timezone(timedelta(hours=8))


def _yahoo(sym):
    """Yahoo chart API 单 symbol 尝试，返回 rows 或 None。"""
    r = requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d',
                     timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
    res = r.json().get('chart', {}).get('result') or []
    res = res[0] if res else None
    if not (res and res.get('timestamp')):
        return None
    ts = res['timestamp']
    q = res['indicators']['quote'][0]
    rows = []
    for i, t in enumerate(ts):
        c = q['close'][i]
        if c is None:
            continue
        rows.append({'date': datetime.utcfromtimestamp(t).strftime('%Y-%m-%d'),
                     'open': q['open'][i] or c, 'high': q['high'][i] or c,
                     'low': q['low'][i] or c, 'close': c})
    return rows if len(rows) >= 6 else None


def _kraken():
    """Kraken 公共 OHLC（PAXG/USD，美国机房友好）。"""
    r = requests.get('https://api.kraken.com/0/public/OHLC?pair=PAXGUSD&interval=1440', timeout=30,
                     headers={'User-Agent': 'Mozilla/5.0'})
    result = r.json().get('result') or {}
    if not result:
        return None
    data = next(iter(result.values()))
    if isinstance(data, dict):  # result key 可能是 {'last':..}+对表
        data = next(v for k, v in data.items() if isinstance(v, list))
    rows = [{'date': datetime.utcfromtimestamp(int(k[0])).strftime('%Y-%m-%d'),
             'open': float(k[1]), 'high': float(k[2]), 'low': float(k[3]), 'close': float(k[4])}
            for k in data]
    return rows if len(rows) >= 6 else None


def _coingecko():
    """Coingecko PAX-Gold OHLC（美国机房友好）。"""
    r = requests.get('https://api.coingecko.com/api/v3/coins/pax-gold/ohlc?vs_currency=usd&days=45',
                     timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
    d = r.json()
    if not isinstance(d, list) or len(d) < 6:
        return None
    return [{'date': datetime.utcfromtimestamp(k[0] // 1000).strftime('%Y-%m-%d'),
             'open': k[1], 'high': k[2], 'low': k[3], 'close': k[4]} for k in d]


def _binance():
    r = requests.get('https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval=1d&limit=45', timeout=30)
    rows = [{'date': datetime.utcfromtimestamp(int(k[0]) / 1000).strftime('%Y-%m-%d'),
             'open': float(k[1]), 'high': float(k[2]), 'low': float(k[3]), 'close': float(k[4])}
            for k in r.json()]
    return rows if len(rows) >= 6 else None


def _stooq():
    r = requests.get('https://stooq.com/q/d/l/?s=xauusd&i=d', timeout=30,
                     headers={'User-Agent': 'Mozilla/5.0'})
    rows = []
    for line in r.text.strip().splitlines()[1:]:
        parts = line.split(',')
        if len(parts) >= 5:
            try:
                rows.append({'date': parts[0], 'open': float(parts[1]), 'high': float(parts[2]),
                             'low': float(parts[3]), 'close': float(parts[4])})
            except ValueError:
                pass  # challenge 页面为 HTML，静默跳过
    return rows if len(rows) >= 6 else None


def fetch_xauusd():
    """XAU/USD 日线（从旧到新），多源回退，云端与本地各有可用通道。"""
    attempts = [
        ('Yahoo XAUUSD=X', lambda: _yahoo('XAUUSD=X'), 'XAU/USD'),
        ('Yahoo GC=F(期货)', lambda: _yahoo('GC=F'), 'COMEX 黄金期货 GC（美元/盎司）'),
        ('Kraken PAXG', _kraken, 'PAXG/USD（1 token = 1 金衡盎司黄金，价格与现货 XAU 基本一致）'),
        ('Coingecko PAXG', _coingecko, 'PAXG（1 token = 1 金衡盎司黄金，价格与现货 XAU 基本一致）'),
        ('Binance PAXG', _binance, 'PAXG/USDT（1 token = 1 金衡盎司黄金，价格与现货 XAU 基本一致）'),
        ('Stooq XAUUSD', _stooq, 'XAU/USD'),
    ]
    for name, fn, label in attempts:
        try:
            rows = fn()
            if rows:
                print(f'数据源: {name} ({len(rows)} 条)')
                return rows, label
        except Exception as e:
            print(f'{name} 失败: {str(e)[:80]}')
    # 最终退化：gold-api 实时现货（无历史）
    try:
        r = requests.get('https://api.gold-api.com/price/XAU', timeout=30)
        p = r.json()['price']
        today = datetime.now(BJT).strftime('%Y-%m-%d')
        print('数据源: gold-api 现货（退化模式，无历史）')
        return [{'date': today, 'open': p, 'high': p, 'low': p, 'close': p}], 'XAU/USD 现货（实时，无历史数据）'
    except Exception as e:
        print('gold-api 失败:', str(e)[:80])
    raise SystemExit('所有行情数据源均失败')


def llm_paragraph(context):
    api_key = os.environ['LLM_API_KEY']
    base_url = os.environ.get('LLM_BASE_URL', 'https://api.deepseek.com/v1').rstrip('/')
    model = os.environ.get('LLM_MODEL', 'deepseek-chat')
    r = requests.post(f'{base_url}/chat/completions',
                      headers={'Authorization': f'Bearer {api_key}'},
                      json={
                          'model': model,
                          'messages': [
                              {'role': 'system', 'content': (
                                  '你是外汇/贵金属市场分析师，为中文行业简报撰写《黄金周初行情前瞻》。'
                                  '要求：只输出一段话（不换行、不列表、不标题），150-260字，专业但易读。'
                                  '结构：①上周走势回顾（引用收盘价与周涨跌幅）②本周关键点位（基于所给数据估算支撑/阻力位）'
                                  '③核心驱动与看点（美联储路径、美债收益率与美元指数、地缘避险、重要数据/事件日历）。'
                                  '点位与事实必须基于所给行情数据，不得编造具体事件日期；不确定的事件用泛称（如"本周美国通胀与就业数据"）。')},
                              {'role': 'user', 'content': context},
                          ],
                          'temperature': 0.7,
                          'max_tokens': 1200,
                      }, timeout=120)
    r.raise_for_status()
    return r.json()['choices'][0]['message']['content'].strip()


def main():
    rows, source = fetch_xauusd()
    last = rows[-1]
    if len(rows) >= 6:
        prev_week = rows[-6]
        chg = (last['close'] / prev_week['close'] - 1) * 100
        chg_txt = f"本周（近5个交易日）涨跌 {chg:+.2f}%（上期收盘 {prev_week['close']:.2f}）。"
    else:
        chg = None
        chg_txt = '（本周历史行情数据暂缺，请基于当前价位与一般市场逻辑谨慎表述，不要虚构具体涨跌幅与点位历史。）'
    window = rows[-10:]
    hi = max(r['high'] for r in window)
    lo = min(r['low'] for r in window)
    # 近 10 日每日收盘（供模型判断趋势形态）
    trend = '；'.join(f"{r['date'][5:]} 收{r['close']:.2f}" for r in window)

    context = (
        f"行情数据源：{source}。最近收盘：{last['date']} 收 {last['close']:.2f}，"
        f"{chg_txt}"
        f"近10日区间：最高 {hi:.2f} / 最低 {lo:.2f}。"
        f"近10日收盘序列：{trend}。"
        f"今天是周{'一二三四五六日'[datetime.now(BJT).weekday()]}，请写下周初行情前瞻。"
    )
    print('行情上下文:', context)

    para = llm_paragraph(context)
    out = {
        'updated': datetime.now(BJT).strftime('%Y-%m-%d %H:%M'),
        'price': round(last['close'], 2),
        'week_change_pct': round(chg, 2) if chg is not None else None,
        'last_date': last['date'],
        'paragraph': para,
    }
    (BASE / 'gold_analysis.json').write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print('gold_analysis.json 已写入')
    print('前瞻正文:', para)


if __name__ == '__main__':
    main()
