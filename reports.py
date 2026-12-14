"""挖矿日报、周报、月报：由 data/history.json 里每天一条的历史数据生成静态页面。

每天的数据任务成功后会往 history.json 追加当天一条记录，下一次构建时：
  - 每条记录生成一篇日报（/reports/YYYY-MM-DD/），写当天的币价、难度、各显卡收益，以及和前一日、7 日前的对比；
  - 一个自然周（周一到周日）结束且至少有 2 天数据时，生成这一周的周报；
  - 一个自然月结束且至少有 7 天数据时，生成这个月的月报；
  - "观察"一节的句子按条件触发（涨跌超过阈值、创记录以来新高新低、出现亏损的显卡等），没有触发就写"变化不大"。
页面里的数字都是历史快照，不随实时价格变动。文字模板在 content/<语言>.ui.json 的 rep 里。
"""
import datetime, html

esc = lambda s: html.escape(str(s), quote=True)
ELEC = 0.10          # 利润按 0.10 美元/度计算
REF = 'RTX 4090'     # 日报摘要里用作参照的显卡
THRESH = 5.0         # 涨跌超过这个百分比才写进"观察"


def metrics(h, gpus):
    y = 1e9 * 86400 / h['diff'] * h['r']            # 每 GH/s 每天的 QTC
    rows = []
    for g in gpus:
        q = g['gh'] * y; rev = q * h['p']; kwh = g['w'] * 24 / 1000
        rows.append(dict(g, qtc=q, rev=rev, pw=kwh * ELEC, profit=rev - kwh * ELEC if g['w'] else None, be=rev / kwh if g['w'] else None))
    return dict(h, y=y, usd=y * h['p'], nh=h['diff'] / h['bt'] / 1e12, rows=rows, ref=next(r for r in rows if r['name'] == REF))


def pct(a, b):
    return None if not b else (a / b - 1) * 100

def fp(x):
    return '' if x is None else ('0.0%' if abs(x) < 0.05 else '%+.1f%%' % x)

def table(cols, body, text_cols=(0,)):
    cl = lambda i: '' if i in text_cols else ' class="n"'
    th = ''.join('<th%s>%s</th>' % (cl(i), esc(c)) for i, c in enumerate(cols))
    trs = ''.join('<tr>' + ''.join('<td%s>%s</td>' % (cl(i), c) for i, c in enumerate(r)) + '</tr>\n' for r in body)
    return '<div class="tw wide"><table>\n<tr>%s</tr>\n%s</table></div>' % (th, trs)


def make(lang, ui, hist, gpus, site_name):
    """返回这一语言的报告页面列表（首页、周报月报、日报，新的在前）。"""
    T = ui['rep']
    days = [metrics(h, gpus) for h in sorted(hist, key=lambda h: h['d'])]
    if not days: return []
    byd = {m['d']: m for m in days}
    D = lambda s: datetime.date.fromisoformat(s)
    pid = lambda d: 'report-' + d
    lk = lambda d, text=None: '<a href="#%s">%s</a>' % (pid(d), esc(text or d))
    pages = []

    def page(id_, path, nav, h1, title, lead, body, date, side=True):
        pages.append({'id': id_, 'sec': 'reports', 'cat': None, 'hot': False, 'h1': h1, 'nav': nav, 'title': title, 'path': path,
                      'desc': lead, 'dir': (lang + path).strip('/') + '/', 'date': date, 'side': side, 'nopn': True,
                      'body': '<h1>%s</h1>\n<p class="lead">%s</p>\n%s' % (esc(h1), esc(lead), body)})

    def gpu_table(m):
        c = ui['gpu_cols']
        return table([c[0], c[1], c[2], c[4], c[5], c[6], c[7], T['be_col']],
                     [[esc(r['name']), '%.3f' % r['gh'], r['w'] or '', '%.4f' % r['qtc'], '%.2f' % r['rev'],
                       ('%.2f' % r['pw']) if r['w'] else '', ('%.2f' % r['profit']) if r['w'] else '', ('%.2f' % r['be']) if r['w'] else ''] for r in m['rows']])

    def day_rows(ms):
        return [[lk(m['d']), '%.2f' % m['p'], '%.2f' % (m['diff'] / 1e12), '%.4f' % m['y'], '%.2f' % m['usd'], '%.2f' % m['ref']['profit']] for m in ms]

    # ---------- 周报、月报 ----------
    last = D(days[-1]['d'])
    periods = []                                   # (id, path, kind, 起, 止, 记录)
    wk = {}
    for m in days:
        d = D(m['d']); mon = d - datetime.timedelta(days=d.weekday())
        wk.setdefault(mon, []).append(m)
    for mon, ms in wk.items():
        if last > mon + datetime.timedelta(days=6) and len(ms) >= 2:
            periods.append(('report-week-' + mon.isoformat(), '/reports/week-' + mon.isoformat(), 'w', mon, mon + datetime.timedelta(days=6), ms))
    mo = {}
    for m in days: mo.setdefault(m['d'][:7], []).append(m)
    for ym, ms in mo.items():
        y, mth = int(ym[:4]), int(ym[5:])
        end = (datetime.date(y + (mth == 12), mth % 12 + 1, 1) - datetime.timedelta(days=1))
        if last > end and len(ms) >= 7:
            periods.append(('report-month-' + ym, '/reports/month-' + ym, 'm', datetime.date(y, mth, 1), end, ms))
    periods.sort(key=lambda x: (x[4], x[2]), reverse=True)

    def period_name(kind, a, b):
        return T['w_name'].format(a=a.isoformat(), b=b.isoformat()) if kind == 'w' else T['m_name'].format(ym=a.isoformat()[:7])

    # ---------- 首页 ----------
    L = days[-1]
    idx = '<h2>%s</h2>\n<p>%s</p>\n' % (esc(T['idx_latest_h2']), T['idx_latest'].format(
        link=lk(L['d'], T['d_h1'].format(d=L['d'])), price='%.2f' % L['p'], usd='%.2f' % L['usd'], card=REF, profit='%.2f' % L['ref']['profit']))
    if periods:
        idx += '<h2>%s</h2>\n<ul>%s</ul>\n' % (esc(T['idx_periods_h2']), ''.join('<li><a href="#%s">%s</a></li>' % (i, esc(period_name(k, a, b))) for i, _, k, a, b, _ in periods))
    idx += '<h2>%s</h2>\n%s\n<p class="note">%s</p>' % (esc(T['idx_days_h2']), table(T['cols_days'], day_rows(reversed(days))), esc(T['method'].format(card=REF)))
    page('reports', '/reports/', T['idx_nav'], T['idx_h1'], T['idx_title'],
         T['idx_lead'].format(n=len(days), first=days[0]['d'], last=L['d']), idx, L['d'])

    for i_, path, kind, a, b, ms in periods:
        f, l = ms[0], ms[-1]
        hi, lo = max(ms, key=lambda m: m['p']), min(ms, key=lambda m: m['p'])
        nm = period_name(kind, a, b)
        lead = T['p_lead'].format(name=nm, n=len(ms), p0='%.2f' % f['p'], p1='%.2f' % l['p'], pchg=fp(pct(l['p'], f['p'])),
                                  phi='%.2f' % hi['p'], dhi=hi['d'], plo='%.2f' % lo['p'], dlo=lo['d'],
                                  d0='%.2f' % (f['diff'] / 1e12), d1='%.2f' % (l['diff'] / 1e12), dchg=fp(pct(l['diff'], f['diff'])))
        avg = sum(m['usd'] for m in ms) / len(ms)
        body = '<h2>%s</h2>\n<ul>\n' % esc(T['p_h2_sum'])
        body += '<li>%s</li>\n' % esc(T['p_income'].format(usd='%.2f' % avg, u0='%.2f' % f['usd'], u1='%.2f' % l['usd'], uchg=fp(pct(l['usd'], f['usd']))))
        body += '<li>%s</li>\n' % esc(T['p_card'].format(card=REF, n=len(ms), q='%.4f' % sum(m['ref']['qtc'] for m in ms),
                                                          rev='%.2f' % sum(m['ref']['rev'] for m in ms), profit='%.2f' % sum(m['ref']['profit'] for m in ms)))
        best, worst = max(ms, key=lambda m: m['usd']), min(ms, key=lambda m: m['usd'])
        if best is not worst:
            body += '<li>%s</li>\n' % T['p_bestworst'].format(best=lk(best['d']), bu='%.2f' % best['usd'], worst=lk(worst['d']), wu='%.2f' % worst['usd'])
        body += '</ul>\n<h2>%s</h2>\n%s\n' % (esc(T['p_h2_days']), table(T['cols_days'], day_rows(ms)))
        body += '<p class="note">%s</p>\n<p><a href="#reports">%s</a></p>' % (esc(T['p_note'].format(n=len(ms)) + ' ' + T['method'].format(card=REF)), esc(T['all']))
        h1 = (T['w_h1'] if kind == 'w' else T['m_h1']).format(a=a.isoformat(), b=b.isoformat(), ym=a.isoformat()[:7])
        page(i_, path, nm, h1, h1 + ' | ' + site_name, lead, body, b.isoformat())

    # ---------- 日报 ----------
    order = list(reversed(days))
    for n, m in enumerate(order):
        i = days.index(m)
        prev = days[i - 1] if i > 0 else None
        nxt = days[i + 1] if i < len(days) - 1 else None
        w = byd.get((D(m['d']) - datetime.timedelta(days=7)).isoformat())
        ref = m['ref']
        lead = T['d_lead'].format(d=m['d'], price='%.2f' % m['p'], diff='%.2f' % (m['diff'] / 1e12), y='%.4f' % m['y'], usd='%.2f' % m['usd'],
                                  card=REF, q='%.4f' % ref['qtc'], rev='%.2f' % ref['rev'], profit='%.2f' % ref['profit'])
        R = T['rows']
        vals = [(R[0], 'p', '$%.2f'), (R[1], 'diff', None), (R[2], 'nh', '%.1f TH/s'), (R[3], 'bt', '%.1f s'), (R[4], 'r', '%.4f QTC'), (R[5], 'y', '%.4f QTC'), (R[6], 'usd', '$%.2f')]
        rows = []
        for name, k, f in vals:
            v = ('%.2f T' % (m[k] / 1e12)) if k == 'diff' else f % m[k]
            rows.append([esc(name), v, fp(pct(m[k], prev[k])) if prev else '', fp(pct(m[k], w[k])) if w else ''])
        body = '<h2>%s</h2>\n%s\n' % (esc(T['d_h2_data']), table(T['d_cols'], rows))
        # 观察：按条件触发
        notes = []
        if prev:
            for k, up, dn in (('p', 'n_price_up', 'n_price_down'), ('diff', 'n_diff_up', 'n_diff_down'), ('usd', 'n_income_up', 'n_income_down')):
                c = pct(m[k], prev[k])
                if abs(c) >= THRESH: notes.append(T[up if c > 0 else dn].format(pct='%.1f' % abs(c), prev=prev['d']))
            if (D(m['d']) - D(prev['d'])).days > 1: notes.append(T['n_gap'].format(prev=prev['d']))
        else:
            notes.append(T['n_first'])
        past = days[:i]
        if len(past) >= 6:
            if m['usd'] > max(x['usd'] for x in past): notes.append(T['n_high'].format(n=len(past) + 1, first=days[0]['d']))
            elif m['usd'] < min(x['usd'] for x in past): notes.append(T['n_low'].format(n=len(past) + 1, first=days[0]['d']))
        loss = [r['name'] for r in m['rows'] if r['w'] and r['profit'] < 0]
        tight = [r['name'] for r in m['rows'] if r['w'] and 0 <= r['profit'] and r['be'] < 2 * ELEC]
        if loss: notes.append(T['n_loss'].format(cards=T.get('sep', ', ').join(loss)))
        if tight: notes.append(T['n_tight'].format(cards=T.get('sep', ', ').join(tight)))
        if prev and not any(abs(pct(m[k], prev[k])) >= THRESH for k in ('p', 'diff', 'usd')): notes.insert(0, T['n_flat'].format(prev=prev['d']))
        body += '<h2>%s</h2>\n<ul>\n%s</ul>\n' % (esc(T['d_h2_notes']), ''.join('<li>%s</li>\n' % esc(x) for x in notes))
        body += '<h2>%s</h2>\n%s\n' % (esc(T['d_h2_gpu']), gpu_table(m))
        body += '<p class="note">%s</p>\n' % esc(T['d_note'].format(psrc=m.get('psrc', ''), nsrc=m.get('nsrc', '')) + ' ' + T['method'].format(card=REF))
        nav = []
        if prev: nav.append('%s %s' % (esc(T['d_prev']), lk(prev['d'])))
        if nxt: nav.append('%s %s' % (esc(T['d_next']), lk(nxt['d'])))
        nav.append('<a href="#reports">%s</a>' % esc(T['all']))
        nav.append('<a href="#mining-calculator">%s</a>' % esc(T['calc']))
        body += '<p>%s</p>' % ' · '.join(nav)
        page(pid(m['d']), '/reports/' + m['d'], m['d'], T['d_h1'].format(d=m['d']), T['d_title'].format(d=m['d']) + ' | ' + site_name, lead, body, m['d'], side=n < 14)
    return pages
