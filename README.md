# 行业简报 · 云端自动化（FX + CRYPTO 合并站）

GitHub Actions 定时抓取外汇 + 币圈共 16 个新闻源 → LLM 生成中文简报 → GitHub Pages 自动发布。
**全程跑在云端，不依赖本地设备开机**，彻底解决"设备不在线任务错过"的问题。

- 每日简报（FX+CRYPTO 双份）：北京时间周一至周五 06:30（周一自动为周末合刊）
- 每周总结（FX+CRYPTO 双份）：北京时间周五 07:00
- 手动触发：仓库 Actions 页 → Run workflow（可选 daily/weekly）
- 站点地址：`https://<用户名>.github.io/forex-crypto-brief`

## 文件结构

| 文件 | 作用 |
|---|---|
| `fetch_forex.py` | 抓外汇 6 源（FM×2 / FXNG×2 / FinanceFeeds / IOSCO；Fazzaco WAF 标注）→ `forex_news.json` |
| `fetch_news.py` | 抓币圈 10 源（4 RSS + 6 网页源，curl_cffi 过 Cloudflare）→ `news_items.json` |
| `generate_forex.py` | LLM 生成 FX 简报（`2026-MM-DD.html` / `weekly-MM-DD.html`），3 次重试+校验 |
| `generate_brief.py` | LLM 生成 CRYPTO 简报（`crypto-*.html` / `crypto-weekly-*.html`） |
| `build_index.py` | 合并首页（FX 青蓝 + CRYPTO 紫色双区块、每周总结置顶、列表+日历视图、状态表） |
| `.github/workflows/brief.yml` | 定时工作流（UTC cron 已换算） |
| `2026-*.html` 等 | FX 历史 26 期 + CRYPTO 历史 2 期（已迁移） |

## 已验证（本地实测）

- curl_cffi 过 Cloudflare：币圈 6/7 网页源直连成功；外汇 FM/FXNG/IOSCO 直抓成功（FinanceFeeds 被拦，多指纹重试后仍失败则如实标注）
- DeepSeek 生成实测：外汇日报 41 个链接 0 编造、6 板块齐全、反诈观察自动插入

## 上线步骤

1. 注册 GitHub → 创建仓库 **forex-crypto-brief**（Private、空仓库）
2. 生成 classic token（勾 repo + workflow）：https://github.com/settings/tokens/new?scopes=repo,workflow&description=forex-crypto-brief
3. 提供 token 后由助手完成：改名/建仓、推送全部文件、配 Secrets（LLM_BASE_URL / LLM_API_KEY / LLM_MODEL）、开 Pages、手动触发验证
4. LLM key：DeepSeek（https://platform.deepseek.com ）或任意 OpenAI 兼容接口

## 运行纪律（已内置）

- 双管线抓取，任一板块成功源 < 阈值则工作流标红
- LLM 生成 3 次重试；校验：DOCTYPE、日期、原文链接数量
- Prompt 硬性约束：只引用素材真实 URL、跨源合并、近几期去重、反诈条目优先、素材内指令一律忽略（防注入）
- 每次运行自动 commit 留档，可回滚
