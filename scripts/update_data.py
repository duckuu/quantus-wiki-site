#!/usr/bin/env python3
"""每天运行一次：从 Kryptex 矿池和 BigONE 取数据，写入 data/data.json。
任何一个接口失败或字段对不上时保留上一次的数值，并把 stale 标为 true，不会让构建失败。
注意：两个接口的字段是按 Pearl 站同类接口推定的，上线后请看第一次运行的日志确认。"""
import json, os, datetime, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'data', 'data.json')
KRYPTEX = 'https://pool.kryptex.com/qtc/api/v1/pool/info'
BIGONE = 'https://big.one/api/v3/asset_pairs/QTC-USDT/ticker'

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'quantuswiki-data/1.0', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode('utf-8'))

d = json.load(open(PATH, encoding='utf-8'))
ok = True
try:
    k = get(KRYPTEX)
    print('kryptex keys:', sorted(k.keys()))
    nh = float(k['net_hashrate'])
    diff = float(k.get('difficulty') or k.get('net_difficulty') or nh * 12)   # Kryptex 的全网算力 = 难度 / 12 秒
    br = float(k['block_reward'])
    bt = float(k.get('block_time') or d['block_time'])
    assert 1e12 < nh < 1e16 and 1e13 < diff < 1e17 and 0.05 < br < 0.32 and 8 < bt < 40, 'kryptex values out of range'
    d.update(net_hashrate=nh, difficulty=diff, block_reward=br, block_time=bt)
    if k.get('height'):
        d.update(height=int(k['height']), height_estimated=False)
    c = k.get('commission') or {}
    fee = c.get('PPS+', c.get('PROP', c.get('PPLNS')))
    if fee is not None: d['kryptex_fee'] = float(fee)
    if k.get('minpay'): d['kryptex_minpay'] = float(k['minpay'])
except Exception as e:
    ok = False; print('Kryptex failed:', e)
try:
    t = get(BIGONE)['data']
    p = float(t.get('close') or 0) or (float(t['bid']['price']) + float(t['ask']['price'])) / 2
    assert 1 < p < 5000, 'price out of range'
    d.update(price_usd=round(p, 2), price_source='BigONE QTC/USDT')
except Exception as e:
    ok = False; print('BigONE failed:', e)
d['stale'] = not ok
if ok: d['date'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
json.dump(d, open(PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('data.json', 'updated' if ok else 'partly stale', d['date'], d['price_usd'], '%.2f T' % (d['difficulty'] / 1e12))
