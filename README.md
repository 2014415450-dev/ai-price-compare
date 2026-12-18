# 全网AI会员真实比价（独立网站版）

聚合 10 家 AI 会员比价来源的公开报价：Gemini / GPT / Muse / Grok / Cursor / Codex / 接码 / 虚拟卡 / 中转站 / 邮箱等两级分类，含价格、库存、店铺、来源与购买外链。纯静态网站，无需构建、无需数据库。

## 目录结构

```
index.html            页面入口
assets/style.css      样式
assets/app.js         搜索 / 两级分类 / 来源筛选 / 排序 / 分页
data/listings.json    报价数据快照（含更新时间与各来源统计）
scripts/refresh.py    数据刷新脚本（仅 Python 标准库）
```

## 本地预览

```bash
cd ai-price-website
python3 -m http.server 8000
# 浏览器打开 http://localhost:8000
```

注意：页面通过 `fetch` 读取 `data/listings.json`，请用上面的 http 服务打开，不要直接双击 `index.html`（浏览器会拦截本地文件读取）。

## 部署

### GitHub Pages
1. 把本目录内容推到一个 GitHub 仓库（`index.html` 在仓库根目录）。
2. 仓库 Settings → Pages → Source 选 `Deploy from a branch`，分支选 `main`、目录选 `/ (root)`。
3. 等一两分钟，用 `https://<用户名>.github.io/<仓库名>/` 访问；也可以在 Pages 设置里绑自己的域名。

### Vercel
1. 在 Vercel 导入该仓库，或在本目录运行 `npx vercel`。
2. Framework Preset 选 `Other`，Build Command 留空，Output Directory 填 `.`。
3. 部署后即可用分配的域名访问，也可在项目设置里绑自己的域名。

### 自己的 Nginx 服务器
```nginx
server {
    listen 80;
    server_name price.example.com;   # 改成你的域名
    root /var/www/ai-price-website;  # 本目录上传到这里
    index index.html;
    gzip on;
    gzip_types application/json text/css application/javascript;
    location / { try_files $uri $uri/ =404; }
}
```
`data/listings.json` 约 3.5 MB，开启 gzip 后传输体积小很多。HTTPS 可用 Certbot 一键签发：`sudo certbot --nginx -d price.example.com`。

## 定时刷新数据

```bash
python3 scripts/refresh.py            # 全量刷新 10 个来源，重写 data/listings.json
python3 scripts/refresh.py --dry-run  # 只抓取并报告，不写文件
python3 scripts/refresh.py --source AI价网 --limit-pages 20
```

脚本只用 Python 标准库（系统有 `curl` 时会自动用它兜底抓取）。它会剔除 ¥0.01 类诱饵价、跨来源按购买链接去重保留最低价；某个来源抓取失败或结果太少时，保留该源上次的数据并在输出里报告，不会整站变空。

每天自动刷新（Linux cron 示例，每天 09:00）：

```cron
0 9 * * * cd /var/www/ai-price-website && /usr/bin/python3 scripts/refresh.py >> refresh.log 2>&1
```

部署在 GitHub Pages / Vercel 时，静态托管本身不能跑定时任务：可以在自己的电脑或服务器上用 cron 跑刷新，再把更新后的 `data/listings.json` 推回仓库触发重新部署；或用 GitHub Actions 的 schedule 工作流跑脚本并提交数据文件。

## 数据来源与风险说明

已接入来源（公开报价抓取，每条报价在页面上标注来源）：AI价网 aiprice.club、卡网大全 cardnav.xyz、别买贵 aiapiprice.com、PriceAI priceai.cc、BiWu.Ai biwu.ai、AIFeeRadar aifeeradar.com、AI Price Memory ai.pricememo.cn、全渠搜 quanqusou.com、AIradar airadar.vip、知途拾价 price.yufu.pub。水獭、OpenPrice、就爱比等抓不到商品级公开数据的站点只列在页面底部的来源目录中。

本站只聚合公开报价信息，不参与交易、不收款、不发货。成品号、代充、拼车、学生优惠代认证等非官方渠道可能违反对应平台条款，存在掉订阅、封号、账号被找回和资金风险；低价通常对应短质保、拼车或非标准规格。下单前请核对交付方式、质保时长与库存，不要向商家提供账号密码和验证码。价格与库存以店铺页面为准。
