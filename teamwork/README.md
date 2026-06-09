# PersonaTester 论文复现与 URL GUI 自动测试

本项目是对论文 **Towards Automated Crowdsourced Testing via Personified-LLM** 的轻量级复现与扩展实现。它把不同测试者行为抽象为多种 `persona`，然后自动生成 GUI 测试轨迹、比较不同 persona 的行为差异，并支持对真实网页进行 URL 级 GUI 探索、LLM 辅助决策和轨迹回放。

一句话概括：**这是一个 persona 驱动的自动化 GUI 测试原型，可以离线复现实验，也可以用 Playwright + LLM 探索真实网页。**

> 说明：本仓库实现的是论文思想的可运行课程项目版本，并非完整 Android + OCR + MLLM 系统。完整系统中的 Android 真机/模拟器、多模态 GUI 识别、OCR 和复杂 prompt 流水线在这里被轻量 Python 脚本替代，方便本地快速验证和展示。

## 这个项目能干嘛

### 1. 复现 PersonaTester 的核心思想

项目会构建 9 种代表性测试者 persona，每种 persona 有不同的测试偏好，例如：

- 更喜欢点击链接/按钮
- 更关注登录、搜索、提交等核心功能
- 更喜欢输入表单
- 输入合法短文本、合法长文本或非法边界值

然后项目会为这些 persona 生成测试轨迹，并计算：

- `cohesion`：同一 persona 多次运行的行为一致性
- `separation`：不同 persona 之间的行为差异
- persona 相似度热力图
- persona 一致性柱状图
- Markdown 结果摘要

### 2. 对真实网页做 GUI 自动探索

`scripts/url_gui_tester.py` 可以对指定 URL 或随机 URL 进行测试：

- 解析 HTML 中的按钮、链接、输入框等交互元素
- 可选使用 Playwright 打开真实浏览器页面
- 为不同 persona 自动选择下一步动作
- 生成结构化 JSON 轨迹
- 支持网络失败时回退到本地离线页面

### 3. 使用 LLM 辅助决策，但不每一步都调用

项目支持接入 LLM，但为了效率，默认不是每一步都问模型。

当前支持的策略：

- `--llm-policy off`
  - 完全不用 LLM，只使用规则和启发式。
- `--llm-policy fallback`
  - 默认推荐。优先用规则决策，规则无法判断时才调用 LLM。
- `--llm-policy first`
  - 只在第一步必要时调用 LLM。
- `--llm-policy always`
  - 每步都倾向调用 LLM，适合做对比实验，但速度慢、费用高。

还可以用 `--max-llm-calls` 限制每条轨迹最多调用几次 LLM，例如最多 2 次。

### 4. 支持 DeepSeek / Qwen / OpenAI 兼容 API

项目已经支持：

- DeepSeek：`--llm-backend deepseek`
- Qwen / DashScope：`--llm-backend qwen`
- OpenAI：`--llm-backend openai`
- Stub / Mock：`--llm-backend stub` 或不配置 API Key 时用于离线演示

推荐课程展示时使用 `fallback` 策略，既能展示 LLM 参与，又不会每一步都消耗 API。

### 5. 支持轨迹回放

生成测试结果后，可以选择某个 persona，把它的操作轨迹重新回放到浏览器里，适合做汇报演示：

```bash
python3 scripts/url_gui_tester.py --replay outputs/url_test_results.json --replay-persona B --output outputs/replay_b.json
```

## 项目结构

```text
.
├─ README.md
├─ .env
├─ .gitignore
├─ data/
│  └─ offline_sample.html
├─ docs/
│  └─ README.md
├─ scripts/
│  ├─ personatester_repro.py
│  ├─ personatester_viz.py
│  ├─ results_summary.py
│  └─ url_gui_tester.py
└─ url_viz.py
```

主要文件说明：

- `scripts/personatester_repro.py`
  - 核心论文复现脚本
  - 构建 persona，生成测试轨迹，计算 cohesion / separation

- `scripts/personatester_viz.py`
  - 生成 SVG 可视化图表
  - 支持 persona 相似度热力图和 cohesion 柱状图

- `scripts/results_summary.py`
  - 从实验 JSON 生成 Markdown 摘要报告

- `scripts/url_gui_tester.py`
  - URL GUI 自动测试主脚本
  - 支持 HTML 模式、Playwright 浏览器模式、LLM 辅助决策和轨迹回放

- `data/offline_sample.html`
  - 离线兜底页面
  - 网络访问失败时自动回退到该页面

- `outputs/`
  - 运行结果目录
  - 默认不作为源码的一部分提交；如需演示，可按需重新生成核心结果文件

## 环境要求

基础要求：

- Python 3.10+
- macOS / Linux / Windows 均可
- 核心复现实验只依赖 Python 标准库

URL 测试推荐依赖：

```bash
pip install requests playwright openai
python3 -m playwright install chromium
```

说明：

- `requests` 用于网页 HTML 抓取
- `playwright` 用于真实浏览器自动化
- `openai` SDK 用于调用 DeepSeek / Qwen / OpenAI 这类 OpenAI-compatible API

如果只跑核心复现，不接 LLM、不打开浏览器，可以不装这些依赖。

## 配置 `.env`

项目根目录有 `.env` 文件。脚本会自动读取它，不需要把 API Key 写进 shell 配置。

### 使用 DeepSeek

在 `.env` 中填写：

```bash
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
```

默认使用：

```bash
PERSONA_LLM_MODEL=deepseek-chat
PERSONA_LLM_BASE_URL=https://api.deepseek.com
```

这两个不写也可以，脚本会自动使用 DeepSeek 默认值。

### 使用 Qwen / DashScope

```bash
DASHSCOPE_API_KEY=你的DashScope_API_Key
# 或者
QWEN_API_KEY=你的Qwen_API_Key
```

默认模型是：

```bash
PERSONA_LLM_MODEL=qwen-plus
```

### 使用 OpenAI

```bash
OPENAI_API_KEY=你的OpenAI_API_Key
PERSONA_LLM_MODEL=gpt-4o-mini
```

注意：`.env` 已经加入 `.gitignore`，不要把真实 API Key 提交到仓库。

## 快速开始

### 1. 跑核心复现实验

```bash
python3 scripts/personatester_repro.py --runs 5 --output outputs/personatester_results.json
```

生成结果：

- `outputs/personatester_results.json`

### 2. 生成图表

生成 persona 相似度热力图：

```bash
python3 scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_heatmap.svg --chart heatmap
```

生成 persona cohesion 柱状图：

```bash
python3 scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_cohesion.svg --chart cohesion
```

### 3. 生成 Markdown 摘要

```bash
python3 scripts/results_summary.py --input outputs/personatester_results.json --output outputs/results_summary.md
```

### 4. 跑 URL GUI 测试，不用 LLM

```bash
python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-policy off --output outputs/url_test_results.json
```

### 5. 跑 URL GUI 测试，使用 DeepSeek 辅助

先在 `.env` 里填好：

```bash
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
```

然后运行：

```bash
python3 scripts/url_gui_tester.py \
  --url https://example.com \
  --browser \
  --llm-backend deepseek \
  --llm-policy fallback \
  --max-llm-calls 2 \
  --output outputs/url_test_results.json
```

推荐使用 `fallback`，因为它会优先走规则，只有规则拿不准时才调用 DeepSeek。

### 6. 随机 URL 测试

```bash
python3 scripts/url_gui_tester.py --random-url --browser --llm-policy off --output outputs/url_test_results.json
```

使用 DeepSeek：

```bash
python3 scripts/url_gui_tester.py --random-url --browser --llm-backend deepseek --llm-policy fallback --max-llm-calls 2 --output outputs/url_test_results.json
```

### 7. 只运行某个 persona

例如只运行 persona `B`：

```bash
python3 scripts/url_gui_tester.py --url https://example.com --browser --persona B --output outputs/url_test_results.json
```

### 8. 控制最大探索步数

```bash
python3 scripts/url_gui_tester.py --url https://example.com --browser --max-steps 5 --output outputs/url_test_results.json
```

### 9. 回放某个人格的轨迹

```bash
python3 scripts/url_gui_tester.py --replay outputs/url_test_results.json --replay-persona B --output outputs/replay_b.json
```

带延迟回放，方便观察：

```bash
python3 scripts/url_gui_tester.py --replay outputs/url_test_results.json --replay-persona B --replay-delay 1 --output outputs/replay_b.json
```

## 常用命令合集

从零开始完整跑一遍：

```bash
python3 scripts/personatester_repro.py --runs 5 --output outputs/personatester_results.json
python3 scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_heatmap.svg --chart heatmap
python3 scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_cohesion.svg --chart cohesion
python3 scripts/results_summary.py --input outputs/personatester_results.json --output outputs/results_summary.md
python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-policy off --output outputs/url_test_results.json
```

使用 DeepSeek 的推荐命令：

```bash
python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-backend deepseek --llm-policy fallback --max-llm-calls 2 --output outputs/url_test_results.json
```

回放结果：

```bash
python3 scripts/url_gui_tester.py --replay outputs/url_test_results.json --replay-persona B --output outputs/replay_b.json
```

## URL 测试参数说明

`scripts/url_gui_tester.py` 常用参数：

- `--url`
  - 指定要测试的网页 URL

- `--random-url`
  - 从内置 URL 列表中随机选择一个测试目标

- `--seed`
  - 随机 URL 的种子，方便复现实验

- `--browser`
  - 使用 Playwright 打开真实浏览器执行测试

- `--persona`
  - 只运行指定 persona，例如 `A`、`B`、`C`

- `--runs`
  - 每个 persona 运行几条轨迹

- `--max-steps`
  - 每条浏览器轨迹最多探索几步

- `--llm-backend`
  - LLM 后端，可选 `stub`、`deepseek`、`qwen`、`openai`

- `--llm-policy`
  - LLM 调用策略，可选 `off`、`fallback`、`first`、`always`

- `--max-llm-calls`
  - 每条轨迹最多调用几次 LLM

- `--output`
  - 输出 JSON 文件路径

- `--replay`
  - 指定已有结果 JSON，进入回放模式

- `--replay-persona`
  - 指定要回放的 persona code

- `--replay-delay`
  - 回放时每一步之间等待几秒

- `--replay-headless`
  - 使用无头模式回放

## 输出文件说明

`outputs/` 用来放实验结果和演示产物。默认建议只保留核心示例：

- `outputs/personatester_results.json`
- `outputs/persona_heatmap.svg`
- `outputs/persona_cohesion.svg`
- `outputs/results_summary.md`
- `outputs/url_test_results.json`
- `outputs/replay_b.json`

如果需要重新生成，可用前面的命令随时再跑一遍。

## 推荐展示方式

如果要做课程汇报或论文展示，建议展示这些内容：

1. `outputs/results_summary.md`
   - 说明核心实验跑通了，有统计结果。

2. `outputs/persona_heatmap.svg`
   - 展示不同 persona 之间行为差异。

3. `outputs/persona_cohesion.svg`
   - 展示不同 persona 的行为稳定性。

4. `outputs/url_test_results.json`
   - 展示真实网页测试中的结构化轨迹。

5. 浏览器回放
   - 用 `--replay` 展示某个 persona 的具体操作路径。

## 结果解读模板

可以直接按下面模板写实验分析：

```text
本实验构建了 9 种 persona，并为每种 persona 生成多条 GUI 测试轨迹。通过比较动作序列相似度，实验计算了 persona 内部一致性 cohesion 和 persona 间分离度 separation。

结果显示，不同 persona 在点击、输入和核心功能探索方面表现出不同倾向。输入型 persona 更倾向于操作文本框和表单控件，点击型 persona 更倾向于访问链接和按钮，核心功能型 persona 更关注搜索、登录、提交等主要任务入口。

在 URL 测试中，系统能够自动识别页面上的可交互元素，并根据 persona 策略选择下一步动作。当启用 DeepSeek 且采用 fallback 策略时，系统优先使用规则进行快速决策，仅在规则无法判断时调用 LLM，从而在保持一定智能性的同时降低调用成本。
```

## 与原论文的差异

本项目是论文思想的课程项目级复现，主要差异包括：

未实现：

- Android 真机/模拟器自动化
- GUI OCR / Widget 识别
- 多模态大模型理解截图
- 完整众包测试平台
- 真实 crash 收集和 bug 去重

已实现：

- persona 三维建模
- persona 条件化轨迹生成
- 轨迹相似度、一致性和分离度计算
- URL 网页 GUI 测试
- Playwright 浏览器自动化
- DeepSeek / Qwen / OpenAI 兼容 LLM 接入
- 高效 LLM 调用策略
- 轨迹回放

## 常见问题

### 1. 不想用 LLM 可以跑吗？

可以。使用：

```bash
python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-policy off --output outputs/url_test_results.json
```

### 2. DeepSeek 报 API Key 缺失怎么办？

检查 `.env` 是否包含：

```bash
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
```

并确认命令里使用了：

```bash
--llm-backend deepseek
```

### 3. Playwright 没装怎么办？

安装：

```bash
pip install playwright
python3 -m playwright install chromium
```

如果不用 `--browser`，脚本会使用 HTML 解析模式。

### 4. 网络访问失败怎么办？

脚本会自动回退到：

```text
data/offline_sample.html
```

所以即使网络不可用，也可以生成示例轨迹。

### 5. 为什么默认不是每一步都调用 LLM？

因为每一步都调用 LLM 会慢、贵，而且很多简单页面操作用规则就能判断。项目默认推荐：

```bash
--llm-policy fallback --max-llm-calls 2
```

这样只有规则无法确定时才调用 LLM。

## 参考文献

- Shengcheng Yu, Yuchen Ling, Chunrong Fang, Zhenyu Chen, Chunyang Chen
- **Towards Automated Crowdsourced Testing via Personified-LLM**
- arXiv: 2603.24160v2

## 许可

本项目仅供课程论文实现、软件测试课程实验和学习交流使用。使用前请阅读原论文，并遵守相关开源与学术规范。
