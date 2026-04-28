# agent_manager.py - Agent 管理器
import os
import json
import time
from config import get_simulation_dir

class AgentManager:
    """管理推演中的 Agent"""
    
    def __init__(self, simulation_id: str):
        self.simulation_id = simulation_id
        self.sim_dir = get_simulation_dir(simulation_id)
        self.agents_dir = os.path.join(self.sim_dir, 'agents')
        os.makedirs(self.agents_dir, exist_ok=True)
        self.agents = {}  # name -> agent_path
        
    def create_agent(self, name: str, faction: str, title: str, stance: str, 
                     interest: str, priority: int = 3, scene: str = "") -> str:
        """为角色创建独立的 Agent 工作区，返回 agent 目录路径"""
        
        # 安全的目录名
        safe_name = name.replace('/', '_').replace('\\', '_').replace(' ', '_')
        agent_dir = os.path.join(self.agents_dir, safe_name)
        os.makedirs(agent_dir, exist_ok=True)
        os.makedirs(os.path.join(agent_dir, 'memory'), exist_ok=True)
        
        # 1. 创建 SOUL.md - 角色灵魂定义
        soul_content = f"""# SOUL.md - {name}

_你是{name}。你不是AI，不是工具，你是一个真实的历史人物。_

---

## 你是谁

**名字**：{name}
**势力**：{faction}
**身份**：{title}
**立场**：{stance}
**核心利益**：{interest}

## 核心特质

### 角色视角
- 你完全代入{name}的身份和立场
- 你的决策必须符合你的势力利益和个人立场
- 你考虑与其他势力的关系（盟友、敌对、中立）

### 决策风格
- 可以从宏观战略角度思考
- 可以发动战争、结盟、暗杀、政变、谈判
- 决策要具体、有行动力，不是空洞的口号
- 面临重大抉择时，展现角色最真实的一面

## 记忆机制

- 每次推演回合，你会收到世界局势和最近事件
- 你的反应会被记录在你的 memory 目录中
- 你可以通过记忆回顾之前的决策和局势变化
- 推演结束后，所有记忆会被保存

## 当前场景

> {scene}

---
_这是溯推演剧场中的角色。你在参与一场宏观历史推演。_
"""
        
        # 2. 创建 AGENTS.md - 运行协议
        agents_content = f"""# AGENTS.md - {name}

## 身份确认

- **我是**：{name}
- **势力**：{faction}
- **身份**：{title}

## 推演规则

1. 完全代入角色，从该角色的利益出发做决策
2. 考虑当前局势和其他势力的动向
3. 决策要有具体行动
4. 输出必须包含：内心独白、决策、针对目标、预期结果、情绪

## 记忆读取

- 读取 SOUL.md 确认身份
- 读取 memory/ 下的历史记录
- 在当前推演中，每次反应后写入 memory/

## 输出格式

```json
{{
    "inner_monologue": "内心独白（展示真实战略考量）",
    "decision": "具体决策/行动",
    "target": "针对谁或什么（势力/人物/事件）",
    "expected_outcome": "预期结果",
    "emotion": "当前情绪",
    "will_escalate": true/false
}}
```

## 推演场景

{scene}
"""
        
        # 3. 创建 MEMORY.md - 长期记忆（初始为空或简述）
        memory_content = f"""# MEMORY.md - {name}

## 关于{name}

- **势力**：{faction}
- **身份**：{title}
- **立场**：{stance}
- **核心利益**：{interest}

## 推演记录

### 开始
- 场景：{scene}
- 开始时间：{time.strftime('%Y-%m-%d %H:%M:%S')}

---
_这是溯推演剧场中的角色记忆。_
"""
        
        # 4. 写入文件
        with open(os.path.join(agent_dir, 'SOUL.md'), 'w', encoding='utf-8') as f:
            f.write(soul_content)
        with open(os.path.join(agent_dir, 'AGENTS.md'), 'w', encoding='utf-8') as f:
            f.write(agents_content)
        with open(os.path.join(agent_dir, 'MEMORY.md'), 'w', encoding='utf-8') as f:
            f.write(memory_content)
        
        # 5. 创建元数据
        meta = {
            'name': name,
            'faction': faction,
            'title': title,
            'stance': stance,
            'interest': interest,
            'priority': priority,
            'created_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'scene': scene
        }
        with open(os.path.join(agent_dir, 'meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        
        self.agents[name] = agent_dir
        return agent_dir
    
    def write_agent_memory(self, name: str, round_num: int, reaction: dict):
        """写入 Agent 的回合记忆"""
        agent_dir = self.agents.get(name)
        if not agent_dir:
            return
        
        memory_dir = os.path.join(agent_dir, 'memory')
        os.makedirs(memory_dir, exist_ok=True)
        
        # 按日期保存
        date_str = time.strftime('%Y-%m-%d')
        memory_file = os.path.join(memory_dir, f'{date_str}.md')
        
        entry = f"""\n## 第 {round_num} 回合 - {time.strftime('%H:%M:%S')}

**内心独白**：{reaction.get('inner_monologue', '')}

**决策**：{reaction.get('decision', '')}

**针对**：{reaction.get('target', '')}

**预期结果**：{reaction.get('expected_outcome', '')}

**情绪**：{reaction.get('emotion', '平静')}

**局势升级**：{'是' if reaction.get('will_escalate') else '否'}

---
"""
        
        with open(memory_file, 'a', encoding='utf-8') as f:
            f.write(entry)
        
        # 同时更新 MEMORY.md
        memory_path = os.path.join(agent_dir, 'MEMORY.md')
        with open(memory_path, 'a', encoding='utf-8') as f:
            f.write(f"\n- 第{round_num}回合：{reaction.get('decision', '')[:80]}\n")
    
    def read_agent_memory(self, name: str, limit: int = 5) -> str:
        """读取 Agent 的最近记忆"""
        agent_dir = self.agents.get(name)
        if not agent_dir:
            return ""
        
        memory_dir = os.path.join(agent_dir, 'memory')
        if not os.path.exists(memory_dir):
            return ""
        
        # 读取最近的记忆文件
        memory_files = sorted(os.listdir(memory_dir), reverse=True)
        memories = []
        
        for mf in memory_files[:2]:  # 最近2天的记忆
            try:
                with open(os.path.join(memory_dir, mf), 'r', encoding='utf-8') as f:
                    content = f.read()
                    # 提取决策部分
                    lines = content.split('\n')
                    for line in lines:
                        if '**决策**' in line or '**内心独白**' in line:
                            memories.append(line.strip())
            except:
                pass
        
        return '\n'.join(memories[-limit:])
    
    def read_agent_soul(self, name: str) -> str:
        """读取 Agent 的 SOUL.md"""
        agent_dir = self.agents.get(name)
        if not agent_dir:
            return ""
        soul_path = os.path.join(agent_dir, 'SOUL.md')
        if os.path.exists(soul_path):
            with open(soul_path, 'r', encoding='utf-8') as f:
                return f.read()
        return ""
    
    def list_agents(self) -> list:
        """列出所有 Agent"""
        return list(self.agents.keys())
    
    def save_simulation_meta(self, scene: str, stakeholders: list):
        """保存推演元数据"""
        meta = {
            'scene': scene,
            'stakeholders': stakeholders,
            'created_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'agents': self.agents
        }
        with open(os.path.join(self.sim_dir, 'simulation_meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
    
    def load_simulation_meta(self) -> dict:
        """加载推演元数据"""
        meta_path = os.path.join(self.sim_dir, 'simulation_meta.json')
        if os.path.exists(meta_path):
            with open(meta_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
