> **0.4 开发版** · [安装与迁移](docs/v04.md) · [实验数据](reports/v04/README.md) · [原生技能](skills/parallelmind-native/SKILL.md)
>
> 在当前分支运行 `uv sync --locked` 和 `uv run parallelmind demo --live`，观察两个任务的实时进度。合成数据实验只测量了输入表示的大小，未调用模型。下方发布链接仍指向 0.1 版。

<p align="center"><a href="README.md">English</a>　·　<a href="README.fa.md">فارسی</a>　·　<a href="README.zh-CN.md">简体中文</a></p>

![ParallelMind](docs/parallelmind.svg)

<p align="center">
<a href="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml"><img src="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/alireza-taheriF/ParallelMind/releases/latest"><img src="https://img.shields.io/github/v/release/alireza-taheriF/ParallelMind?color=755ce0" alt="Release"></a>
<a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-3776ab" alt="Python 3.11+"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-1b907c" alt="MIT"></a>
</p>

# 一个任务慢，另外十一个也要等吗？

由你的智能体决定做什么。**ParallelMind 并发执行互不依赖的任务**，每个后续步骤在所需数据就绪时立即启动。本地演示无需 API 密钥或模型账号。

> **同一组 12 个计时任务**，单并发耗时 **1.78 秒**，最多 8 路并发耗时 **0.36 秒**。这是一次本地演示的实测结果。查看[终端记录](reports/live.txt)，或按下面的步骤复现。

## 在终端里看并发执行

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Git，然后执行以下四条命令。

```sh
git clone -b v0.4/universal-execution-engine https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo
```

观察 active 后面的任务编号。并发演示运行到 0.20 秒时，已有 4 个任务完成，另有 8 个正在执行。

```text
8 slots 0.20s active ['2', '3', '4', '5', '6', '7', '8', '9'] completed 4
8 slots 0.36s active [] completed 12
```

## 接入你的智能体

| 接入方式 | 能力 |
|---|---|
| [MCP](docs/integration.md) | 通过 stdio 提供 13 个工具，支持提交任务图、查询进度、分页读取和取消。已用官方 Python 客户端测试。 |
| [完整版技能](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind.zip) · [轻量版](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind-lite.zip) | 完整版含 Python 运行时，轻量版仅含指令。参阅 ChatGPT、Codex、Claude Code 和 Gemini CLI 的[接入指南](docs/integration.md)。 |
| [命令行](skills/parallelmind/references/tasks.md) · [HTTP](docs/integration.md) | 在本地执行 JSON 任务，或使用带令牌认证的本机 HTTP 服务。 |

如果 MCP 客户端支持以下配置，请将路径替换为本地项目的绝对路径。先调用 `parallelmind_capabilities`。各平台的技能安装流程及 ChatGPT Dot 兼容性尚未实测。

```json
{
  "mcpServers": {
    "parallelmind": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/ParallelMind", "run", "parallelmind", "mcp"]
    }
  }
}
```

## 创建第一张任务图

将以下代码保存为项目根目录下的 `example.py`，运行 `uv run python example.py`。读取文件和计算任务可同时启动，最后一步检查两者是否都成功返回。

```mermaid
flowchart LR
  A[README.md] --> B[document]
  C[500000] --> D[cpu]
  B --> E[count = 2]
  D --> E
```

```python
import asyncio
from parallelmind import Engine, Mission, Task

async def main():
    engine = Engine(files={"paper": "README.md"})
    tasks = [Task(id="words", type="document", input={"file": "paper"}),
             Task(id="calc", type="cpu", input={"n": 500000}),
             Task(id="done", type="count", deps=["words", "calc"], equals={"count": 2})]
    run = engine.create(Mission(tasks=tasks))
    print(await run.run())

if __name__ == "__main__":
    asyncio.run(main())
```

## 试试实际工作流

- [本地示例](examples/demos.py)包括对 1,000 份文档进行字数统计、分析 CSV 和 Excel 文件、在本地测试站点操作四个隔离的浏览器表单，以及恢复中断的任务。[查看运行记录](reports/final-demos.txt)
- [职位搜索](examples/jobs/discover.py)根据[自定义关键词](examples/jobs/profile.json)查询两个公开的 Greenhouse 招聘页面，去重后导出 JSON、CSV 和 XLSX。使用前请阅读网站条款，并自行确认远程工作条件和职位状态。程序不会投递简历。

```sh
uv run playwright install chromium
uv run python examples/demos.py
uv run python examples/jobs/discover.py
```

## 什么时候并发更快？

每个任务等待 1 毫秒后返回自己的序号。下表是 Linux x86-64、Python 3.12.14 环境下三次实验的耗时中位数。对于等待时间相同的任务，固定并发最早完成整批工作。流式处理让调用方更早拿到第一条结果。

| 模式 | 1,000 个任务 | 10,000 个任务 |
|---|---:|---:|
| 串行 | 1.2767 s | 13.5031 s |
| 固定并发（16 路） | **0.1240 s** | **1.3175 s** |
| 自适应并发 | 0.1969 s | 1.5678 s |
| 自适应并发与流式处理 | 0.1964 s | 1.7975 s |

在 1,000 个任务的实验中，流式处理将调用方拿到首条结果的时间从 **196.48 毫秒缩短到 7.01 毫秒**。这些数据来自本地计时器，真实网站的延迟和限流策略会影响结果。[全部 72 次实验](reports/raw.jsonl) · [图表与缓存结果](reports/results.md) · [实验方法](docs/evaluation.md)

## 运行原理

```mermaid
flowchart TD
  A[SDK · CLI · MCP · HTTP] --> B[Engine]
  B --> C[Graph validation]
  C --> D[Priority queue]
  D --> E[Async I/O · Playwright]
  D --> F[Threads · Processes]
  E --> G[Output validation]
  F --> G
  G --> H[(SQLite)]
  G --> I[Results]
  G -->|Ready dependencies| D
```

**本项目处于实验阶段，适合单用户使用。** 请在启动时配置可信文件和网址的别名，避免在任务里写入密钥。重启后只能恢复部分数值结果，其他读取可能重复。取消任务后，工作线程或进程可能继续完成当前操作。浏览器演示使用受控站点。Windows 和 Apple Silicon 尚未验证。[架构与安全](docs/architecture.md)

<details>
<summary>运行测试并复现基准实验</summary>

```sh
uv run parallelmind doctor
uv run parallelmind plan mission.json
uv run parallelmind run mission.json
uv run parallelmind status
uv run pytest -q
uv run parallelmind benchmark --tasks 1000
uv run python -m parallelmind.bench > reports/raw.jsonl
uv run python benchmarks/report.py
```

</details>

---

**你想并发执行哪些任务？** 欢迎[分享使用场景](https://github.com/alireza-taheriF/ParallelMind/issues/new)，附上任务数量、性能瓶颈和复现步骤。请先移除私人数据。[MIT 许可](LICENSE) · [更新日志](CHANGELOG.md)
