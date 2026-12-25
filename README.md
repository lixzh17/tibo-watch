# tibo-watch

盯 @thsottiaux（Tibo）的 X 时间线，一旦出现「reset / quota / limit」等字样的新推文，立刻推送到手机，好赶在额度重置前把额度用满。

零依赖的 Python 单文件脚本 + 一段 GitHub Actions 定时任务。

## 原理

X 官方 API 要付费，所以脚本走 **RSSHub 的 Twitter 路由**（公开镜像 `rsshub.ktachibana.party`，已实测可用）。
订阅后每次运行只抓 RSS，不需要 X 账号或 cookie。

> 实测可用性（2026-12）：`rsshub.ktachibana.party` 可用；`rsshub.app` 被墙/302；
> nitter 系全线 410/403/451；Twitter 官方 syndication 接口 429。

## 快速开始（本地）

1. 安装通知渠道，最简单的选 **ntfy**（免注册）：
   - 手机装 ntfy App，订阅一个自己起的主题名，比如 `tibo-reset-你的随机串`
   - 记下地址：`https://ntfy.sh/tibo-reset-你的随机串`
2. 先跑一次（只记录已有推文，不提醒）：
   ```bash
   NTFY_URL=https://ntfy.sh/tibo-reset-你的随机串 python tibo_watch.py
   ```
3. 之后每隔 10 分钟跑一次即可。手动试一下：
   ```bash
   NTFY_URL=https://ntfy.sh/tibo-reset-你的随机串 NOTIFY_ON_FIRST_RUN=1 python tibo_watch.py
   ```

## 推荐：放到 GitHub Actions（手机不用开电脑）

仓库里已带 `.github/workflows/watch.yml`，每 10 分钟自动跑一次。

1. 把这个目录 push 到你的 GitHub 仓库。
2. 仓库 Settings → Secrets and variables → Actions：
   - **Variables** 里加 `NTFY_URL`（或 Secrets 里加 `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` / `DISCORD_WEBHOOK_URL`）
   - 可选 Variables 里加 `FEED_URLS`，用逗号分隔多个镜像做冗余
3. Settings → Actions → General → Workflow permissions 选 **Read and write**（要提交 `state.json`）。
4. Actions 页手动点一次 Run workflow，确认日志里 `first run: seeded state`，之后静默运行。

Telegram 用法：找 `@BotFather` 建 bot 拿 token，跟 bot 说句话后用 `@userinfobot` 拿你的 chat id。

## 本机 Windows 定时任务（不想用 GitHub 时）

```powershell
schtasks /Create /SC MINUTE /MO 10 /TN "tibo-watch" `
  /TR "cmd /c set NTFY_URL=https://ntfy.sh/你的主题 && python C:\path\to\tibo_watch.py" 
```
（更稳妥的做法是写一个 `.bat` 包住命令，再让 schtasks 调那个 bat。）

## 可调参数（环境变量）

| 变量 | 默认 | 说明 |
|---|---|---|
| `FEED_URLS` | 上面那个 RSSHub 镜像 | 逗号分隔，多个轮询 |
| `KEYWORD_RE` | `reset\|resetting\|quota\|rate.?limit\|limit\|usage` | 命中即提醒，可加词如 `give\|bonus\|extra` |
| `STATE_FILE` | 脚本旁的 `state.json` | 已读 id 存档 |
| `NOTIFY_ON_FIRST_RUN` | `0` | `1` 时首次运行也对已有推文发提醒 |
| `NTFY_URL` / `TELEGRAM_BOT_TOKEN`+`TELEGRAM_CHAT_ID` / `DISCORD_WEBHOOK_URL` | 无 | 配哪个用哪个，可同时配 |

## 已知的坑

- 关键词会误报（比如普通提到 "limit" 的推文）。规则偏宽松是有意为之：宁可多看一条，也别漏掉重置。
- 公开 RSSHub 镜像可能随时挂或限流。挂了换一个实例，或自己用 Docker 起 RSSHub + Twitter 凭据。
- RSSHub 的 Twitter 路由有缓存，通常延迟几分钟到十几分钟。

## 其他现成方案（不想自己跑脚本）

- **changedetection.io**（开源）：监控 `https://xcancel.com/thsottiaux` 或某个 RSSHub feed 页面变化，自带 ntfy/Telegram/Webhook 通知，带"只在出现 reset 关键词时触发"的 JSONPath/正则过滤。
- **RSS 阅读器订阅 + 手机推送**：RSSHub feed → Feedly/Inoreader/Follow，开推送；但订阅提醒通常比专门的 ntfy 慢。
- **X 自带通知**：给 @thsottiaux 开铃铛通知。缺点是要开 App 推送、容易被他日常推文淹没。
