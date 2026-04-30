# engine.py - 对话链式推演引擎 v5
"""
核心升级：
1. 对话链式推演 —— Agent 依次发言，后面的能看到前面的完整发言
2. 私有信息 —— 秘密行动只有指定 Agent 知道
3. 联盟协商 —— Agent 可以私下结盟
4. 动态目标 —— Agent 可以实时调整立场
5. 推演图快照 —— 每步保存一张图
"""

import json
import time
import os
import re
from typing import List, Dict, Optional
from config import get_simulation_dir
from agent_manager import AgentManager
from llm import call_llm_with_timeout

_LOG_DEBUG = True

def _log(msg: str):
    timestamp = time.strftime('%H:%M:%S')
    log_line = f"[{timestamp}] [Engine] {msg}"
    if _LOG_DEBUG:
        print(log_line, flush=True)
    # 同时写入日志文件
    try:
        log_dir = os.path.dirname(os.path.abspath(__file__))
        log_file = os.path.join(log_dir, 'engine.log')
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(log_line + '\n')
    except:
        pass


# ==================== 数据模型 ====================

class DialogueTurn:
    """一次发言/行动记录"""
    def __init__(self, round_num: int, step: int, speaker: str, faction: str,
                 content: str, turn_type: str = 'public',
                 visible_to: Optional[List[str]] = None,
                 target: str = '', emotion: str = '平静',
                 inner_monologue: str = '',
                 will_escalate: bool = False,
                 new_stance: str = ''):
        self.round = round_num
        self.step = step
        self.speaker = speaker
        self.faction = faction
        self.content = content
        self.turn_type = turn_type  # public | secret | alliance_request | alliance_response | whisper
        self.visible_to = visible_to or ['*']  # '*' = 所有人可见
        self.target = target
        self.emotion = emotion
        self.inner_monologue = inner_monologue
        self.will_escalate = will_escalate
        self.new_stance = new_stance
        self.timestamp = time.strftime('%H:%M:%S')
    
    def to_dict(self) -> dict:
        return {
            'round': self.round,
            'step': self.step,
            'speaker': self.speaker,
            'faction': self.faction,
            'content': self.content,
            'turn_type': self.turn_type,
            'visible_to': self.visible_to,
            'target': self.target,
            'emotion': self.emotion,
            'inner_monologue': self.inner_monologue,
            'will_escalate': self.will_escalate,
            'new_stance': self.new_stance,
            'timestamp': self.timestamp
        }


class Alliance:
    """联盟记录"""
    def __init__(self, initiator: str, target: str, alliance_type: str = 'secret',
                 terms: str = '', initiator_faction: str = '', target_faction: str = ''):
        self.id = f"alliance_{int(time.time() * 1000)}_{initiator}_{target}"
        self.initiator = initiator  # Agent name
        self.target = target  # Agent name
        self.initiator_faction = initiator_faction
        self.target_faction = target_faction
        self.alliance_type = alliance_type  # public | secret
        self.terms = terms
        self.status = 'pending'  # pending | accepted | rejected | broken
        self.created_at = time.strftime('%Y-%m-%d %H:%M:%S')
        self.responded_at = ''
    
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'initiator': self.initiator,
            'target': self.target,
            'initiator_faction': self.initiator_faction,
            'target_faction': self.target_faction,
            'alliance_type': self.alliance_type,
            'terms': self.terms,
            'status': self.status,
            'created_at': self.created_at,
            'responded_at': self.responded_at
        }


# ==================== 推演图生成器 ====================

class TheaterDiagram:
    """推演图生成器 —— 每步生成一张势力关系图"""
    
    def __init__(self):
        self.diagrams = []  # [(step, mermaid_code), ...]
    
    def generate(self, step: int, agents: Dict, dialogue_history: List[DialogueTurn],
                 alliances: List[Alliance], round_num: int) -> str:
        """生成第 step 步的 Mermaid 图"""
        
        # 收集活跃Agent
        active_agents = {k: a for k, a in agents.items() if a.status == 'active'}
        
        # 按势力分组
        by_faction = {}
        for key, agent in active_agents.items():
            f = agent.faction
            if f not in by_faction:
                by_faction[f] = []
            by_faction[f].append(agent)
        
        lines = ['graph TD']
        
        # 定义子图（势力）
        for i, (faction, members) in enumerate(by_faction.items()):
            safe_faction = self._safe_id(faction)
            lines.append(f'    subgraph {safe_faction}[{self._escape_label(faction)}]')
            for agent in members:
                # 节点样式：颜色根据情绪
                emotion_color = self._emotion_color(agent.last_emotion if hasattr(agent, 'last_emotion') else '平静')
                left_shape, right_shape = self._stance_shape(agent.stance)
                safe_name = self._safe_id(agent.name)
                
                # 检查是否有新立场
                stance_label = agent.stance
                if hasattr(agent, 'new_stance') and agent.new_stance and agent.new_stance != agent.stance:
                    stance_label = f"{agent.stance}→{agent.new_stance}"
                
                # 节点标签：限制长度，避免渲染问题
                label = self._escape_label(f"{agent.name}<br/>{stance_label}")
                lines.append(f'        {safe_name}{left_shape}{label}{right_shape}')
                lines.append(f'        style {safe_name} fill:{emotion_color},stroke:#fff,stroke-width:2px')
            lines.append(f'    end')
        
        # 添加联盟连线
        link_style_idx = 0
        for alliance in alliances:
            if alliance.status == 'accepted':
                safe_i = self._safe_id(alliance.initiator)
                safe_t = self._safe_id(alliance.target)
                line_style = '-.-' if alliance.alliance_type == 'secret' else '---'
                color = '#a78bfa' if alliance.alliance_type == 'secret' else '#34d399'
                lines.append(f'    {safe_i} {line_style}|{self._escape_label("联盟")}| {safe_t}')
                lines.append(f'    linkStyle {link_style_idx} stroke:{color},stroke-width:2px')
                link_style_idx += 1
        
        # 添加最近的行动连线（本回合）
        recent_turns = [t for t in dialogue_history if t.round == round_num]
        for turn in recent_turns:
            if turn.target and turn.turn_type == 'public':
                safe_s = self._safe_id(turn.speaker)
                safe_t = self._safe_id(turn.target)
                if safe_t in [self._safe_id(a.name) for a in active_agents.values()]:
                    lines.append(f'    {safe_s} -->|{self._escape_label("行动")}| {safe_t}')
        
        # 添加敌对关系
        faction_list = list(by_faction.keys())
        for i in range(len(faction_list)):
            for j in range(i + 1, len(faction_list)):
                f1, f2 = faction_list[i], faction_list[j]
                has_hostile = False
                for turn in recent_turns:
                    if turn.will_escalate and turn.turn_type == 'public':
                        if turn.faction == f1:
                            has_hostile = True
                            break
                if has_hostile:
                    safe_f1 = self._safe_id(f1)
                    safe_f2 = self._safe_id(f2)
                    lines.append(f'    {safe_f1} -.->|{self._escape_label("敌对")}| {safe_f2}')
        
        code = '\n'.join(lines)
        self.diagrams.append((step, code))
        return code
    
    def _safe_id(self, text: str) -> str:
        """生成安全的 Mermaid ID"""
        if not text:
            return 'node'
        # 移除或替换特殊字符
        safe = text.replace(' ', '_').replace('·', '_').replace('/', '_').replace("'", '').replace('"', '').replace('(', '').replace(')', '').replace('\n', '_').replace('\r', '_')
        safe = re.sub(r'[^\w\u4e00-\u9fff]', '_', safe)
        # 限制长度
        if len(safe) > 30:
            safe = safe[:30]
        # 确保不以数字开头（Mermaid ID 不能以数字开头）
        if safe and safe[0].isdigit():
            safe = 'n' + safe
        return safe or 'node'
    
    def _escape_label(self, text: str) -> str:
        """转义 Mermaid 标签中的特殊字符，返回引号包裹的安全标签"""
        if not text:
            return '""'
        # 处理 HTML 标签 - 转换为 Mermaid 支持的换行
        text = text.replace('<br/>', '\n').replace('<br>', '\n')
        # 转义双引号
        text = text.replace('"', '#quot;')
        # 如果包含特殊字符，用引号包裹
        if '\n' in text or ']' in text or '(' in text or ')' in text or ',' in text or ':' in text or ';' in text:
            return '"' + text + '"'
        return text
    
    def _emotion_color(self, emotion: str) -> str:
        colors = {
            '愤怒': '#dc2626', '激动': '#ea580c', '焦虑': '#ca8a04',
            '坚定': '#16a34a', '冷静': '#0891b2', '悲伤': '#7c3aed',
            '犹豫': '#6b7280', '兴奋': '#db2777', '恐惧': '#991b1b',
            '平静': '#374151', '自信': '#059669'
        }
        return colors.get(emotion, '#374151')
    
    def _stance_shape(self, stance: str) -> tuple:
        # 返回 (left_bracket, right_bracket)
        if '领袖' in stance or '主导' in stance:
            return ('((', '))')  # 圆形
        elif '谋士' in stance or '策划' in stance:
            return ('{{', '}}')  # 菱形
        elif '执行' in stance or '武将' in stance:
            return ('[/', '/]')  # 平行四边形
        else:
            return ('[', ']')  # 方形
    
    def save_diagrams(self, sim_dir: str):
        """保存所有推演图"""
        diagrams_dir = os.path.join(sim_dir, 'diagrams')
        os.makedirs(diagrams_dir, exist_ok=True)
        
        for i, (step, code) in enumerate(self.diagrams):
            filepath = os.path.join(diagrams_dir, f'diagram_step_{step:03d}.mmd')
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(code)
        
        # 保存索引
        index = [{'step': s, 'file': f'diagram_step_{s:03d}.mmd'} for s, _ in self.diagrams]
        with open(os.path.join(diagrams_dir, 'index.json'), 'w', encoding='utf-8') as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
    
    def generate_gif_script(self, sim_dir: str) -> str:
        """生成 GIF 制作脚本"""
        diagrams_dir = os.path.join(sim_dir, 'diagrams')
        script = f"""#!/bin/bash
# 推演图 GIF 生成脚本
# 需要安装: npm install -g @mermaid-js/mermaid-cli
# 以及: pip install imageio

DIAGRAMS_DIR="{diagrams_dir}"
OUTPUT="{os.path.join(sim_dir, 'theater_animation.gif')}"

echo "正在生成推演图 PNG..."
for mmd in $DIAGRAMS_DIR/*.mmd; do
    basename=$(basename $mmd .mmd)
    mmdc -i $mmd -o $DIAGRAMS_DIR/$basename.png -b transparent -w 1200
    echo "  ✓ $basename.png"
done

echo "正在合成 GIF..."
python3 -c "
import imageio
import os
import glob

frames = []
files = sorted(glob.glob('{diagrams_dir}/*.png'))
for f in files:
    frames.append(imageio.imread(f))

if frames:
    imageio.mimsave('{os.path.join(sim_dir, 'theater_animation.gif')}', frames, duration=2.0)
    print(f'GIF 已保存: {len(frames)} 帧')
"

echo "完成! GIF: $OUTPUT"
"""
        script_path = os.path.join(sim_dir, 'generate_gif.sh')
        with open(script_path, 'w', encoding='utf-8') as f:
            f.write(script)
        return script_path


# ==================== Agent ====================

class TheaterAgent:
    """剧场 Agent —— 支持对话链、秘密行动、联盟"""
    
    def __init__(self, name: str, faction: str, title: str, stance: str,
                 interest: str, priority: int, layer: str, agent_dir: str,
                 manager: AgentManager):
        self.name = name
        self.faction = faction
        self.title = title
        self.stance = stance
        self.interest = interest
        self.priority = priority
        self.layer = layer
        self.agent_dir = agent_dir
        self.manager = manager
        self.status = 'active'
        self.last_reaction = {}
        self.last_emotion = '平静'
        self.new_stance = ''
        self.secret_memory = []  # 私有记忆
        
    def system_prompt(self) -> str:
        """系统提示词"""
        soul = self.manager.read_agent_soul(self.name)
        if not soul:
            soul = f"""你是{self.name}（{self.faction}·{self.title}）。
立场：{self.stance}
核心利益：{self.interest}

你正在参与一场宏观历史推演。请严格扮演此角色。"""
        
        return f"""{soul}

【推演规则】
1. 你必须完全代入角色，从该角色的利益出发做决策
2. 本轮中，你可以：
   - **公开发言** —— 所有角色都能看到你说的话
   - **秘密行动** —— 只有指定角色知道（如暗杀、密信、卧底）
   - **发起联盟** —— 向另一个角色私下提出结盟
   - **响应联盟** —— 同意或拒绝别人的结盟请求
3. 如果局势变化对你不利，你可以调整立场（new_stance）
4. 你会看到本轮中前面所有角色的公开发言
5. 你只能看到你被允许看到的秘密信息

【输出格式 —— 必须严格使用以下 JSON】
{{
    "inner_monologue": "内心独白（展示真实战略考量，不公开）",
    "public_speech": "你公开说的话（其他角色会看到）",
    "public_action": "你公开采取的行动",
    "secret_action": {{
        "type": "none | whisper | alliance_request | alliance_response | secret_move",
        "target": "目标角色名（如果是秘密行动）",
        "content": "秘密内容"
    }},
    "alliance_request": {{
        "target": "想结盟的角色",
        "terms": "结盟条款",
        "alliance_type": "public | secret"
    }},
    "alliance_response": {{
        "alliance_id": "响应哪个联盟请求",
        "decision": "accept | reject",
        "reason": "接受/拒绝的理由"
    }},
    "new_stance": "如果立场有变化，写新立场；否则留空",
    "emotion": "当前情绪",
    "will_escalate": true/false
}}

注意：
- 如果不需要秘密行动，secret_action.type 设为 "none"
- 如果不需要结盟，alliance_request 和 alliance_response 可以留空或省略
- 你的公开发言应该像角色在对话中真实说话一样，不是冷冰冰的决策陈述
"""
    
    def build_context(self, scene: str, world_state: str, 
                      dialogue_chain: List[DialogueTurn],
                      pending_alliances: List[Alliance],
                      my_alliances: List[Alliance]) -> str:
        """构建该 Agent 的上下文"""
        
        # 1. 公共对话历史（所有公开发言）
        public_dialogue = []
        for turn in dialogue_chain:
            if turn.turn_type == 'public':
                public_dialogue.append(
                    f"[{turn.faction}·{turn.speaker}] ({turn.emotion}): {turn.content}"
                )
            elif turn.turn_type in ['secret', 'whisper', 'alliance_request']:
                # 只有可见的人才看到
                if self.name in turn.visible_to or '*' in turn.visible_to:
                    public_dialogue.append(
                        f"[秘密] [{turn.faction}·{turn.speaker}] → {turn.target}: {turn.content}"
                    )
        
        # 2. 待响应的联盟请求
        pending = []
        for a in pending_alliances:
            if a.target == self.name and a.status == 'pending':
                pending.append(
                    f"  - {a.initiator}（{a.initiator_faction}）请求{a.alliance_type}联盟\n"
                    f"    条款: {a.terms}"
                )
        
        # 3. 我当前的联盟关系
        my_als = []
        for a in my_alliances:
            if a.status == 'accepted':
                other = a.initiator if a.target == self.name else a.target
                my_als.append(f"  - 与 {other} 的{a.alliance_type}联盟")
        
        # 4. 我的私有记忆
        my_memory = '\n'.join(self.secret_memory[-5:]) if self.secret_memory else "（无）"
        
        context = f"""【推演场景】
{scene}

【当前世界局势】
{world_state}

{"="*50}
【本轮对话链】（按发言顺序）
{"="*50}
{chr(10).join(public_dialogue) if public_dialogue else "（本轮尚未有人发言）"}

{"="*50}
【待你响应的联盟请求】
{"="*50}
{chr(10).join(pending) if pending else "（无）"}

{"="*50}
【你当前的联盟】
{"="*50}
{chr(10).join(my_als) if my_als else "（无）"}

{"="*50}
【你的秘密记忆】（只有你知道）
{"="*50}
{my_memory}

{"="*50}
【你的回合】
你是 {self.name}（{self.faction}·{self.title}），轮到你发言了。
请你做出公开发言，并决定是否需要秘密行动或结盟。
"""
        return context
    
    def think_and_speak(self, scene: str, world_state: str,
                        dialogue_chain: List[DialogueTurn],
                        pending_alliances: List[Alliance],
                        my_alliances: List[Alliance]) -> tuple:
        """Agent 思考并发言"""
        _log(f"[Agent] {self.name}({self.faction}) 的回合")
        
        context = self.build_context(scene, world_state, dialogue_chain, 
                                      pending_alliances, my_alliances)
        
        _log(f"[Agent] {self.name} 调用 LLM，system_prompt_len={len(self.system_prompt())}, context_len={len(context)}")
        
        success, raw, is_timeout = call_llm_with_timeout(
            self.system_prompt(), context, temperature=0.88, timeout_sec=90
        )
        
        _log(f"[Agent] {self.name} LLM 返回: success={success}, is_timeout={is_timeout}, raw_len={len(raw) if raw else 0}")
        
        if not success:
            _log(f"[Agent] {self.name} 失败: {raw[:200]}")
            return (False, {'error': raw}, is_timeout)
        
        # 解析 JSON
        reaction = self._parse_reaction(raw)
        reaction['raw_response'] = raw[:500]  # 保存原始响应用于调试
        
        self.last_reaction = reaction
        self.last_emotion = reaction.get('emotion', '平静')
        
        # 如果立场变化，记录
        new_stance = reaction.get('new_stance', '')
        if new_stance and new_stance != self.stance:
            self.new_stance = new_stance
            _log(f"[Agent] {self.name} 立场变化: {self.stance} → {new_stance}")
        
        return (True, reaction, False)
    
    def _parse_reaction(self, raw: str) -> dict:
        """解析 LLM 响应"""
        reaction = {
            'inner_monologue': '',
            'public_speech': '',
            'public_action': '',
            'secret_action': {'type': 'none', 'target': '', 'content': ''},
            'alliance_request': None,
            'alliance_response': None,
            'new_stance': '',
            'emotion': '平静',
            'will_escalate': False
        }
        
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group())
                reaction.update(parsed)
            except json.JSONDecodeError:
                reaction['inner_monologue'] = raw[:300]
        else:
            # 尝试提取公开发言
            lines = raw.split('\n')
            speech_lines = []
            for line in lines:
                if line.strip() and not line.startswith('【') and not line.startswith('Note'):
                    speech_lines.append(line.strip())
            if speech_lines:
                reaction['public_speech'] = '\n'.join(speech_lines[:3])
                reaction['public_action'] = speech_lines[0] if speech_lines else ''
            reaction['inner_monologue'] = raw[:200]
        
        return reaction


# ==================== 推演引擎 ====================

class TheaterEngine:
    """对话链式推演引擎"""
    
    def __init__(self, simulation_id: str, scene: str, stakeholders: list):
        self.simulation_id = simulation_id
        self.scene = scene
        self.sim_dir = get_simulation_dir(simulation_id)
        self.manager = AgentManager(simulation_id)
        self.agents = {}  # key -> TheaterAgent
        self.round = 0
        self.step = 0  # 全局步数
        self.dialogue_history = []  # [DialogueTurn, ...]
        self.alliances = []  # [Alliance, ...]
        self.diagram_generator = TheaterDiagram()
        
        _log(f"[Engine] 创建对话链引擎，场景: {scene[:50]}")
        
        # 创建 Agent
        for s in stakeholders:
            name = s.get('name', '未知')
            faction = s.get('faction', '未知')
            
            agent_dir = self.manager.create_agent(
                name=name, faction=faction, title=s.get('title', ''),
                stance=s.get('stance', '中立'), interest=s.get('interest', '自保'),
                priority=s.get('reaction_priority', 3), scene=scene
            )
            
            key = f"{faction}_{name}"
            self.agents[key] = TheaterAgent(
                name=name, faction=faction, title=s.get('title', ''),
                stance=s.get('stance', '中立'), interest=s.get('interest', '自保'),
                priority=s.get('reaction_priority', 3), layer=s.get('layer', 'core'),
                agent_dir=agent_dir, manager=self.manager
            )
            _log(f"[Engine] 创建 Agent: {key}")
        
        self.manager.save_simulation_meta(scene, stakeholders)
        self._save_state()
        _log(f"[Engine] 引擎创建完成，共 {len(self.agents)} 个 Agent")
    
    def add_agent(self, agent_data: dict):
        """在推演过程中动态添加新Agent"""
        name = agent_data.get('name', '未知')
        faction = agent_data.get('faction', '未知')
        
        agent_dir = self.manager.create_agent(
            name=name, faction=faction, title=agent_data.get('title', ''),
            stance=agent_data.get('stance', '中立'), interest=agent_data.get('interest', '自保'),
            priority=agent_data.get('reaction_priority', 3), scene=self.scene
        )
        
        key = f"{faction}_{name}"
        self.agents[key] = TheaterAgent(
            name=name, faction=faction, title=agent_data.get('title', ''),
            stance=agent_data.get('stance', '中立'), interest=agent_data.get('interest', '自保'),
            priority=agent_data.get('reaction_priority', 3), layer=agent_data.get('layer', 'dynamic'),
            agent_dir=agent_dir, manager=self.manager
        )
        
        _log(f"[Engine] 动态添加 Agent: {key}，当前共 {len(self.agents)} 个 Agent")
        self._save_state()
        return key
    
    def _build_world_state(self) -> str:
        """构建世界状态"""
        lines = [f"核心事件：{self.scene}", f"当前推演阶段：第 {self.round} 回合", 
                 f"全局步数：{self.step}", '', '各方势力状态：']
        for key, agent in self.agents.items():
            status = '活跃' if agent.status == 'active' else '退场'
            stance = agent.new_stance if agent.new_stance else agent.stance
            lines.append(f"  [{status}] {agent.faction} · {agent.name}（{stance}）")
        
        # 添加联盟信息
        active_alliances = [a for a in self.alliances if a.status == 'accepted']
        if active_alliances:
            lines.append('\n当前联盟：')
            for a in active_alliances:
                lines.append(f"  {'秘密' if a.alliance_type == 'secret' else '公开'}联盟: "
                           f"{a.initiator}({a.initiator_faction}) ↔ "
                           f"{a.target}({a.target_faction})")
        
        return '\n'.join(lines)
    
    def _emit(self, event_type: str, data: dict):
        return json.dumps({'type': event_type, 'data': data, 'timestamp': time.time()})
    
    def _save_state(self):
        """保存推演状态"""
        state = {
            'scene': self.scene,
            'round': self.round,
            'step': self.step,
            'dialogue_history': [t.to_dict() for t in self.dialogue_history],
            'alliances': [a.to_dict() for a in self.alliances],
            'agents': {k: {'name': a.name, 'faction': a.faction, 'stance': a.stance,
                          'new_stance': a.new_stance, 'status': a.status,
                          'emotion': a.last_emotion}
                      for k, a in self.agents.items()},
            'updated_at': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        with open(os.path.join(self.sim_dir, 'state.json'), 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    
    def _generate_narrative(self) -> str:
        """生成基础叙事文本（原始格式）"""
        lines = [f'# {self.scene}', '', '## 推演过程', '']
        
        current_round = 0
        for turn in self.dialogue_history:
            if turn.round != current_round:
                current_round = turn.round
                lines.append(f"\n### 第 {current_round} 回合\n")
            
            if turn.turn_type == 'public':
                prefix = f"**{turn.faction} · {turn.speaker}**"
                if turn.new_stance:
                    prefix += f" [{turn.new_stance}]"
                lines.append(f"> {prefix} ({turn.emotion}): {turn.content}")
                if turn.inner_monologue:
                    lines.append(f">   *内心: {turn.inner_monologue[:100]}...*")
            elif turn.turn_type in ['secret', 'whisper']:
                lines.append(f"> **[秘密]** {turn.faction}·{turn.speaker} → {turn.target}: {turn.content}")
            elif turn.turn_type == 'alliance_request':
                lines.append(f"> **[联盟请求]** {turn.faction}·{turn.speaker} → {turn.target}: {turn.content}")
            elif turn.turn_type == 'alliance_response':
                lines.append(f"> **[联盟响应]** {turn.faction}·{turn.speaker}: {turn.content}")
        
        # 添加联盟总结
        if self.alliances:
            lines.append('\n## 联盟记录\n')
            for a in self.alliances:
                status_icon = {'pending': '⏳', 'accepted': '✅', 'rejected': '❌', 'broken': '💔'}
                icon = status_icon.get(a.status, '?')
                lines.append(f"- {icon} {a.initiator} ↔ {a.target} "
                           f"({'秘密' if a.alliance_type == 'secret' else '公开'}联盟, {a.status})")
        
        return '\n'.join(lines)
    
    def generate_report(self, report_type: str = 'narrative') -> str:
        """生成指定类型的推演报告"""
        
        # 收集所有素材
        scene = self.scene
        rounds_data = []
        current_round = 0
        round_summaries = []
        
        for turn in self.dialogue_history:
            if turn.round != current_round:
                current_round = turn.round
                round_summaries.append({
                    'round': current_round,
                    'public_turns': [],
                    'secret_turns': [],
                    'alliances': [],
                    'stance_changes': []
                })
            
            rs = round_summaries[-1]
            if turn.turn_type == 'public':
                rs['public_turns'].append({
                    'speaker': turn.speaker,
                    'faction': turn.faction,
                    'content': turn.content,
                    'emotion': turn.emotion,
                    'will_escalate': turn.will_escalate,
                    'new_stance': turn.new_stance
                })
            elif turn.turn_type in ['secret', 'whisper']:
                rs['secret_turns'].append({
                    'speaker': turn.speaker,
                    'target': turn.target,
                    'content': turn.content
                })
            elif turn.turn_type == 'alliance_request':
                rs['alliances'].append({
                    'type': 'request',
                    'initiator': turn.speaker,
                    'target': turn.target,
                    'content': turn.content
                })
            elif turn.turn_type == 'alliance_response':
                rs['alliances'].append({
                    'type': 'response',
                    'responder': turn.speaker,
                    'target': turn.target,
                    'content': turn.content
                })
        
        # 收集立场变化
        stance_changes = []
        for key, agent in self.agents.items():
            if agent.new_stance and agent.new_stance != agent.stance:
                stance_changes.append({
                    'name': agent.name,
                    'faction': agent.faction,
                    'from': agent.stance,
                    'to': agent.new_stance
                })
        
        # 收集联盟
        active_alliances = [a for a in self.alliances if a.status == 'accepted']
        pending_alliances = [a for a in self.alliances if a.status == 'pending']
        rejected_alliances = [a for a in self.alliances if a.status == 'rejected']
        
        # 构建素材文本
        material_lines = [f"推演场景：{scene}", f"总回合数：{self.round}", f"总步数：{self.step}", '']
        
        for rs in round_summaries:
            material_lines.append(f"=== 第 {rs['round']} 回合 ===")
            if rs['public_turns']:
                material_lines.append("公开发言：")
                for t in rs['public_turns']:
                    escalate = " [升级局势]" if t['will_escalate'] else ""
                    stance = f" [{t['new_stance']}]" if t['new_stance'] else ""
                    material_lines.append(f"  [{t['faction']}·{t['speaker']}]{stance}{escalate}: {t['content']}")
            if rs['secret_turns']:
                material_lines.append("秘密行动：")
                for t in rs['secret_turns']:
                    material_lines.append(f"  {t['speaker']} → {t['target']}: {t['content']}")
            if rs['alliances']:
                material_lines.append("联盟动态：")
                for a in rs['alliances']:
                    if a['type'] == 'request':
                        material_lines.append(f"  {a['initiator']} 请求与 {a['target']} 结盟: {a['content']}")
                    else:
                        material_lines.append(f"  {a['responder']} 响应 {a['target']}: {a['content']}")
            material_lines.append('')
        
        if stance_changes:
            material_lines.append("立场变化：")
            for sc in stance_changes:
                material_lines.append(f"  {sc['name']}({sc['faction']}): {sc['from']} → {sc['to']}")
            material_lines.append('')
        
        if active_alliances:
            material_lines.append("有效联盟：")
            for a in active_alliances:
                material_lines.append(f"  {'秘密' if a.alliance_type == 'secret' else '公开'}: {a.initiator} ↔ {a.target} ({a.terms})")
            material_lines.append('')
        
        material = '\n'.join(material_lines)
        
        # 根据报告类型选择提示词
        prompts = {
            'narrative': {
                'system': '你是一位历史小说作家。请将以下推演素材改写成引人入胜的故事。用生动的对话、心理描写和场景刻画，让读者仿佛置身其中。保持客观，不要评判善恶。1500-2500字。',
                'prefix': '# 📖 推演故事',
                'suffix': ''
            },
            'report': {
                'system': '你是一位战略分析师。请将以下推演素材整理成正式的战略推演报告。包含：事件概述、各方行动梳理、关键转折点、联盟关系、局势评估、后续推演建议。条理清晰，使用小标题。1500-2500字。',
                'prefix': '# 📋 推演报告',
                'suffix': ''
            },
            'brief': {
                'system': '你是一位情报分析师。请将以下推演素材提炼成一页纸的简报。包含：核心事件、关键行动（ bullet points ）、主要变化、潜在风险。每部分不超过5点，每点不超过30字。',
                'prefix': '# 📌 推演简报',
                'suffix': ''
            },
            'timeline': {
                'system': '你是一位历史编年史作者。请将以下推演素材整理成时间线格式。按回合/时间顺序排列，每个事件标注时间、行动者、行动内容、结果。使用表格或列表形式。',
                'prefix': '# ⏱️ 推演时间线',
                'suffix': ''
            },
            'analysis': {
                'system': '你是一位国际关系学者。请对以下推演素材进行深度分析。包含：权力结构分析、各方策略评估、关键决策点评析、联盟动力学、冲突升级路径、最终局势判断。学术但不晦涩，有洞察力。2000-3000字。',
                'prefix': '# 🔍 推演深度分析',
                'suffix': ''
            }
        }
        
        prompt = prompts.get(report_type, prompts['narrative'])
        
        # 调用 LLM 生成报告
        success, report_text, _ = call_llm_with_timeout(
            prompt['system'],
            f"【推演素材】\n\n{material}\n\n请根据以上素材生成报告。",
            temperature=0.85,
            timeout_sec=120
        )
        
        if not success:
            # 如果 LLM 失败，回退到基础格式
            report_text = self._generate_fallback_report(report_type, round_summaries, stance_changes, active_alliances)
        
        # 添加报告头
        header = f"""{prompt['prefix']}

> 推演场景：{scene}
> 总回合：{self.round} | 总步数：{self.step} | Agent数：{len(self.agents)}
> 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}
> 报告类型：{report_type}

---

"""
        
        full_report = header + report_text + '\n\n---\n\n*溯推演剧场 v4.5 生成*'
        
        # 保存报告
        report_file = os.path.join(self.sim_dir, f'report_{report_type}.md')
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(full_report)
        
        _log(f"[Engine] 报告已生成: {report_file}")
        return full_report
    
    def _generate_fallback_report(self, report_type: str, round_summaries: list, 
                                   stance_changes: list, active_alliances: list) -> str:
        """当 LLM 失败时的回退报告"""
        lines = []
        
        if report_type == 'timeline':
            lines.append('| 回合 | 行动者 | 类型 | 内容 |')
            lines.append('|------|--------|------|------|')
            for rs in round_summaries:
                for t in rs['public_turns']:
                    lines.append(f"| {rs['round']} | {t['speaker']} | 公开发言 | {t['content'][:50]}... |")
                for t in rs['secret_turns']:
                    lines.append(f"| {rs['round']} | {t['speaker']} | 秘密行动 | → {t['target']} |")
        
        elif report_type == 'brief':
            lines.append('## 核心事件')
            lines.append(f"- {self.scene}")
            lines.append('')
            lines.append('## 关键行动')
            for rs in round_summaries:
                for t in rs['public_turns']:
                    if t['will_escalate']:
                        lines.append(f"- ⚠️ 第{rs['round']}回合 {t['speaker']}: 升级局势")
            lines.append('')
            lines.append('## 主要变化')
            for sc in stance_changes:
                lines.append(f"- {sc['name']}: {sc['from']} → {sc['to']}")
        
        else:
            # narrative / report / analysis 回退到基础叙事
            for rs in round_summaries:
                lines.append(f"### 第 {rs['round']} 回合")
                for t in rs['public_turns']:
                    lines.append(f"**{t['faction']} · {t['speaker']}**: {t['content']}")
                lines.append('')
        
        return '\n'.join(lines)

    
    def run_round(self):
        """运行一个对话回合"""
        self.round += 1
        _log(f"[Engine] ===== 第 {self.round} 回合开始 =====")
        yield self._emit('round_start', {
            'round': self.round,
            'scene': self.scene,
            'agent_count': len([a for a in self.agents.values() if a.status == 'active'])
        })
        
        world_state = self._build_world_state()
        
        # 按优先级排序确定发言顺序
        sorted_agents = sorted(
            [(k, a) for k, a in self.agents.items() if a.status == 'active'],
            key=lambda x: x[1].priority
        )
        
        # 找出待响应的联盟请求
        pending_alliances = [a for a in self.alliances if a.status == 'pending']
        
        # 每个 Agent 依次发言
        for key, agent in sorted_agents:
            self.step += 1
            
            # 该 Agent 的联盟关系
            my_alliances = [a for a in self.alliances 
                          if (a.initiator == agent.name or a.target == agent.name) 
                          and a.status in ['accepted', 'pending']]
            
            yield self._emit('agent_turn_start', {
                'round': self.round,
                'step': self.step,
                'name': agent.name,
                'faction': agent.faction,
                'stance': agent.stance
            })
            
            # Agent 思考并发言
            success, reaction, is_timeout = agent.think_and_speak(
                self.scene, world_state, self.dialogue_history,
                pending_alliances, my_alliances
            )
            
            if not success:
                yield self._emit('agent_error', {
                    'round': self.round,
                    'step': self.step,
                    'name': agent.name,
                    'error': reaction.get('error', '未知错误'),
                    'is_timeout': is_timeout
                })
                continue
            
            # 1. 记录公开发言
            public_content = reaction.get('public_speech', '') or reaction.get('public_action', '')
            if public_content:
                public_turn = DialogueTurn(
                    round_num=self.round,
                    step=self.step,
                    speaker=agent.name,
                    faction=agent.faction,
                    content=public_content,
                    turn_type='public',
                    target=reaction.get('public_action', '')[:30],
                    emotion=reaction.get('emotion', '平静'),
                    inner_monologue=reaction.get('inner_monologue', '')[:200],
                    will_escalate=reaction.get('will_escalate', False),
                    new_stance=agent.new_stance
                )
                self.dialogue_history.append(public_turn)
                
                yield self._emit('agent_public_speech', {
                    'round': self.round,
                    'step': self.step,
                    'name': agent.name,
                    'faction': agent.faction,
                    'content': public_content,
                    'emotion': reaction.get('emotion', '平静'),
                    'inner_monologue': reaction.get('inner_monologue', '')[:300],
                    'will_escalate': reaction.get('will_escalate', False),
                    'new_stance': agent.new_stance
                })
            
            # 2. 处理秘密行动
            secret = reaction.get('secret_action', {})
            if secret and secret.get('type') != 'none' and secret.get('target'):
                secret_turn = DialogueTurn(
                    round_num=self.round,
                    step=self.step,
                    speaker=agent.name,
                    faction=agent.faction,
                    content=secret.get('content', ''),
                    turn_type=secret.get('type', 'secret'),
                    visible_to=[agent.name, secret.get('target', '')],
                    target=secret.get('target', ''),
                    emotion='秘密'
                )
                self.dialogue_history.append(secret_turn)
                
                # 给目标 Agent 添加私有记忆
                target_key = None
                for k, a in self.agents.items():
                    if a.name == secret.get('target'):
                        target_key = k
                        break
                if target_key:
                    self.agents[target_key].secret_memory.append(
                        f"第{self.round}回合: {agent.name}秘密对我说: {secret.get('content', '')}"
                    )
                
                yield self._emit('agent_secret_action', {
                    'round': self.round,
                    'step': self.step,
                    'name': agent.name,
                    'faction': agent.faction,
                    'action_type': secret.get('type'),
                    'target': secret.get('target'),
                    'content': secret.get('content', '')[:100]  # 前端可能只显示摘要
                })
            
            # 3. 处理联盟请求
            alliance_req = reaction.get('alliance_request')
            if alliance_req and alliance_req.get('target'):
                new_alliance = Alliance(
                    initiator=agent.name,
                    target=alliance_req.get('target'),
                    alliance_type=alliance_req.get('alliance_type', 'secret'),
                    terms=alliance_req.get('terms', ''),
                    initiator_faction=agent.faction,
                    target_faction=''  # 会在后面更新
                )
                # 查找目标势力
                for k, a in self.agents.items():
                    if a.name == alliance_req.get('target'):
                        new_alliance.target_faction = a.faction
                        break
                
                self.alliances.append(new_alliance)
                
                alliance_turn = DialogueTurn(
                    round_num=self.round,
                    step=self.step,
                    speaker=agent.name,
                    faction=agent.faction,
                    content=f"请求{alliance_req.get('alliance_type', 'secret')}联盟: {alliance_req.get('terms', '')}",
                    turn_type='alliance_request',
                    visible_to=[agent.name, alliance_req.get('target')],
                    target=alliance_req.get('target')
                )
                self.dialogue_history.append(alliance_turn)
                
                yield self._emit('alliance_requested', {
                    'round': self.round,
                    'step': self.step,
                    'initiator': agent.name,
                    'initiator_faction': agent.faction,
                    'target': alliance_req.get('target'),
                    'alliance_type': alliance_req.get('alliance_type', 'secret'),
                    'terms': alliance_req.get('terms', ''),
                    'alliance_id': new_alliance.id
                })
            
            # 4. 处理联盟响应
            alliance_resp = reaction.get('alliance_response')
            if alliance_resp and alliance_resp.get('alliance_id'):
                for a in self.alliances:
                    if a.id == alliance_resp.get('alliance_id') and a.target == agent.name:
                        a.status = alliance_resp.get('decision', 'rejected')
                        a.responded_at = time.strftime('%Y-%m-%d %H:%M:%S')
                        
                        resp_turn = DialogueTurn(
                            round_num=self.round,
                            step=self.step,
                            speaker=agent.name,
                            faction=agent.faction,
                            content=f"{alliance_resp.get('decision', 'rejected')}联盟请求: {alliance_resp.get('reason', '')}",
                            turn_type='alliance_response',
                            visible_to=[a.initiator, agent.name],
                            target=a.initiator
                        )
                        self.dialogue_history.append(resp_turn)
                        
                        yield self._emit('alliance_responded', {
                            'round': self.round,
                            'step': self.step,
                            'responder': agent.name,
                            'responder_faction': agent.faction,
                            'initiator': a.initiator,
                            'decision': alliance_resp.get('decision', 'rejected'),
                            'reason': alliance_resp.get('reason', ''),
                            'alliance_id': a.id
                        })
                        break
            
            # 5. 保存 Agent 记忆
            self.manager.write_agent_memory(agent.name, self.round, {
                'inner_monologue': reaction.get('inner_monologue', ''),
                'decision': public_content,
                'target': reaction.get('public_action', '')[:30],
                'expected_outcome': '',
                'emotion': reaction.get('emotion', '平静'),
                'will_escalate': reaction.get('will_escalate', False)
            })
            
            # 6. 生成推演图快照
            diagram_code = self.diagram_generator.generate(
                self.step, self.agents, self.dialogue_history, 
                [a for a in self.alliances if a.status == 'accepted'], 
                self.round
            )
            
            yield self._emit('diagram_updated', {
                'round': self.round,
                'step': self.step,
                'diagram_code': diagram_code,
                'mermaid_code': diagram_code
            })
        
        # 回合结束：分析局势演变
        yield self._emit('analysis_start', {'round': self.round})
        
        # 汇总本回合的公开发言
        public_turns = [t for t in self.dialogue_history if t.round == self.round and t.turn_type == 'public']
        if public_turns:
            turns_text = '\n'.join([
                f"- [{t.faction}·{t.speaker}] {t.content}" 
                + (" [升级局势]" if t.will_escalate else "")
                for t in public_turns
            ])
            
            # 检查是否有新联盟
            new_alliances = [a for a in self.alliances 
                           if a.created_at.startswith(time.strftime('%Y-%m-%d')) 
                           and a.status in ['accepted', 'pending']]
            
            alliance_text = ''
            if new_alliances:
                alliance_text = '\n新联盟：\n' + '\n'.join([
                    f"  - {a.initiator} ↔ {a.target} ({a.alliance_type}, {a.status})"
                    for a in new_alliances
                ])
            
            system = '你是局势分析专家。根据对话内容，分析：1）各方的新动向；2）关系变化；3）即将爆发的冲突；4）整体走向。200字以内。'
            user = f"事件：{self.scene}\n\n第{self.round}回合对话：\n{turns_text}{alliance_text}\n\n分析局势。"
            
            success, analysis, _ = call_llm_with_timeout(system, user, temperature=0.8, timeout_sec=30)
            if success:
                analysis_turn = DialogueTurn(
                    round_num=self.round,
                    step=self.step + 1,
                    speaker='局势分析',
                    faction='系统',
                    content=analysis,
                    turn_type='public',
                    emotion='分析'
                )
                self.dialogue_history.append(analysis_turn)
                
                yield self._emit('situation_evolve', {
                    'round': self.round,
                    'analysis': analysis
                })
        
        # 保存状态
        self._save_state()
        self._save_narrative()
        self.diagram_generator.save_diagrams(self.sim_dir)
        
        # 生成总结
        summary = self._generate_round_summary()
        yield self._emit('pause_summary', {
            'round': self.round,
            'step': self.step,
            'summary': summary,
            'active_agents': len([a for a in self.agents.values() if a.status == 'active']),
            'total_agents': len(self.agents),
            'public_turns': len([t for t in self.dialogue_history if t.round == self.round and t.turn_type == 'public']),
            'secret_turns': len([t for t in self.dialogue_history if t.round == self.round and t.turn_type in ['secret', 'whisper']]),
            'alliances': [a.to_dict() for a in self.alliances if a.status == 'accepted'],
            'message': f"第 {self.round} 回合推演完成。{len(public_turns)} 次公开发言。是否继续？"
        })
        
        _log(f"[Engine] ===== 第 {self.round} 回合结束 =====")
    
    def _generate_round_summary(self) -> str:
        """生成本回合总结"""
        lines = [f"## 第 {self.round} 回合总结", '']
        
        # 公开发言摘要
        public_turns = [t for t in self.dialogue_history if t.round == self.round and t.turn_type == 'public']
        if public_turns:
            lines.append('**公开发言：**')
            for t in public_turns:
                emoji = '🔥' if t.will_escalate else '💬'
                stance_change = f" [{t.new_stance}]" if t.new_stance else ''
                lines.append(f"{emoji} [{t.faction}·{t.speaker}]{stance_change}: {t.content}")
            lines.append('')
        
        # 秘密行动（只显示存在，不显示内容）
        secret_turns = [t for t in self.dialogue_history if t.round == self.round and t.turn_type in ['secret', 'whisper']]
        if secret_turns:
            lines.append(f'**秘密行动：** {len(secret_turns)} 次')
            for t in secret_turns:
                lines.append(f"  🔒 {t.speaker} → {t.target}")
            lines.append('')
        
        # 联盟变化
        new_alliances = [a for a in self.alliances if a.status == 'accepted']
        if new_alliances:
            lines.append('**当前联盟：**')
            for a in new_alliances:
                icon = '🤝' if a.alliance_type == 'public' else '🤫'
                lines.append(f"{icon} {a.initiator} ↔ {a.target}")
            lines.append('')
        
        # 立场变化
        stance_changes = [(k, a) for k, a in self.agents.items() if a.new_stance]
        if stance_changes:
            lines.append('**立场变化：**')
            for k, a in stance_changes:
                lines.append(f"  🔄 {a.name}: {a.stance} → {a.new_stance}")
            lines.append('')
        
        return '\n'.join(lines)
    
    def _save_narrative(self):
        """保存叙事文本"""
        narrative = self._generate_narrative()
        narrative_file = os.path.join(self.sim_dir, 'narrative.md')
        with open(narrative_file, 'w', encoding='utf-8') as f:
            f.write(narrative)
    
    def generate_gif(self) -> str:
        """生成 GIF 脚本"""
        return self.diagram_generator.generate_gif_script(self.sim_dir)
    
    def get_diagram_code(self, step: Optional[int] = None) -> str:
        """获取指定步或最新步的推演图代码"""
        if step is not None:
            for s, code in self.diagram_generator.diagrams:
                if s == step:
                    return code
        if self.diagram_generator.diagrams:
            return self.diagram_generator.diagrams[-1][1]
        return 'graph TD\n    A[等待开始]'
    
    def get_all_diagrams(self) -> List[tuple]:
        """获取所有推演图"""
        return self.diagram_generator.diagrams
