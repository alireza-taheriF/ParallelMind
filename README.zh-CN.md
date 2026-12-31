<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.es.md">Español</a> · <a href="README.fa.md">فارسی</a> · <a href="README.ja.md">日本語</a></p>

![ParallelMind](docs/assets/banner.svg)

# ParallelMind

**只需提交一次任务，就能让 AI 智能体协调数千项操作。**

智能体决定要查什么、如何判断结果。ParallelMind 负责并发读取、过滤、去重和排序，最后只返回有用的字段。支持 Python 3.11 及以上版本，本地运行无需模型密钥。

![两组模拟等待任务的实测进度](docs/assets/terminal.gif)

## 实测表现

在[包含 100 条记录的 MCP 测试](reports/v06/host.jsonl)中，逐条调用 100 次与批量调用 1 次得到的前 20 个 ID 及顺序完全一致。应用层收发数据量的中位数从 127,982 字节降至 5,537 字节。实际模型用量和订阅额度变化尚未测量。

![100 个本地 HTTP 请求的耗时](docs/assets/http.svg)

[本地 HTTP 实验](reports/v06/README.md)中，并发数为 8 时耗时中位数最低。对于简单算术，普通 Python 循环更快。

## 快速开始

先安装 Git 和 [uv](https://docs.astral.sh/uv/)，然后运行开发分支上的示例。
~~~sh
git clone -b v0.6/universal-parallel-execution https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo --live
uv run parallelmind run examples/batch.json
~~~

## MCP 接入与示例

在支持标准输入输出的客户端里启动 `uv run parallelmind mcp`。已用官方 Python 客户端验证。ChatGPT、Codex、Claude Code、Cursor 和 Gemini CLI 仍需逐一测试。[配置和验证步骤](docs/clients.md)

[依赖图](mission.json)让后续操作在输入就绪后开始。[批处理](examples/batch.json)支持嵌套记录和字段筛选。[数值范围示例](examples/range.json)可通过本地服务保存进度。先在本地筛选再分页读取，避免将整个数据集发给模型。

![执行架构](docs/assets/architecture.svg)

[职位搜索](docs/sources.md)区分雇主所在地和应聘者可居住的地区。本次样本没有能确认满足全部条件的职位。系统不会自动投递简历。

## 自行部署与限制

[邀请制试点](docs/gateway.md)最多支持四名用户，每人使用独立的数据库和凭据。请勿共享所有者密钥。目前只有数值范围支持持久化游标，尚未开放公众注册。

[安全](SECURITY.md) · [路线图](ROADMAP.md) · [参与开发](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

如果项目对你有用，欢迎在 GitHub 上点亮星标并分享可复现的使用案例。
