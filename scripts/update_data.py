#!/usr/bin/env python3
"""每天运行一次：取币价和网络数据，写入 data/data.json，并往 data/history.json 追加当天一条记录。

币价：BigONE QTC/USDT。
网络数据（难度、出块时间、区块奖励）：先试 Kryptex 矿池接口，失败再用 WhatToMine 的公开数据。
任何一项失败时保留上一次的数值，把 stale 标为 true，不会让构建失败。
只有币价和网络数据当天都取到，才写入历史记录，日报只为有完整数据的日期生成。
注意：Kryptex 接口的地址和字段是按 Pearl 站同类接口推定的，请看运行日志确认它是否可用。"""
import json, os, datetime, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'data', 'data.json')
HIST = os.path.join(ROOT, 'data', 'history.json')
KRYPTEX = 'https://pool.kryptex.com/qtc/api/v1/pool/info'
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
    k = get(KRYPTEX)
    print('kryptex keys:', sorted(k.keys()))
    nh = float(k['net_hashrate'])
    diff = float(k.get('difficulty') or k.get('net_difficulty') or nh * 12)   # Kryptex 的全网算力 = 难度 / 12 秒
    br = float(k['block_reward'])
    bt = float(k.get('block_time') or d['block_time'])
    check(diff, br, bt)
    d.update(net_hashrate=nh, difficulty=diff, block_reward=br, block_time=bt)
    if k.get('height'):
        d.update(height=int(k['height']), height_estimated=False)
    c = k.get('commission') or {}
    fee = c.get('PPS+', c.get('PROP', c.get('PPLNS')))
    if fee is not None: d['kryptex_fee'] = float(fee)
    if k.get('minpay'): d['kryptex_minpay'] = float(k['minpay'])
    net = 'Kryptex'
except Exception as e:
    print('Kryptex failed:', e)
if not net:
    try:
        coins = get(WTM)['coins']
        c = next(v for n, v in coins.items() if v.get('tag') == 'QUANTUS' or n.lower() == 'quantus')
        diff = float(c['difficulty']); bt = float(c['block_time'])
        br = float(c['block_reward'])
        # WhatToMine 的区块奖励只有两位小数。和上一次的数值相差不到 2% 时沿用上一次的精确值（每天的衰减约 0.01%）
        if abs(br / d['block_reward'] - 1) < 0.02: br = d['block_reward']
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
