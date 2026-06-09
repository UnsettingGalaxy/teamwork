TODO：实验与可汇报数据
本文件说明两件事：

可以做什么实验。
每个实验能得到什么可汇报数据。
1）Persona 核心复现实验
目标：得到 cohesion / separation 指标。
命令：

py scripts/personatester_repro.py --runs 5 --output outputs/personatester_results.json
产出文件：

outputs/personatester_results.json
可汇报数据：

persona 数量
平均 cohesion
最高/最低 cohesion persona
最相似/最不相似 persona 对
2）可视化图表实验
目标：生成答辩可展示图。
命令：

py scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_heatmap.svg --chart heatmap
py scripts/personatester_viz.py --input outputs/personatester_results.json --output outputs/persona_cohesion.svg --chart cohesion
产出文件：

outputs/persona_heatmap.svg
outputs/persona_cohesion.svg
可汇报数据：

热力图中的 persona 相似关系
柱状图中的 persona 稳定性排名
3）自动摘要实验
目标：自动生成可直接放入报告的文字总结。
命令：

py scripts/results_summary.py --input outputs/personatester_results.json --output outputs/results_summary.md
产出文件：

outputs/results_summary.md
可汇报数据：

cohesion 排名
most similar / most different persona pairs
4）URL GUI 基线实验（不使用 LLM）
目标：验证规则系统能独立探索网页。
命令：

py scripts/url_gui_tester.py --url https://example.com --browser --llm-policy off --output outputs/url_off.json
产出文件：

outputs/url_off.json
可汇报数据：

num_elements_found
step_count
clicks / inputs 数量
5）URL GUI + LLM 实验（fallback）
目标：验证 LLM 辅助策略效果。
命令：

python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-backend deepseek --llm-policy fallback --max-llm-calls 2 --output outputs/url_fallback.json
产出文件：

outputs/url_fallback.json
可汇报数据：

llm_policy
llm_calls
llm_used
llm_suggested 示例
6）LLM 策略对比实验（off / fallback / always）
目标：说明为什么推荐 fallback。
命令：

python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-policy off --output outputs/url_off.json
python3 scripts/url_gui_tester.py --url https://example.com --browser --llm-backend deepseek --llm-policy fallback --max-llm-calls 2 --output outputs/url_fallback.json
py scripts/url_gui_tester.py --url https://example.com --browser --llm-backend deepseek --llm-policy always --max-llm-calls 10 --output outputs/url_always.json

outputs/url_off.json
outputs/url_fallback.json
outputs/url_always.json
可汇报数据：

三组动作数、步数对比
三组 LLM 调用次数对比
三组运行时长对比（手动记录）
7）登录页专项实验
目标：验证账号密码输入与登录后页面跳转。
命令：

py scripts/url_gui_tester.py --url https://www.saucedemo.com --browser --llm-policy fallback --output outputs/url_login.json
产出文件：

outputs/url_login.json
可汇报数据：

用户名/密码输入框识别情况
登录前后页面元素变化
登录前后轨迹变化
8）轨迹回放实验
目标：展示结果可复现。
命令：

py scripts/url_gui_tester.py --replay outputs/url_fallback.json --replay-persona B --replay-delay 1 --output outputs/replay_b.json
产出文件：

outputs/replay_b.json
可汇报数据：

step_count
executed 成功率
常见失败步骤与错误信息
9）随机 URL 泛化实验
目标：验证跨站点适应能力。
命令：

py scripts/url_gui_tester.py --random-url --seed 42 --browser --llm-policy off --output outputs/url_random_42.json
py scripts/url_gui_tester.py --random-url --seed 7 --browser --llm-policy off --output outputs/url_random_7.json
产出文件：

outputs/url_random_42.json
outputs/url_random_7.json
可汇报数据：

不同网站元素数量分布
不同网站步数分布
offline fallback 触发频率
最少可交付“汇报四件套”
outputs/personatester_results.json
outputs/persona_heatmap.svg + outputs/persona_cohesion.svg
outputs/url_fallback.json
outputs/replay_b.json
报告填空模板
personas = ___
avg cohesion = ___
best persona = ___
worst persona = ___
most different pair = ___
url elements found = ___
total steps = ___
clicks / inputs = ___ / ___
llm policy = ___
llm calls = ___
replay success rate = ___ / ___