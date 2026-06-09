下面给你一份**12 页 PPT 逐页内容 + 每页讲什么**的版本。  
我按“你可以直接照着做 PPT，也可以直接照着讲”的标准来写，尽量让导师提问时你也有话可答。

---

# 第 1 页 标题页

## PPT 内容
- 题目：PersonaTester 论文复现与 URL GUI 自动测试
- 课程名称
- 姓名、学号
- 指导老师
- 日期

## 你讲什么
- 先用一句话介绍项目：
  - “本项目是对论文 *Towards Automated Crowdsourced Testing via Personified-LLM* 的轻量级复现与扩展，实现了 persona 驱动的自动化 GUI 测试、行为分析和可视化展示。”
- 强调这是一个**可运行的课程项目版本**，不是完整工业系统。

---

# 第 2 页 研究背景与问题定义

## PPT 内容
- 软件测试成本高
- GUI 测试复杂、人工测试效率低
- 用户行为差异大，传统随机测试难以模拟真实测试者
- 本项目关注的问题：
  - 如何用 persona 表示不同测试者行为？
  - 如何让测试过程更接近真实用户？
  - 如何量化不同 persona 的差异？

## 你讲什么
- 先说明为什么要做这个项目：
  - 现代软件界面复杂，测试需要更智能的方法
  - 单纯随机点击不能很好反映真实用户行为
- 引出核心思想：
  - “我们希望把不同类型的测试者抽象成 persona，然后让测试行为受到 persona 驱动。”

---

# 第 3 页 相关论文与项目目标

## PPT 内容
- 原论文：*Towards Automated Crowdsourced Testing via Personified-LLM*
- 原论文核心思想：
  - 用人格化测试者模拟众包测试行为
  - 借助 LLM 生成更丰富的测试轨迹
- 本项目目标：
  - 复现核心思想
  - 做成可运行、可展示、可分析的版本
  - 支持网页 GUI 测试、轨迹回放、统计和可视化

## 你讲什么
- 说明你们不是简单“抄论文”，而是做了适配：
  - 论文是 Android + 多模态场景
  - 我们做的是轻量 Web/URL GUI 版本
- 强调保留了论文最关键的思想：
  - persona
  - 轨迹生成
  - 差异性分析

---

# 第 4 页 系统总体架构

## PPT 内容
建议画一张流程图，包含 4 层：

1. 输入层
   - URL / 任务
   - persona
   - LLM 配置
2. 测试执行层
   - 页面解析
   - 元素识别
   - 动作选择
   - 浏览器执行
3. 分析层
   - 轨迹记录
   - cohesion
   - separation
4. 展示层
   - JSON 输出
   - Markdown 总结
   - 热力图 / 柱状图
   - 回放

## 你讲什么
- 先从整体上讲系统如何工作：
  - 输入测试目标后，系统会自动解析页面
  - 根据 persona 决定动作
  - 执行并记录轨迹
  - 最后输出统计结果和图表
- 强调模块化设计的好处：
  - 易调试
  - 易扩展
  - 易演示

---

# 第 5 页 Persona 设计

## PPT 内容
表格展示 9 个 persona

| Persona | Mindset | Strategy | Habit |
|---|---|---|---|
| A | sequential_and_coherent | click_oriented | valid_and_short |
| B | sequential_and_coherent | click_oriented | valid_and_long |
| C | sequential_and_coherent | click_oriented | invalid |
| D | sequential_and_coherent | core_function_focused | valid_and_short |
| E | sequential_and_coherent | core_function_focused | valid_and_long |
| F | sequential_and_coherent | core_function_focused | invalid |
| G | sequential_and_coherent | input_oriented | valid_and_short |
| H | sequential_and_coherent | input_oriented | valid_and_long |
| I | sequential_and_coherent | input_oriented | invalid |

## 你讲什么
- 解释三个维度：
  - **mindset**：整体行为方式
  - **strategy**：操作偏好
  - **habit**：输入习惯
- 说明为什么这么设计：
  - 点击型、核心功能型、输入型覆盖了常见测试者风格
  - valid / invalid 则模拟不同输入质量
- 你可以补一句：
  - “这样设计的目的是让不同 persona 在测试行为上产生可观察差异。”

---

# 第 6 页 测试流程与实验设置

## PPT 内容
- 测试任务：`alarm clock management`
- persona 数量：9
- 每个 persona 运行次数：5
- 支持模式：
  - HTML 解析模式
  - 浏览器模式
- 支持策略：
  - LLM off
  - fallback
  - first
  - always
- 支持后端：
  - stub
  - DeepSeek
  - Qwen
  - OpenAI

## 你讲什么
- 说明实验怎么跑：
  1. 输入任务或 URL
  2. 识别页面交互元素
  3. 根据 persona 决定下一步动作
  4. 记录轨迹
  5. 重复运行多次
  6. 最后统计结果
- 强调为什么每个 persona 跑 5 次：
  - “在课程项目规模下，这是一个兼顾演示和可复现性的折中。”

---

# 第 7 页 核心算法：动作选择与 LLM 协作

## PPT 内容
- 规则优先
- 规则无法判断时才调用 LLM
- 支持最大 LLM 调用次数限制
- LLM 策略对比：
  - off
  - fallback
  - first
  - always

## 你讲什么
- 重点解释：
  - 不是每一步都调用 LLM
- 原因：
  - 成本高
  - 速度慢
  - 很多页面操作用规则就能处理
- fallback 策略最推荐：
  - 先规则，后 LLM
  - 更适合课程展示和实际工程

---

# 第 8 页 评价指标

## PPT 内容
- Cohesion
  - 同一 persona 多次运行的一致性
- Separation
  - 不同 persona 之间的差异性
- Pairwise similarity
  - persona 两两相似度

## 你讲什么
- 解释这两个核心指标：
  - **cohesion 高**：说明同类 persona 行为稳定
  - **separation 高**：说明不同 persona 之间区分明显
- 你可以强调：
  - “如果 persona 设计有效，那么我们应该看到同一 persona 很稳定，不同 persona 之间差别较大。”

---

# 第 9 页 实验结果总览

## PPT 内容
放一个结果总结表，建议写成这样：

- 最高 cohesion：`H = 0.9950`
- 最低 cohesion：`B = 0.9603`
- 平均 cohesion：`0.9798`
- 最相似 pair：`E-H = 0.9912`
- 最不同 pair：`A-G = 0.8822`
- 平均 separation：`0.9357`

## 你讲什么
- 先给出总结果：
  - “整体来看，persona 的一致性很高，区分度也不错。”
- 再解释几个现象：
  - `H` 最高，说明输入型 persona 在长文本合法输入下很稳定
  - `B` 最低，说明某些点击型 persona 的行为波动略大
  - `A-G` 最不同，说明点击型和输入型之间差异明显
- 结论：
  - persona 设计确实带来了可观察的行为分化

---

# 第 10 页 可视化结果展示

## PPT 内容
放两张图：
- `persona_heatmap.svg`
- `persona_cohesion.svg`

## 你讲什么
- 热力图作用：
  - 看不同 persona 的两两相似度
  - 谁更接近，谁差异更大，一眼能看出来
- 柱状图作用：
  - 看每个 persona 内部稳定性
  - 适合比较不同 persona 的一致性
- 你可以总结：
  - “可视化让结果不仅可统计，而且可解释、可展示。”

---

# 第 11 页 项目亮点、局限性与改进方向

## PPT 内容
### 亮点
- 复现了论文核心思想
- 支持 persona 驱动测试
- 支持浏览器自动执行
- 支持 LLM fallback
- 支持回放与可视化

### 局限性
- 没有完整 Android 真机/模拟器流程
- 样本规模较小
- 没有直接验证 bug 发现率
- 结果主要是行为层面的分析

### 改进方向
- 扩展到移动端
- 增加更多 persona
- 增加更多任务
- 做对照实验
- 加入 bug 覆盖率、效率等指标

## 你讲什么
- 这页要主动讲缺点，不然导师会问得更细
- 你可以这样说：
  - “我们这个版本是课程项目级复现，重点是验证方法思想，而不是替代完整工业系统。”
- 再讲未来工作：
  - “如果继续做，我会优先扩展到移动端和更大规模实验。”

---

# 第 12 页 总结与 Q&A

## PPT 内容
- 本项目实现了 persona 驱动的自动化 GUI 测试原型
- 验证了 persona 在行为上具有一致性和区分性
- 规则 + LLM fallback 是较合理的工程方案
- 支持轨迹回放、统计分析和可视化展示
- Q&A

## 你讲什么
- 最后总结成一句话：
  - “这个项目证明了 persona 驱动测试在课程项目规模下是可实现、可分析、可展示的。”
- 然后礼貌过渡到提问：
  - “我的汇报就到这里，欢迎老师和同学提问。”

---

# 建议你额外准备的 3 个备用页

如果导师问得很细，建议你在 PPT 后面附 3 张备用页：

### 备用页 1
- 9 个 persona 的完整表格

### 备用页 2
- 指标定义公式或解释
  - cohesion 怎么理解
  - separation 怎么理解

### 备用页 3
- 一个实际轨迹示例
  - persona
  - 动作序列
  - 输出结果

---

# 你可以直接照着讲的简版串词

如果你需要，我也可以帮你把这 12 页再整理成**“逐页演讲稿”**，就是每一页你上台该说的完整中文口语版。  
你如果要，我下一条可以直接给你输出：

**“12 页 PPT 的逐页讲稿版”**。