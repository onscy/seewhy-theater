# See Why Theater v4.5 / 推演剧场 v4.5

<p align="center">
  <img src="https://img.shields.io/badge/version-4.5-blue?style=flat-square" alt="version">
  <img src="https://img.shields.io/badge/python-3.9+-green?style=flat-square" alt="python">
  <img src="https://img.shields.io/badge/license-MIT-yellow?style=flat-square" alt="license">
</p>

<p align="center">
  <b>中文</b> | <a href="#english">English</a>
</p>

---

## 🎭 项目简介

**See Why Theater** 是一个多 Agent 对话链式推演引擎，用于模拟复杂的多方博弈场景。它能够让多个 AI Agent 像真人一样依次发言、私下结盟、执行秘密行动，并实时生成动态推演图。

### 适用场景

- 📜 **历史推演** — 鸿门宴、三国演义、战国纵横等
- 🏛️ **政治博弈** — 国际局势、选举策略、政策博弈
- 💼 **商业竞争** — 市场竞争、并购谈判、供应链博弈
- 🎮 **游戏设计** — RPG 剧情推演、策略游戏 AI 测试
- 📚 **教育培训** — 情景模拟、案例教学、决策训练

---

## ✨ 核心特性

### 1. 对话链式推演 ⭐
- Agent **依次发言**，后面的能看到前面的完整发言
- 真正的对话流，而非批处理独立决策

### 2. 私有信息 / 秘密行动 🔒
- 暗杀、密信、卧底等秘密行动
- 只有指定 Agent 能看到的私有信息

### 3. 联盟协商 🤝
- 公开或秘密结盟
- 目标 Agent 可选择接受或拒绝
- 联盟关系实时显示在推演图中

### 4. 动态目标调整 🔄
- Agent 可实时调整立场
- 推演图动态反映势力变化

### 5. 推演图剧场 🗺️
- 每步一张推演图，记录局势演变
- 支持翻页、播放动画、缩放
- 节点颜色 = 情绪，节点形状 = 角色类型

### 6. 多语言支持 🌐
- 一键切换中英文界面
- 所有文本支持国际化

### 7. GIF 导出 🎬
- 一键导出推演过程动画

---

## 🚀 快速开始

### 环境要求

- Python 3.9+
- OpenAI API Key 或 Kimi API Key

### 安装

```bash
# 克隆仓库
git clone https://github.com/seewhy/theater.git
cd theater

# 安装依赖
pip install -r requirements.txt
```

### 配置 LLM

项目默认使用 Kimi API。配置方式：

**方式一：OpenClaw 配置（推荐）**
```bash
# 如果你已安装 OpenClaw，会自动读取 ~/.openclaw/openclaw.json
```

**方式二：环境变量**
```bash
export KIMI_API_KEY="your-api-key"
```

**方式三：修改代码**
编辑 `config.py` 中的 `load_llm_config()` 函数。

### 启动

```bash
python app.py
```

访问 http://localhost:7865

---

## 📖 使用指南

### 1. 输入场景

在"场景描述"中输入你想推演的事件：

```
鸿门宴上，项羽宴请刘邦。范增主张趁机杀掉刘邦，
项伯因与刘邦有旧交而暗中保护，张良为刘邦出谋划策...
```

### 2. 解析场景

点击"🔍 解析场景 & 推断势力"，AI 会自动识别：
- 核心利益相关方
- 各方立场和核心利益
- 势力分组

### 3. 调整角色

- 移除不需要的角色
- 添加自定义角色
- 调整优先级（P1-P5）

### 4. 开始推演

点击"🎬 确认并开始推演"，观察：
- 💬 **对话流**：Agent 依次发言
- 🤝 **联盟**：私下结盟请求
- 🔒 **秘密**：秘密行动记录
- 🗺️ **推演图**：势力关系变化

### 5. 导出结果

- 生成叙事报告、正式报告、时间线等
- 导出推演图为 GIF 动画

---

## 🏗️ 项目结构

```
theater/
├── app.py                  # Flask 主应用
├── config.py               # 配置管理
├── llm.py                  # LLM 接口
├── scene_analyzer.py       # 场景分析
├── agent_manager.py        # Agent 管理
├── engine.py               # 推演引擎核心
├── simulations/            # 推演记录
│   └── sim_YYYYMMDD_HHMMSS_场景/
│       ├── agents/         # 各角色数据
│       ├── diagrams/       # 推演图快照
│       ├── history.json    # 历史记录
│       ├── narrative.md    # 叙事文本
│       └── state.json      # 状态数据
├── requirements.txt
└── README.md
```

---

## 🎨 界面预览

### 主界面
- 左侧：场景输入 & 角色选择
- 右侧：推演图 + 对话流 + 联盟管理

### 推演图
- 节点颜色 = Agent 情绪（愤怒/冷静/坚定等）
- 节点形状 = 角色类型（圆形=领袖，菱形=谋士，平行四边形=武将）
- 实线 = 公开联盟，虚线 = 秘密联盟，红线 = 敌对

---

## 🔧 高级配置

### 自定义 Agent 灵魂

在 `simulations/sim_xxx/agents/角色名/` 下创建：

```markdown
# SOUL.md
你是 {角色名}，{势力} · {身份}。

## 性格
- 冷静谨慎，善于权衡利弊
- 对盟友忠诚，对敌人无情

## 目标
维护家族利益，扩大势力范围

## 行事风格
先观察再行动，不轻易表态
```

### 调整推演参数

编辑 `engine.py`：
- `timeout_sec`：LLM 响应超时时间
- `temperature`：Agent 决策随机性

---

## 📊 版本对比

| 特性 | v3.x | v4.0 | v4.5 |
|------|------|------|------|
| Agent 本质 | Prompt 面具 | 独立工作区 | 独立工作区 + 对话链 |
| 信息传播 | 全员相同摘要 | 全员相同摘要 | 依次可见前面发言 |
| 秘密行动 | ❌ | ❌ | ✅ |
| 联盟协商 | ❌ | ❌ | ✅ |
| 动态立场 | ❌ | ❌ | ✅ |
| 推演图 | 静态 | 静态 | 动态 + 动画 |
| 多语言 | ❌ | ❌ | ✅ |
| GIF 导出 | ❌ | ❌ | ✅ |

---

## 🤝 贡献

欢迎提交 Issue 和 PR！

### 待办事项
- [ ] 支持更多 LLM 提供商（OpenAI、Claude、Gemini）
- [ ] 推演结果导出为视频
- [ ] 3D 推演图可视化
- [ ] 多人协作推演
- [ ] 历史推演数据库

---

## 📜 许可证

MIT License

---

<h2 id="english">🇺🇸 English Version</h2>

### Overview

**See Why Theater** is a multi-agent chain dialogue simulation engine for complex multi-party game scenarios. Multiple AI agents take turns speaking, forming secret alliances, executing covert actions, and generating dynamic strategy maps in real-time.

### Key Features

- **Chain Dialogue**: Agents speak sequentially, later agents see all previous speech
- **Secret Actions**: Covert operations only visible to specific agents
- **Alliance System**: Public or secret alliance requests with accept/reject mechanics
- **Dynamic Stances**: Agents can adjust their positions in real-time
- **Strategy Map Theater**: Step-by-step visualization of power dynamics
- **Bilingual Support**: One-click switch between Chinese and English

### Quick Start

```bash
git clone https://github.com/seewhy/theater.git
cd theater
pip install -r requirements.txt
python app.py
```

Open http://localhost:7865

---

<p align="center">
  Made with 💫 by SeeWhy
</p>
