#!/usr/bin/env python3
"""为所有简报页面注入固定的「返回主页」悬浮按钮（跳过 index.html 与已注入的页面）。"""
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOME = 'https://jaden319423.github.io/forex-crypto-brief/'

MARK = '返回主页'
SNIPPET = (
    '<a href="{home}" '
    'style="position:fixed;bottom:20px;right:20px;z-index:9999;'
    'background:#1d4ed8;color:#fff;padding:7px 16px;border-radius:22px;'
    'font-size:13px;font-weight:600;text-decoration:none;'
    'box-shadow:0 3px 10px rgba(0,0,0,.3);opacity:.92;'
    'transition:opacity .15s;" '
    'onmouseover="this.style.opacity=\'1\'" onmouseout="this.style.opacity=\'.92\'"'
    '>← 返回主页</a>'
).format(home=HOME)

changed, skipped = [], []
for p in sorted(BASE.glob('*.html')):
    if p.name == 'index.html':
        continue
    s = p.read_text(encoding='utf-8')
    if MARK in s:
        skipped.append(p.name)
        continue
    m = re.search(r'<body[^>]*>', s, re.I)
    if m:
        s = s[:m.end()] + '\n' + SNIPPET + s[m.end():]
    else:
        # 无 body 标签的异常文件：追加到末尾
        s += '\n' + SNIPPET
    p.write_text(s, encoding='utf-8')
    changed.append(p.name)

print(f'注入完成: 新增 {len(changed)} 页, 已有跳过 {len(skipped)} 页')
if changed:
    print('新增:', ', '.join(changed))
