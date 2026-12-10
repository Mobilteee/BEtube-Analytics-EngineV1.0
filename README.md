# BEtube V3.0 · 长视频反向工程与国内二创选题工作台

贴入 **Bilibili / YouTube** 视频链接或分享口令，一键完成多源数据采集、漏斗指标预计算、评论区情绪反向工程，并生成 **微博热搜风国内二创爆款标题榜**、**高能切片剪辑单** 与 **多平台互动拍摄脚本**。

## 核心能力

- **一键直出工作流**：支持粘贴完整分享口令、`b23.tv` 短链、YouTube `/watch` / `/live/` / `youtu.be/` 链接，回车即可串联抓取与分析。
- **双平台自动路由审计**：自动识别 B站 / YouTube 并加载对应方法论模板，Python 侧先行完成点赞率、互动率、三连转化率、弹幕密度与异常信号计算。
- **国内二创爆款标题热搜榜**：首屏直出 TOP 5 爆款选题及侧重流量关键词，支持叠加「影视爽剧 / 社会议题 / 搞笑整活 / 商业科普 / 人设安利 / 极限挑战 / 职场认知」分区影响因子，即时生成多元风格标题。
- **本土二创执行工作台**：自动提取可执行高能时间戳剪辑单、按平台（抖音 / B站 / 视频号 / 小红书）生成四段式拍摄分镜脚本与封面互动打法。
- **本地私钥严格隔离**：仅在本机 `localhost` 运行时自动读取本地 `.streamlit/secrets.toml` / 环境变量中的 `DEEPSEEK_API_KEY` 或 `DIFY_API_KEY`，公网演示模式下自动屏蔽本地私钥，支持免 Key 体验 B站《铁拳教育》与 YouTube MrBeast《真人鱿鱼游戏》完整示例。

## 快速开始（本地运行）

```bash
pip install -r requirements.txt
streamlit run app.py
```

### 本地密钥配置（可选，不会提交到仓库）

在本地新建 `.streamlit/secrets.toml`（已在 `.gitignore` 中严格忽略）：

```toml
# 二选一或同时配置（仅本机运行生效）
DEEPSEEK_API_KEY = "sk-xxxxxxxxxxxxxxxx"
DIFY_API_KEY = "app-xxxxxxxxxxxxxxxx"

# 可选抓取加速配置
# YOUTUBE_API_KEY = "AIza..."
# SUPADATA_API_KEY = "sd_..."
# BILIBILI_COOKIE = "SESSDATA=..."
# PROXY_URL = "http://127.0.0.1:7890"
```

## 项目结构

```text
├── app.py                   # Streamlit V3.0 主工作台（2×2 Bento 布局）
├── services/                # 解耦业务层（可复用至 FastAPI / 小程序）
│   ├── fetcher.py           # B站/YouTube 并发数据与字幕采集
│   ├── metrics.py           # 漏斗指标预计算 & SRT 压缩清洗
│   ├── analyzer.py          # DeepSeek / Dify 流式分析 & 结构化解析
│   ├── niche.py             # 热搜标题分区影响因子引擎
│   ├── studio.py            # 切片剪辑单 & 互动脚本生成器
│   ├── security.py          # 本地运行隔离与密钥保护
│   └── demos.py             # 免 Key 双平台示例报告
├── ui/                      # 暗色编辑风 UI 与缓存可视化图表
│   ├── styles.py
│   └── charts.py
└── prompts/                 # B站 / YouTube 审计方法论模板
```
