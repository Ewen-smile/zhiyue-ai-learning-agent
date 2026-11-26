# 知跃 AI｜个性化学习与智能辅导平台

> 从学习目标出发，将个性化路径规划、Agent 智能辅导、动态测评和学习决策串联为可运行、可验证的学习闭环。

**项目定位：** C 端 AI 产品设计与开发实践 · 单用户本地 MVP（v1.7.3）

**个人职责：** 独立完成需求分析、产品规划、Figma 原型、PRD、AI 方案设计、系统开发及效果评测。

## 01｜产品背景

通用 AI 对话工具能够解答学习问题，但学习者仍需自行拆解目标、组织知识、判断掌握程度并决定下一步行动。知跃 AI 将这些分散任务整合到一个学习空间，利用真实学习状态为辅导和下一步行动提供依据。

产品价值：降低学习规划成本，提供适配当前知识点的互动辅导，通过测验发现薄弱点，并在用户确认后执行学习调整。以上为产品设计目标，尚无真实用户学习成效实验。

## 02｜产品演示

| 演示视频 | 展示内容 |
| --- | --- |
| [01 · 个性化学习与 Agent 辅导（MP4）](assets/videos/01_知跃AI_个性化学习与Agent辅导.mp4) | 学习目标、路径规划、课程学习、多轮辅导与工具调用 |
| [02 · 智能测评与学习闭环（MP4）](assets/videos/02_知跃AI_智能测评与学习闭环.mp4) | 动态出题、评分诊断、Agent 决策、成长档案 |

### 个性化学习首页

![个性化学习首页](assets/screenshots/02_个性化学习首页.png)

### Agent 智能辅导

![Agent 智能辅导](assets/screenshots/04_Agent智能辅导.png)

### AI 评分与薄弱点诊断

![AI 评分与诊断](assets/screenshots/08_AI评分与诊断.png)

### Agent 学习决策与成长档案

![Agent 学习决策](assets/screenshots/09_Agent学习决策.png)

![成长档案](assets/screenshots/10_成长档案.png)

[查看全部截图](assets/screenshots/)

## 03｜核心功能与学习闭环

| 核心功能 | 产品设计与实现 |
| --- | --- |
| 个性化学习路径 | 根据学习主题、基础、目标及关注问题生成 4–6 个知识模块；可结合近期提问重新规划 |
| Agent 智能辅导 | 读取当前课程、学习档案，结合近期会话进行解释、举例、纠错和追问 |
| 智能测验 | 针对当前知识模块动态生成单选题和简答题；单选程序判分（40 分），简答模型评分（60 分） |
| 学习反馈 | 记录真实成绩、反馈与薄弱点，避免虚构学习数据 |
| 学习决策 | Agent 读取最新测验及学习档案，提出继续或复习建议；用户确认后由后端执行 |
| 成长档案 | 保存学习记录、测验成绩、笔记与复习任务，支持后续个性化学习 |

```mermaid
flowchart TD
    A[设置学习目标] --> B[AI 生成学习路径]
    B --> C[Agent 互动辅导]
    C --> D[动态测验与混合评分]
    D --> E[薄弱点诊断]
    E --> F[Agent 读取真实记录并建议下一步]
    F --> G{用户确认}
    G -->|接受| H{继续或复习}
    G -->|拒绝| I[维持当前学习状态]
    H -->|继续| J[进入下一模块]
    H -->|复习| K[创建复习任务]
    J --> L[更新成长档案]
    K --> L
    L --> C
    I --> C
```

## 04｜AI 方案与技术架构

**技术栈：** Python · FastAPI · OpenAI Agents SDK · OpenAI-compatible API · SQLite · Pydantic · HTML/CSS/JavaScript

- **结构化模型调用：** 用于学习路径生成、动态出题和语义评分，结合 Pydantic 与业务规则校验输出。
- **辅导 Agent：** 使用 `get_lesson_content`、`get_learning_profile`、`save_learning_note` 等 Function Tools，读取真实课程、档案，并按用户明确要求保存笔记。
- **决策 Agent：** 调用 `get_latest_quiz_result` 和 `get_learning_profile`，基于真实成绩和薄弱点生成建议；应用层校验动作与业务规则一致性，用户确认后执行。
- **可靠性设计：** 测验 ID 校验、重复提交保护、未连接模型或请求失败时明确提示；不使用预设答案或虚构成绩冒充真实模型结果。

```mermaid
flowchart LR
    U[浏览器交互] --> A[FastAPI 业务接口]
    A --> M[结构化模型调用]
    A --> T[辅导 Agent]
    A --> P[学习决策 Agent]
    T --> F[Function Tools]
    P --> F
    A --> D[(SQLite)]
    F --> D
    M --> S[OpenAI 兼容模型接口]
    T --> S
    P --> S
```

当前辅导 Agent 和学习决策 Agent 由应用层在不同业务阶段调用，不属于自主协作的 Multi-Agent 系统；课程内容来自模型生成并持久化的学习模块，尚未接入外部 RAG 知识库。

## 05｜AI 效果评测

2026-11-25 第二轮真实模型评测覆盖 **6 大能力维度、30 项用例**。当前 `app.py`、`agent.py`、`db.py` 的 SHA-256 与该报告一致。

| 能力维度 | 自动判定通过 | 待人工确认 |
| --- | ---: | ---: |
| 学习路径生成 | 0 | 5 |
| 交互式智能辅导 | 0 | 5 |
| Agent 工具调用 | 5 | 0 |
| 简答题语义评分 | 5 | 0 |
| 薄弱点诊断 | 2 | 3 |
| 学习计划动态调整 | 5 | 0 |
| **合计** | **17** | **13** |

- 30 项均已执行，无失败或阻塞记录；17 项满足自动断言，剩余 13 项经 AI 辅助语义评审建议通过，尚待人工确认。
- 10 项离线功能回归测试在本地通过，覆盖路径、测验、成绩记录及用户确认等业务逻辑。
- 评测采用独立路径、固定课程与固定答卷，部分评分、诊断、决策检查复用同一答卷；不是 30 名独立用户，也不等同于 30 次独立模型请求。

**指标边界：** 自动断言通过不等于回答准确率或实际学习效果；人工复核完成前不公布 30/30 综合通过率。测试方法见 [tests/README.md](tests/README.md)。

## 06｜本地运行

推荐 Python 3.12。需具备支持 Chat Completions 与工具调用的模型接口及 API Key。

```bash
git clone https://github.com/Ewen-smile/zhiyue-ai-learning-agent.git
cd zhiyue-ai-learning-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

在终端设置环境变量（`.env.example` 仅为示例，不会自动加载）：

```bash
export OPENAI_API_KEY="你的 API Key"
export OPENAI_MODEL="实际可用的模型名称"
# 第三方兼容服务须设置自己的接口地址：
# export OPENAI_BASE_URL="https://你的服务地址/v1"
export ZHIYUE_LLM_ADAPTER="agents_sdk"
python app.py
```

访问 [http://127.0.0.1:8000](http://127.0.0.1:8000)，健康检查 `/api/health`。Mac 用户也可在已激活虚拟环境中运行 `./start_mac.command`。未连接模型时仍可查看本地状态，但无法真实生成路径、出题及评分。请勿将 API 密钥、学习数据库提交到 GitHub。

## 07｜后续迭代

- 多 Agent 协作：进一步探索规划、辅导、测评和复习任务的自主协调。
- RAG 专业知识库：引入可信学习资料和引用溯源。
- 长期学习记忆与间隔复习：完善跨阶段个性化和复习效果验证。
- 扩充评测：建立更大规模的人工标注数据，检验辅导准确性、评分一致性和真实学习成效。

以上为后续规划，不计入当前已实现成果。本项目为独立求职作品集 MVP，未实现多用户鉴权、权限隔离和生产级部署。
