# AI Cost Radar — 零成本全自动获客与变现上线指南

本项目是一套**零服务器成本、零付费 API 成本、云端每天自动更新并主动推送到搜索引擎**的英文程序化 SEO（Programmatic SEO）工具矩阵站：**AI Cost Radar（全球大模型 API 成本与本地显存回本计算器）**。

---

## 一、为什么选这个赛道？（精准匹配你的 3 个要求）

1. **几乎不需要你参与**：
   - 无需写文章、无需做客服、无需发货。
   - 每天自动从免密钥公开数据源同步全球 470+ 个大模型（OpenAI、Claude、Gemini、DeepSeek、Qwen 等）最新价格，一旦有大厂发新模型，当天自动生成专属计算器页面与对比页面。
2. **启动资金 = 0 元**：
   - 纯静态架构（零外部依赖 Python 标准库构建），直接免费托管在 **GitHub Pages** 或 **Cloudflare Pages**，云端定时任务由 **GitHub Actions** 每天免费自动运行。
3. **自动被动获客 + 双通道收款**：
   - **自动获客**：一次构建自动生成 **600+ 个精准高转化英文长尾工具页**（如 `DeepSeek API pricing calculator`、`Claude vs Gemini API cost`、`Free LLM APIs list`、`Qwen 35B VRAM requirements`），自带 Google 富文本结构化数据（JSON-LD）与 **IndexNow 自动提交收录**。
   - **变现通道 1（上线即可挂，0 流量门槛）**：高佣金云主机 / AI VPS / 本地硬件联盟推广（Hostinger VPS 40%+ 佣金、DigitalOcean 12 个月 10% 持续分润、Amazon 硬件返佣）。
   - **变现通道 2（流量稳定后叠加）**：Google AdSense 自动展示广告（合规隐私政策 `Privacy Policy` 与 `FTC Affiliate Disclosure` 已全部自动生成好，过审无忧）。

---

## 二、你只需要做一次的 3 步收款与上线操作（约 20 分钟）

> **安全提醒**：请**自行**在以下官方平台注册并绑定你自己的收款银行卡 / PayPal / Payoneer，**切勿将银行卡号发给任何人或 AI**。

### 第 1 步：免费把网站部署上线（0 元）
1. 登录你的 [GitHub](https://github.com) 账号，新建一个公开仓库（例如命名为 `ai-cost-radar`）。
2. 在本对话中直接对我说：**“帮我把 `ai-cost-radar` 推送到我的 GitHub 仓库 `<你的仓库地址>`”**，我会自动帮你完成推送。
3. 打开 GitHub 仓库的 **Settings → Pages → Build and deployment**，将 **Source** 选为 **GitHub Actions**。
   - 完成后，`.github/workflows/daily-deploy.yml` 就会每天自动在云端抓最新数据、构建 600+ 个页面并免费发布上线！（即使你的 Mac 关机也会 24 小时照常运行）。
   - *（进阶可选）* 也可以把该 GitHub 仓库一键连接到 **Cloudflare Pages**，获得全球极速 CDN 与 `https://你的名字.pages.dev` 免费域名。

### 第 2 步：注册联盟账号并填入你的专属推广链接
去以下任一联盟后台免费注册，拿到你的专属推广链接后，打开 [`config/monetization.json`](./config/monetization.json) 替换 `url` 字段即可（或者直接把你的推广链接发给我，我帮你填好并自动重新部署全站 600+ 页面）：
- **Hostinger Affiliate**（推荐，VPS 单笔佣金 40%+，支持 PayPal / 银行电汇）
- **Impact.com / CJ 联盟 → 申请 DigitalOcean**（推荐，开发者刚需，新客首年消费 10% 持续分润，支持国内银行卡直接电汇收款）
- **Amazon Associates（亚马逊海外联盟）**（推荐 Mac Mini / RTX 显卡本地跑大模型硬件返佣）

### 第 3 步：（后续流量起量后）开启 Google AdSense 自动躺赚广告费
1. 去 [Google AdSense](https://www.google.com/adsense/) 提交你的线上网址申请（需要国内一类储蓄卡接收美金电汇，如招商银行等）。
2. 审核通过后，把 `ca-pub-xxxxxxxx` 填入 [`config/monetization.json`](./config/monetization.json) 的 `adsense_client_id`，脚本会自动在全站 600+ 页面注入合规广告并自动生成 `ads.txt`！
