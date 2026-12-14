#!/usr/bin/env python3
"""Quantus 矿工百科静态站生成器。只用 Python 标准库。

用法:  python3 build.py            生成到 dist/
内容:  content/<lang>.html         每种语言一个文件，里面是若干 <article class="pg" id=...>
       content/<lang>.ui.json      该语言的界面文字
数据:  data/data.json              每天由 scripts/update_data.py 更新
       data/gpus.json              显卡算力表
配置:  config.json                 域名、站名、赞助方、验证码、统计代码
"""
import re, json, html, os, shutil, posixpath, datetime, glob

ROOT = os.path.dirname(os.path.abspath(__file__))
J = lambda *p: os.path.join(ROOT, *p)
rd = lambda p: open(p, encoding='utf-8').read()
def wr(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write(s)

cfg = json.loads(rd(J('config.json')))
data = json.loads(rd(J('data', 'data.json')))
gpus = json.loads(rd(J('data', 'gpus.json')))
SITE = cfg['site_url'].rstrip('/')
TODAY = datetime.date.today().isoformat()
esc = lambda s: html.escape(str(s), quote=True)

# ---------- 由数据推导的数字 ----------
MINE, K = 15.33e6, 5e7                              # 可挖总量；每块奖励 = 剩余可挖量 / K
diff = data['difficulty']
block_time = data['block_time']
blocks_day = 86400 / block_time
reward = data['block_reward']
price = data['price_usd']
yield_gh = 1e9 * 86400 / diff * reward              # 每 GH/s 每天挖到的 QTC
height = int(data['height'])
REF_GH = 1.28                                       # Solo 表用的 RTX 4090 单卡算力
def gpu_row(g, elec=0.10):
    q = g['gh'] * yield_gh; rev = q * price; pw = g['w'] * 24 / 1000 * elec
    return dict(g, qtc=q, rev=rev, pw=pw, profit=rev - pw, eff=(g['gh'] * 1000 / g['w']) if g['w'] else None)
rows = [gpu_row(g) for g in gpus]
byname = {r['name']: r for r in rows}
rw = lambda t: MINE / K * (1 - 1 / K) ** t
mined = lambda t: MINE * (1 - (1 - 1 / K) ** t)
TOK = {
    'date': data['date'], 'price': '%.2f' % price, 'yield': '%.4f' % yield_gh,
    'usd_per_gh': '%.2f' % (yield_gh * price), 'diff_t': '%.2f' % (diff / 1e12), 'reward': '%.3f' % reward,
    'block_time': '%.1f' % block_time, 'nethash': '%.1f' % (diff / 12 / 1e12),
    'nethash_real': '%.1f' % (diff / block_time / 1e12), 'emission': '{:,}'.format(round(reward * blocks_day)),
    'd5090': '%.3f' % byname['RTX 5090']['qtc'], 'd4090': '%.3f' % byname['RTX 4090']['qtc'],
    'd3080': '%.3f' % byname['RTX 3080']['qtc'], 'rev4090': '%.2f' % byname['RTX 4090']['rev'],
    'm4090': '%.1f' % (byname['RTX 4090']['qtc'] * 30),
}
import hashlib
VER = hashlib.md5((rd(J('static', 'site.js')) + rd(J('static', 'site.css'))).encode('utf-8')).hexdigest()[:8]
def lp(k, text, d=2, o=0, r=0):
    # 随 BigONE 实时价格变动的数字：显示值 = k * 价格 - o。页面加载后由 site.js 刷新
    return '<span class="lp" data-k="%.8g" data-d="%d"%s%s>%s</span>' % (k, d, ' data-o="%.6g"' % o if o else '', ' data-r="%d"' % r if r else '', text)
PRICE_TXT = TOK['price']
TOK['price'] = lp(1, TOK['price'])
TOK['usd_per_gh'] = lp(yield_gh, TOK['usd_per_gh'])
TOK['rev4090'] = lp(byname['RTX 4090']['qtc'], TOK['rev4090'])
TOK['bigone_url'] = cfg['sponsor']['url']
TOK['bigone_qtc_url'] = cfg['sponsor'].get('qtc_url', cfg['sponsor']['url'])

def table(cols, body, num_from=1, text_cols=()):
    cl = lambda i: ' class="n"' if i >= num_from and i not in text_cols else ''
    th = ''.join('<th%s>%s</th>' % (cl(i), esc(c)) for i, c in enumerate(cols))
    trs = ''.join('<tr>' + ''.join('<td%s>%s</td>' % (cl(i), c) for i, c in enumerate(r)) + '</tr>\n' for r in body)
    return '<div class="tw wide"><table>\n<tr>%s</tr>\n%s</table></div>' % (th, trs)

def markers(ui):
    c = ui['gpu_cols']
    profit = table([c[0], c[1], c[2], c[4], c[5], c[6], c[7]],
                   [[esc(r['name']), '%.3f' % r['gh'], r['w'], '%.4f' % r['qtc'], lp(r['qtc'], '%.2f' % r['rev']), '%.2f' % r['pw'], lp(r['qtc'], '%.2f' % r['profit'], o=r['pw'])] for r in rows if r['w']])
    rank = table([c[0], c[1], c[2], c[3], c[4], c[5], c[8]],
                 [[esc(r['name']), '%.3f' % r['gh'], r['w'] or '', ('%.1f' % r['eff']) if r['eff'] else '', '%.4f' % r['qtc'], lp(r['qtc'], '%.2f' % r['rev']), esc(ui['src'].get(r.get('src'), ''))] for r in rows], text_cols=(6,))
    def interval(b):
        h = 24 / b
        return '%.1f %s' % (h / 24, ui['days']) if h >= 24 else ('%.1f %s' % (h, ui['hours']) if h >= 1 else '%d %s' % (round(h * 60), ui['minutes']))
    solo = []
    for i, n in enumerate([1, 10, 50]):
        bd = REF_GH * 1e9 * n * 86400 / diff
        solo.append([ui['solo_rows'][i], '%.2f GH/s' % (REF_GH * n), '%.2f' % bd, interval(bd)])
    solo = table(ui['solo_cols'], solo)
    emi = []
    hs = [height, 1000000, 2628000, 10000000, 34657359]
    for t in hs:
        d = datetime.date(2026, 9, 9) + datetime.timedelta(seconds=t * 12)
        when = ui['month_fmt'].format(y=d.year, m=ui['months'][d.month - 1]) + (ui['emi_now'] if t == hs[0] else ui['emi_half'] if t == hs[-1] else '')
        emi.append(['{:,}'.format(t), esc(when), '%.4f' % rw(t), '{:,}'.format(round(mined(t))), '%.1f%%' % (mined(t) / MINE * 100)])
    emi = '<div class="tw wide" style="margin-top:14px"><table>\n<tr>%s</tr>\n%s</table></div>' % (
        ''.join('<th%s>%s</th>' % ('' if i < 2 else ' class="n"', esc(c)) for i, c in enumerate(ui['emi_cols'])),
        ''.join('<tr>' + ''.join('<td%s>%s</td>' % ('' if i < 2 else ' class="n"', c) for i, c in enumerate(r)) + '</tr>\n' for r in emi))
    return {'<!--GPU_PROFIT-->': profit, '<!--GPU_RANK-->': rank, '<!--SOLO-->': solo, '<!--EMI-->': emi}

# ---------- 读入各语言内容 ----------
strip_tags = lambda h: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'</?span[^>]*>', '', h)))).strip()

def load_lang(lang):
    ui = json.loads(rd(J('content', lang + '.ui.json')))
    src = rd(J('content', lang + '.html'))
    for k, v in TOK.items(): src = src.replace('{{%s}}' % k, v)
    for k, v in markers(ui).items(): src = src.replace(k, v)
    left = set(re.findall(r'\{\{(\w+)\}\}', src)) - {'root'}
    assert not left, 'unknown tokens: %s' % left
    pages, qn = [], 0
    for m in re.finditer(r'<article class="pg" id="([^"]+)"([^>]*)>(.*?)</article>', src, re.S):
        pid, attrs, body = m.group(1), dict(re.findall(r'data-(\w+)="([^"]*)"', m.group(2))), m.group(3).strip()
        h1 = re.search(r'<h1>(.*?)</h1>', body, re.S).group(1)
        title = strip_tags(h1)
        p = {'id': pid, 'sec': attrs.get('s'), 'cat': attrs.get('c'), 'hot': 'hot' in attrs, 'h1': title, 'body': body}
        if pid.startswith('faq-'):
            qn += 1
            p.update(path='/faq/' + pid[4:], nav=title, title='%s | %s' % (title, cfg['site_name'][lang]), qn=qn)
        else:
            p.update(path=attrs['u'], nav=attrs.get('n', title), title=html.unescape(attrs.get('t', title)))
        lead = re.search(r'<p class="lead">(.*?)</p>', body, re.S)
        p['desc'] = strip_tags(lead.group(1)) if lead else title
        p['dir'] = (lang + p['path']).strip('/') + '/'          # 相对站点根的目录，如 zh/mining/start/
        pages.append(p)
    return {'lang': lang, 'ui': ui, 'pages': pages, 'by': {p['id']: p for p in pages}}

LANGS = {}
for f in sorted(glob.glob(J('content', '*.ui.json'))):
    lg = os.path.basename(f)[:-8]
    LANGS[lg] = load_lang(lg)
DEF = cfg['default_lang']

# ---------- 日报、周报、月报（由 data/history.json 生成，见 reports.py）----------
import reports
HIST = json.loads(rd(J('data', 'history.json'))) if os.path.exists(J('data', 'history.json')) else []
for lg, L in LANGS.items():
    if 'rep' not in L['ui']: continue
    rp = reports.make(lg, L['ui'], HIST, gpus, cfg['site_name'][lg])
    at = next((k for k, x in enumerate(L['pages']) if x['id'] == 'faq'), len(L['pages']))
    L['pages'][at:at] = rp
    L['by'].update({x['id']: x for x in rp})

def rel(from_dir, to_dir):
    r = posixpath.relpath('/' + to_dir, '/' + from_dir)
    return ('' if r == '.' else r + '/')

def cut(s, n):
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'

# ---------- 结构化数据 ----------
def jsonld(L, p):
    lang, ui = L['lang'], L['ui']
    url = '%s/%s' % (SITE, p['dir'])
    name = cfg['site_name'][lang]
    out = []
    secname = dict(map(tuple, ui['sections'])).get(p['sec'], '')
    crumbs = [(ui['breadcrumb_home'], '%s/%s/' % (SITE, lang))]
    if p['id'] != 'home':
        first = next((x for x in L['pages'] if x['sec'] == p['sec'] and not x['id'].startswith('faq-')), None)
        if first and first['id'] != p['id'] and secname: crumbs.append((secname, '%s/%s' % (SITE, first['dir'])))
        crumbs.append((p['h1'], url))
    out.append({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': u} for i, (n, u) in enumerate(crumbs)]})
    text = strip_tags(re.sub(r'<h1>.*?</h1>', '', p['body'], flags=re.S))
    if p['id'] == 'home':
        out.append({'@context': 'https://schema.org', '@type': 'WebSite', 'name': name, 'url': '%s/%s/' % (SITE, lang), 'inLanguage': ui['hreflang'], 'description': p['desc']})
    elif p['id'].startswith('faq-'):
        out.append({'@context': 'https://schema.org', '@type': 'FAQPage', 'inLanguage': ui['hreflang'], 'mainEntity': [
            {'@type': 'Question', 'name': p['h1'], 'acceptedAnswer': {'@type': 'Answer', 'text': cut(text, 1800)}}]})
    else:
        steps = re.findall(r'<h3>([^<]*?)</h3>(.*?)(?=<h3>|<h2>|$)', p['body'], re.S)
        steps = [(strip_tags(a), strip_tags(b)) for a, b in steps if re.match(r'\s*(第\s*\d+\s*步|Step\s*\d+|Шаг\s*\d+|Paso\s*\d+|Passo\s*\d+|Bước\s*\d+|Adım\s*\d+|\d+\.)', a)]
        if len(steps) >= 3:
            out.append({'@context': 'https://schema.org', '@type': 'HowTo', 'name': p['h1'], 'description': p['desc'], 'inLanguage': ui['hreflang'],
                        'step': [{'@type': 'HowToStep', 'position': i + 1, 'name': a, 'text': cut(b, 900) or a} for i, (a, b) in enumerate(steps)]})
        out.append({'@context': 'https://schema.org', '@type': 'TechArticle', 'headline': cut(p['h1'], 110), 'description': p['desc'],
                    'inLanguage': ui['hreflang'], 'datePublished': p.get('date', TODAY), 'dateModified': p.get('date', TODAY), 'mainEntityOfPage': url,
                    'author': {'@type': 'Organization', 'name': name}, 'publisher': {'@type': 'Organization', 'name': name}})
    return '\n'.join('<script type="application/ld+json">%s</script>' % json.dumps(o, ensure_ascii=False) for o in out)

# ---------- 页面 ----------
def render(L, p):
    lang, ui, pages, by = L['lang'], L['ui'], L['pages'], L['by']
    here = p['dir']; root = rel(here, '')
    link = lambda q: rel(here, q['dir']) or './'
    sec_pages = lambda k: [x for x in pages if x['sec'] == k and not x['id'].startswith('faq-')]
    side_pages = lambda k: [x for x in sec_pages(k) if x.get('side', True)]
    faqs = [x for x in pages if x['id'].startswith('faq-')]
    cats = []
    for x in faqs:
        if x['cat'] not in cats: cats.append(x['cat'])
    a = lambda q, cls='': '<a%s href="%s">%s</a>' % (cls, link(q), esc(q['nav']))
    body = p['body']
    # 站内链接 #id -> 真实路径
    def fix(m):
        t = by.get(m.group(1))
        assert t, 'broken link #%s on %s' % (m.group(1), p['id'])
        return 'href="%s"' % link(t)
    body = re.sub(r'href="#([a-z0-9-]+)"', fix, body)
    body = body.replace('{{root}}', root)
    # 首页和问答索引的动态区块
    if p['id'] == 'home':
        body = body.replace('<ul class="ql" id="hot"></ul>', '<ul class="ql">%s</ul>' % ''.join('<li>%s</li>' % a(x) for x in faqs if x['hot']))
        d = ''
        for k, nm in ui['sections']:
            if k == 'home': continue
            items = ''.join(a(x) for x in side_pages(k)[:8])
            if k == 'faq': items += ''.join('<a href="%s">%s%s</a>' % (link(by['faq']), esc(c), esc(ui['faq_cat_suffix'])) for c in cats)
            if items: d += '<div><h3>%s</h3>%s</div>' % (esc(nm), items)
        lr = next((x for x in pages if x['id'].startswith('report-2')), None)
        if lr: body = body.replace('<h2>', ('<p><b>%s</b>：<a href="%s">%s</a>。%s</p>\n<h2>' if ui['hreflang'].startswith('zh') else '<p><b>%s</b>: <a href="%s">%s</a>. %s</p>\n<h2>') % (esc(ui['rep']['idx_latest_h2']), link(lr), esc(lr['h1']), esc(lr['desc'])), 1)
        body = body.replace('<div id="dir" class="dir wide"></div>', '<div class="dir wide">%s</div>' % d)
    if p['id'] == 'faq':
        idx = ''.join('<h2>%s</h2><ul class="ql">%s</ul>' % (esc(c), ''.join('<li>%s</li>' % a(x) for x in faqs if x['cat'] == c)) for c in cats)
        body = body.replace('<div id="faqidx" class="wide"></div>', '<div class="wide">%s</div>' % idx)
    # 计算器默认值来自每日数据
    extra_js = ''
    if 'id="c-gpu"' in body:
        body = re.sub(r'(id="c-p" type="number" value=")[^"]*', r'\g<1>%.2f' % price, body)
        body = re.sub(r'(id="c-y" type="number" value=")[^"]*', r'\g<1>%.4f' % yield_gh, body)
        body = re.sub(r'(id="c-f" type="number" value=")[^"]*', r'\g<1>%g' % (data.get('kryptex_fee', 0.01) * 100), body)
        body = body.replace('<select id="c-gpu">', '<select id="c-gpu" data-custom="%s">' % esc(ui['custom']))
        ct = dict(ui['calc'], days=ui['days'])
        extra_js = '<script>window.GPUS=%s;window.CALC_T=%s;</script>' % (json.dumps(gpus, ensure_ascii=False), json.dumps(ct, ensure_ascii=False))
    if 'id="e-t"' in body:
        body = re.sub(r'(id="e-t" type="number" value=")[^"]*"', r'\g<1>%d"' % height, body)
    # 问答编号
    if p.get('qn'): body = body.replace('<h1>', '<h1><span class="qn">Q%02d</span>' % p['qn'], 1)
    # 页内目录
    h2s = re.findall(r'<h2>(.*?)</h2>', body, re.S)
    if len(h2s) >= 4:
        n = [0]
        def addid(m):
            n[0] += 1; return '<h2 id="s%d">%s</h2>' % (n[0], m.group(1))
        body = re.sub(r'<h2>(.*?)</h2>', addid, body, flags=re.S)
        toc = '<nav class="toc"><b>%s</b><ol>%s</ol></nav>' % (esc(ui['toc']), ''.join('<li><a href="#s%d">%s</a></li>' % (i + 1, esc(strip_tags(h))) for i, h in enumerate(h2s)))
        body = re.sub(r'(<p class="lead">.*?</p>)', lambda m: m.group(1) + '\n' + toc, body, count=1, flags=re.S)
    # 面包屑、更新日期、上一篇下一篇
    secname = dict(map(tuple, ui['sections'])).get(p['sec'], '')
    crumb = ''
    if p['id'] != 'home':
        first = (sec_pages(p['sec']) or [p])[0]
        crumb = '<p class="crumb"><a href="%s">%s</a> › %s%s</p>' % (link(by['home']), esc(ui['breadcrumb_home']),
                 ('<a href="%s">%s</a> › ' % (link(first), esc(secname))) if first['id'] != p['id'] and secname else '', esc(p['h1']))
    seq = faqs if p['id'].startswith('faq-') else sec_pages(p['sec'])
    pn = ''
    if p in seq and len(seq) > 1 and not p.get('nopn'):
        i = seq.index(p)
        pv = '<a href="%s"><span>%s</span>%s</a>' % (link(seq[i - 1]), esc(ui['prev']), esc(seq[i - 1]['nav'])) if i > 0 else ''
        nx = '<a class="nx" href="%s"><span>%s</span>%s</a>' % (link(seq[i + 1]), esc(ui['next']), esc(seq[i + 1]['nav'])) if i < len(seq) - 1 else ''
        pn = '<nav class="pn">%s%s</nav>' % (pv, nx)
    if not p.get('date'): body = re.sub(r'(</h1>)', r'\1\n<p class="upd">%s %s</p>' % (esc(ui['updated']), TODAY), body, count=1)
    # 导航
    tabs = ''
    for k, nm in ui['sections']:
        sp = sec_pages(k)
        if sp: tabs += '<a%s href="%s">%s</a>' % (' class="on"' if k == p['sec'] else '', link(sp[0]), esc(nm))
    side = ''
    if p['sec'] not in ('home',):
        side = '<h4>%s</h4>' % esc(secname) + ''.join(a(x, ' class="on"' if x is p else '') for x in sec_pages(p['sec']) if x.get('side', True) or x is p)
        if p['sec'] == 'faq':
            for c in cats:
                side += '<h5>%s</h5>' % esc(c) + ''.join(a(x, ' class="on"' if x is p else '') for x in faqs if x['cat'] == c)
    t = ui['tape']
    tape = ''.join('<span><i>%s</i><b>%s</b></span>' % (esc(k), v) for k, v in [
        (t['nethash'], TOK['nethash'] + ' TH/s'), (t['diff'], TOK['diff_t'] + ' T'), (t['reward'], TOK['reward'] + ' QTC'),
        (t['blocktime'], TOK['block_time'] + ' s'), (t['yield'], TOK['yield'] + ' QTC'), (t['price'], '$' + TOK['price'])]) + '<span><i>%s</i>%s</span>' % (esc(t['date']), TOK['date'])
    sp = cfg['sponsor']
    if sp.get('logo'):
        dark = '<source srcset="%s%s" media="(prefers-color-scheme: dark)">' % (root, esc(sp['logo_dark'])) if sp.get('logo_dark') else ''
        logo = '<picture>%s<img src="%s%s" alt="%s" width="%d" height="%d"></picture>' % (dark, root, esc(sp['logo']), esc(sp.get('logo_alt', sp['name'])), sp.get('logo_w', 75), sp.get('logo_h', 29))
        if sp.get('logo_suffix'): logo += '<span class="sfx">%s</span>' % esc(sp['logo_suffix'])
    else:
        logo = '<span class="logo">%s</span>' % esc(sp['name'])
    spo = lambda label: '<a class="spo" href="%s" rel="sponsored noopener">%s %s</a>' % (esc(sp['url']), esc(label), logo)
    # 多语言
    alts = [(lg, LL['ui'], LL['by'][p['id']]) for lg, LL in LANGS.items() if p['id'] in LL['by']]
    hreflang = ''.join('<link rel="alternate" hreflang="%s" href="%s/%s">\n' % (u['hreflang'], SITE, q['dir']) for lg, u, q in alts)
    xd = next((q for lg, u, q in alts if lg == 'en'), None) or next((q for lg, u, q in alts if lg == DEF), None)
    if xd: hreflang += '<link rel="alternate" hreflang="x-default" href="%s/%s">\n' % (SITE, xd['dir'])
    langsw = ''
    if len(alts) > 1:
        langsw = '<span class="lang">' + ''.join('<a href="%s" hreflang="%s"%s>%s</a>' % (rel(here, q['dir']) or './', u['hreflang'], ' aria-current="true"' if lg == lang else '', esc(u['name'])) for lg, u, q in alts) + '</span>'
    v = cfg.get('verification', {}); an = cfg.get('analytics', {})
    ver = ''.join('<meta name="%s" content="%s">\n' % (n, esc(v[k])) for k, n in [('google', 'google-site-verification'), ('bing', 'msvalidate.01'), ('yandex', 'yandex-verification')] if v.get(k))
    track = ''
    if an.get('cloudflare_token'):
        track += '<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token": "%s"}\'></script>\n' % esc(an['cloudflare_token'])
    if an.get('ga4_id'):
        g = esc(an['ga4_id'])
        track += '<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>\n<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}gtag("js",new Date());gtag("config","%s");</script>\n' % (g, g)
    url = '%s/%s' % (SITE, here)
    desc = cut(p['desc'], 155)
    name = cfg['site_name'][lang]
    return '''<!DOCTYPE html>
<html lang="{hl}" data-root="{root}" data-lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
{hreflang}<meta property="og:type" content="{ogtype}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="{name}">
<meta property="og:locale" content="{ogl}">
<meta name="twitter:card" content="summary">
<meta name="robots" content="index,follow,max-snippet:-1">
{ver}<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/site.css?v={av}">
<style>.lead::before{{content:"{leadl}"}}</style>
{ld}
</head>
<body>
<div class="tape">{tape}</div>
<header class="mast">
<a class="brand" href="{home}">{name}</a>
<span class="sub">{tagline}</span>
{spo_top}
{langsw}
<input id="q" type="search" placeholder="{ph}" aria-label="{ph}" data-none="{none}" autocomplete="off">
</header>
<nav id="tabs">{tabs}</nav>
<div id="sr" hidden></div>
<div class="wrap{solo}">
<aside><button id="tog" type="button">{thissec}</button><nav id="nav">{side}</nav></aside>
<main>
{crumb}
<article class="pg" id="{pid}">
{body}
</article>
{pn}
</main>
</div>
<p class="foot">{spo_foot}<br>{name} · {foot} · {upd} {today}{contact}</p>
{extra_js}<script src="{root}assets/site.js?v={av}" defer></script>
{track}</body>
</html>
'''.format(av=VER, hl=ui['htmllang'], root=root, lang=lang, title=esc(p['title']), desc=esc(desc), url=url, hreflang=hreflang,
           ogtype='website' if p['id'] == 'home' else 'article', name=esc(name), ogl=ui['oglocale'], ver=ver, ld=jsonld(L, p), tape=tape, leadl=esc(ui['lead_label']),
           home=link(by['home']), tagline=esc(cfg['tagline'].get(lang, '')), spo_top=spo(ui['sponsor']), langsw=langsw,
           ph=esc(ui['search_ph']), none=esc(ui['search_none']), tabs=tabs, solo=' solo' if not side else '', thissec=esc(ui['this_section']),
           side=side, crumb=crumb, pid=p['id'], body=body, pn=pn, spo_foot=spo(ui['sponsor_foot']), foot=esc(ui['foot']),
           upd=esc(ui['updated']), today=TODAY, contact=(' · <a href="mailto:%s">%s</a>' % (esc(cfg['contact_email']), esc(cfg['contact_email']))) if cfg.get('contact_email') else '',
           extra_js=extra_js, track=track)

def to_text(body):
    """把页面正文转成给 AI 读的纯文本 Markdown。"""
    b = body
    b = re.sub(r'<pre>(.*?)</pre>', lambda m: '\n```\n' + html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip('\n') + '\n```\n', b, flags=re.S)
    b = re.sub(r'<h1>(.*?)</h1>', lambda m: '\n# ' + strip_tags(m.group(1)) + '\n', b, flags=re.S)
    b = re.sub(r'<h2[^>]*>(.*?)</h2>', lambda m: '\n## ' + strip_tags(m.group(1)) + '\n', b, flags=re.S)
    b = re.sub(r'<h3[^>]*>(.*?)</h3>', lambda m: '\n### ' + strip_tags(m.group(1)) + '\n', b, flags=re.S)
    b = re.sub(r'<tr>(.*?)</tr>', lambda m: '| ' + ' | '.join(strip_tags(c) for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', m.group(1), re.S)) + ' |\n', b, flags=re.S)
    b = re.sub(r'<li[^>]*>', '\n- ', b)
    b = re.sub(r'</(p|div|ul|ol|table|nav)>', '\n', b)
    b = re.sub(r'<(script|select|label|input)[^>]*>.*?</\1>|<input[^>]*>', '', b, flags=re.S)
    parts = re.split(r'(```.*?```)', b, flags=re.S)
    parts = [x if x.startswith('```') else html.unescape(re.sub(r'<[^>]+>', '', x)) for x in parts]
    t = ''.join(parts)
    t = '\n'.join(l.rstrip() for l in t.split('\n'))
    return re.sub(r'\n{3,}', '\n\n', t).strip()

# ---------- 生成 ----------
DIST = J('dist')
shutil.rmtree(DIST, ignore_errors=True)
os.makedirs(J('dist', 'assets'))
for f in os.listdir(J('static')):
    src = J('static', f)
    (shutil.copytree if os.path.isdir(src) else shutil.copy)(src, J('dist', 'assets', f))
wr(J('dist', 'assets', 'favicon.svg'), '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#0c0c0c"/><text x="16" y="23" text-anchor="middle" font-family="Georgia,serif" font-weight="700" font-size="21" fill="#2fe0c0">Q</text></svg>')
wr(J('dist', 'assets', 'data.json'), json.dumps(dict(data, yield_per_gh=yield_gh), ensure_ascii=False, indent=1))

sm, count = [], 0
for lang, L in LANGS.items():
    ui = L['ui']
    for p in L['pages']:
        wr(J('dist', p['dir'], 'index.html'), render(L, p)); count += 1
        alts = ''.join('<xhtml:link rel="alternate" hreflang="%s" href="%s/%s"/>' % (LL['ui']['hreflang'], SITE, LL['by'][p['id']]['dir']) for LL in LANGS.values() if p['id'] in LL['by'])
        pr = '1.0' if p['id'] == 'home' else ('0.9' if p['sec'] in ('mining', 'trade') else '0.7')
        sm.append('<url><loc>%s/%s</loc><lastmod>%s</lastmod><changefreq>%s</changefreq><priority>%s</priority>%s</url>' % (SITE, p['dir'], p.get('date', TODAY), 'daily' if p['sec'] in ('home', 'mining', 'hardware', 'network') or p['id'] == 'reports' else 'weekly', pr, alts))
    # 搜索索引
    wr(J('dist', 'assets', 'search-%s.json' % lang), json.dumps([{'u': p['dir'], 't': p['h1'], 'x': cut(strip_tags(p['body']), 1200)} for p in L['pages']], ensure_ascii=False))
    # 给 AI 搜索的文本
    name = cfg['site_name'][lang]; home = L['by']['home']
    idx = ['# %s' % name, '', '> %s' % home['desc'], '', ui['llms_idx'].format(date=data['date'], url='%s/%s/llms-full.txt' % (SITE, lang)), '']
    for k, nm in ui['sections']:
        sp = [x for x in L['pages'] if x['sec'] == k]
        if not sp: continue
        idx += ['## %s' % nm, ''] + ['- [%s](%s/%s): %s' % (x['h1'], SITE, x['dir'], cut(x['desc'], 110)) for x in sp] + ['']
    wr(J('dist', lang, 'llms.txt'), '\n'.join(idx))
    full = ['# %s' % name, '', ui['llms_full'].format(url='%s/%s/' % (SITE, lang), date=data['date'], today=TODAY), '']
    for p in L['pages']:
        full += ['---', 'URL: %s/%s' % (SITE, p['dir']), '', to_text(L['by'][p['id']]['body'].replace('{{root}}', '')), '']
    wr(J('dist', lang, 'llms-full.txt'), '\n'.join(full))

D = LANGS[DEF]
shutil.copy(J('dist', DEF, 'llms.txt'), J('dist', 'llms.txt'))
shutil.copy(J('dist', DEF, 'llms-full.txt'), J('dist', 'llms-full.txt'))
wr(J('dist', 'sitemap.xml'), '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n%s\n</urlset>\n' % '\n'.join(sm))
bots = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-SearchBot', 'PerplexityBot', 'Google-Extended', 'Applebot-Extended', 'Bingbot', 'YandexBot', 'Baiduspider']
wr(J('dist', 'robots.txt'), 'User-agent: *\nAllow: /\n\n' + ''.join('User-agent: %s\nAllow: /\n\n' % b for b in bots) + 'Sitemap: %s/sitemap.xml\n' % SITE)
langs_js = json.dumps({LL['ui']['hreflang'].lower().split('-')[0]: lg for lg, LL in LANGS.items()})
wr(J('dist', 'index.html'), '''<!DOCTYPE html>
<html lang="%s"><head><meta charset="utf-8"><title>%s</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="canonical" href="%s/%s/">
<meta http-equiv="refresh" content="0;url=%s/">
<script>var m=%s,l=(navigator.language||"").toLowerCase().split("-")[0];location.replace((m[l]||"%s")+"/");</script>
</head><body><p>%s</p></body></html>
''' % (D['ui']['htmllang'], esc(cfg['site_name'][DEF]), SITE, DEF, DEF, langs_js, DEF,
       ' · '.join('<a href="%s/">%s</a>' % (lg, esc(LL['ui']['name'])) for lg, LL in LANGS.items())))
home = D['by']['home']
nf = dict(home, id='notfound', sec='home', h1=D['ui']['notfound_h'], title=D['ui']['notfound_h'], desc=D['ui']['notfound_p'], dir=DEF + '/',
          body='<h1>%s</h1>\n<p class="lead">%s</p>\n<p><a href="./">%s</a></p>' % (esc(D['ui']['notfound_h']), esc(D['ui']['notfound_p']), esc(D['ui']['breadcrumb_home'])))
page404 = render(D, nf).replace('data-root="../"', 'data-root="/"').replace('="../assets/', '="/assets/').replace('href="./"', 'href="/%s/"' % DEF)
page404 = re.sub(r'href="(?!https?:|/|#|mailto:)([^"]*)"', lambda m: 'href="/%s/%s"' % (DEF, m.group(1)), page404).replace('<meta name="robots" content="index,follow,max-snippet:-1">', '<meta name="robots" content="noindex">')
wr(J('dist', '404.html'), page404)
wr(J('dist', '_headers'), '/assets/*\n  Cache-Control: public, max-age=86400\n/*.txt\n  Content-Type: text/plain; charset=utf-8\n')
print('built %d pages, %d languages, data %s -> %s' % (count, len(LANGS), data['date'], DIST))
