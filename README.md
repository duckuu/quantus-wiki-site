# Quantus 矿工百科

多页静态站。只需要 Python 3，没有其他依赖。

## 目录

| 路径 | 内容 |
|---|---|
| `content/<语言>.html`（zh、en、ru、es） | 每种语言的全部页面。每个 `<article class="pg" id="...">` 是一页 |
| `content/<语言>.ui.json` | 每种语言的界面文字（导航、按钮、表头） |
| `data/data.json` | 每日数据：币价、难度、全网算力、出块时间、区块奖励、区块高度 |
| `data/gpus.json` | 显卡算力和功耗表 |
| `config.json` | 域名、站名、赞助方、站长验证码、统计代码 |
| `static/` | 样式、脚本、图片。会被复制到 `dist/assets/` |
| `build.py` | 生成器，输出到 `dist/` |
| `scripts/update_data.py` | 取 WhatToMine（网络数据）和 BigONE（币价），写入 `data/data.json` 和 `data/history.json` |
| `.github/workflows/daily.yml` | 每天自动更新数据 |

## 本地预览

```
python3 build.py
python3 -m http.server 8000 --directory dist
```

打开 http://localhost:8000/

## 上线前要改的

1. `config.json` 的 `site_url` 改成正式域名。canonical、hreflang、sitemap 都用它。
2. `config.json` 的 `verification` 填 Google、Bing、Yandex 给的验证码。
3. `config.json` 的 `analytics` 填 Cloudflare Web Analytics 的 token 或 GA4 的 ID。
4. 赞助方 logo：把图片放到 `static/img/`，在 `config.json` 的 `sponsor.logo` 填 `assets/img/文件名`。

## 部署到 Cloudflare Pages

1. 把这个目录推到一个 GitHub 仓库。
2. Cloudflare Pages 新建项目，连接该仓库。
3. 构建命令 `python3 build.py`，输出目录 `dist`。
4. 绑定域名。

之后每次推送都会自动重新构建。`daily.yml` 每天更新 `data/data.json` 并提交，这次提交会触发 Cloudflare 重新构建，页面上的数字就更新了。

## 内容怎么写

- 每页的 `data-u` 是网址路径，`data-t` 是 SEO 标题，`data-n` 是导航里的名字，`data-s` 是所属栏目。
- 问答页 id 以 `faq-` 开头，网址自动是 `/faq/<id 去掉 faq->/`，`data-c` 是分类。
- 站内链接写 `href="#页面id"`，生成时会换成真实路径。
- 第一个 `<p class="lead">` 同时用作 meta description 和搜索摘要。
- 步骤标题用 `<h3>第 N 步：…</h3>`，三步以上会自动生成 HowTo 结构化数据。
- 图片放 `static/img/`，页面里写 `<img src="{{root}}assets/img/文件名" alt="说明">`。
- 可用的数据占位符：`{{date}} {{price}} {{yield}} {{usd_per_gh}} {{diff_t}} {{reward}} {{block_time}} {{nethash}} {{nethash_real}} {{emission}} {{d5090}} {{d4090}} {{d3080}} {{rev4090}} {{m4090}} {{bigone_url}} {{bigone_qtc_url}}`
- 表格占位符：`<!--GPU_PROFIT-->` `<!--GPU_RANK-->` `<!--SOLO-->` `<!--EMI-->`
- BigONE 交易页链接统一写 `{{bigone_qtc_url}}`，地址在 `config.json` 的 `sponsor.qtc_url`，改一处全站生效。

## 加一种语言

现有中文（zh）、英文（en）、俄语（ru）、西班牙语（es）。再加一种语言，以 xx 为例：

1. 复制 `content/en.html` 为 `content/xx.html`，翻译内容。每页的 `id`、`data-s`、`data-u` 保持不变，`data-n`、`data-t`、`data-c` 和正文翻译。
2. 复制 `content/en.ui.json` 为 `content/xx.ui.json`，翻译，并改好 `hreflang`、`htmllang`、`oglocale`。
3. 在 `config.json` 的 `site_name` 和 `tagline` 里加上 `xx`。

重新构建后会自动生成 `/xx/`、语言切换、hreflang、该语言的 sitemap 条目、搜索索引和 llms.txt。根路径 `/` 按浏览器语言跳转，匹配不到时去默认语言。

## 自动生成的文件

`sitemap.xml`、`robots.txt`、`llms.txt`、`llms-full.txt`、`404.html`、每页的 canonical、hreflang、Open Graph、BreadcrumbList、FAQPage、HowTo、TechArticle 结构化数据、站内搜索索引。

## 实时价格

页面打开后，`static/site.js` 会请求本站的 `/api/price`（由 `worker.js` 转发 BigONE 的 QTC/USDT 最新价，边缘缓存 15 秒），失败时直接请求 BigONE，都失败则保留每日数据里的价格。之后每 30 秒刷新一次。

随价格变动的数字在构建时用 `lp()` 包成 `<span class="lp">`：顶部币价、每 GH/s 日收入、各显卡的日收入和日利润、收益计算器的默认币价。难度、算力、区块奖励仍然每天更新一次。

## 每日数据的触发

`daily.yml` 有两个触发来源，谁触发都行：

- GitHub 自带的 schedule（保留，但触发率很低）。
- Cloudflare 定时器：`wrangler.toml` 里的 `[triggers] crons = ["17 0 * * *"]` 每天 UTC 00:17 调用 `worker.js` 的 `scheduled`，由它用 `GITHUB_TOKEN` 调 GitHub 接口触发 `daily.yml`。

`GITHUB_TOKEN` 在 Cloudflare 该 Worker 的 Variables and Secrets 里添加，类型 Secret，需要对本仓库有 Actions 的读写权限。没有令牌时定时函数只打一行日志并跳过；GitHub 返回非 2xx 时抛出错误，可在 Cloudflare 日志里看到。

## 挖矿日报、周报、月报

- `data/history.json`：每天一条历史记录（`d` 日期、`p` 币价、`diff` 难度、`bt` 出块时间、`r` 区块奖励、`psrc`/`nsrc` 数据来源）。
- `scripts/update_data.py` 每天运行时，币价（BigONE）和网络数据（WhatToMine）都取到，才追加当天一条记录；数据不完整的日期不生成日报。
- `reports.py` 在构建时由历史记录生成页面，四种语言同步：
  - `/reports/`：首页，按天列出全部记录；
  - `/reports/YYYY-MM-DD/`：日报，当天数据、和前一条记录及 7 天前的对比、各显卡收益、盈亏电价；
  - `/reports/week-YYYY-MM-DD/`：周报（周一到周日），这一周结束且至少有 2 天记录时生成；
  - `/reports/month-YYYY-MM/`：月报，这个月结束且至少有 7 天记录时生成。
- 日报"观察"一节按条件写：币价、难度、单位算力收入变化超过 5%，创记录以来新高或新低（至少 7 天记录后），出现亏损或利润很薄的显卡，中间有缺失日期。阈值在 `reports.py` 顶部。
- 报告里的数字是历史快照，不随实时币价变动。文字模板在 `content/<语言>.ui.json` 的 `rep` 里。
- 手动补一天：往 `data/history.json` 加一条记录再构建即可。删掉某条记录，对应的日报也会消失。
- 2026-12-12 的记录取自 Kryptex 页面，12-13 和 12-14 取自 WhatToMine（算力站当天记录的数值），之后由每日任务写入。
