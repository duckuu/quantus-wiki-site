#!/usr/bin/env python3
"""每天运行一次：取币价和网络数据，写入 data/data.json，并往 data/history.json 追加当天一条记录。

币价：BigONE QTC/USDT。
网络数据（难度、出块时间、区块高度）：WhatToMine 的公开数据。
任何一项失败时保留上一次的数值，把 stale 标为 true，不会让构建失败。
只有币价和网络数据当天都取到，才写入历史记录，日报只为有完整数据的日期生成。
之前推定的 Kryptex 矿池接口取不到数据，已去掉。"""
import json, os, datetime, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'data', 'data.json')
HIST = os.path.join(ROOT, 'data', 'history.json')
WTM = 'https://whattomine.com/coins.json'
BIGONE = 'https://big.one/api/v3/asset_pairs/QTC-USDT/ticker'

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'quantuswiki-data/1.0', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))

def check(diff, br, bt):
    assert 1e13 < diff < 1e17 and 0.05 < br < 0.32 and 8 < bt < 40, 'network values out of range: %r %r %r' % (diff, br, bt)

d = json.load(open(PATH, encoding='utf-8'))
net = None            # 网络数据来源
try:
    coins = get(WTM)['coins']
    c = next(v for n, v in coins.items() if v.get('tag') == 'QUANTUS' or n.lower() == 'quantus')
    diff = float(c['difficulty']); bt = float(c['block_time'])
    br = float(c['block_reward'])
    # WhatToMine 的区块奖励只有两位小数。和上一次的数值相差不到 2% 时沿用上一次的精确值，
    # 并按链上规则衰减：每出一个块，奖励乘以 (1 - 1/5000 万)，每天约降 0.01%
    if abs(br / d['block_reward'] - 1) < 0.02:
        br = d['block_reward']
        h1 = int(c.get('last_block') or 0)
        if h1 and not d.get('height_estimated') and 0 < h1 - d['height'] < 500000:
            br = round(br * (1 - 1 / 5e7) ** (h1 - d['height']), 6)
    check(diff, br, bt)
    d.update(net_hashrate=diff / 12, difficulty=diff, block_reward=br, block_time=bt)
    if c.get('last_block'): d.update(height=int(c['last_block']), height_estimated=False)
    net = 'WhatToMine'
except Exception as e:
    print('WhatToMine failed:', e)
price_ok = False
try:
    t = get(BIGONE)['data']
    p = float(t.get('close') or 0) or (float(t['bid']['price']) + float(t['ask']['price'])) / 2
    assert 1 < p < 5000, 'price out of range'
    d.update(price_usd=round(p, 2), price_source='BigONE QTC/USDT')
    price_ok = True
except Exception as e:
    print('BigONE failed:', e)
ok = bool(net) and price_ok
d['stale'] = not ok
today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
if ok:
    d['date'] = today
    hist = json.load(open(HIST, encoding='utf-8')) if os.path.exists(HIST) else []
    hist = [h for h in hist if h['d'] != today]
    hist.append({'d': today, 'p': d['price_usd'], 'diff': d['difficulty'], 'bt': round(d['block_time'], 2), 'r': d['block_reward'], 'psrc': 'BigONE QTC/USDT', 'nsrc': net})
    hist.sort(key=lambda h: h['d'])
    open(HIST, 'w', encoding='utf-8').write('[\n' + ',\n'.join(' ' + json.dumps(h) for h in hist) + '\n]\n')
    print('history.json: %d days, added %s' % (len(hist), today))
else:
    print('history.json not changed: data incomplete, no report for', today)
json.dump(d, open(PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('data.json', 'updated' if ok else 'partly stale', d['date'], d['price_usd'], '%.2f T' % (d['difficulty'] / 1e12), 'network:', net)
