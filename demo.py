#!/usr/bin/env python3
"""
溯推演剧场 v4.5 演示脚本
"""

import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import TheaterEngine
from config import create_simulation_dir

def demo():
    print("=" * 70)
    print("溯推演剧场 v4.5 演示")
    print("=" * 70)
    
    scene = "项羽在鸿门宴请刘邦，范增主张趁机杀掉刘邦，项伯暗中保护刘邦。"
    
    stakeholders = [
        {"name": "刘邦", "faction": "汉军", "title": "汉王", "stance": "被动防御", "interest": "保全性命", "reaction_priority": 1, "layer": "core"},
        {"name": "项羽", "faction": "楚军", "title": "西楚霸王", "stance": "决策者", "interest": "消灭对手", "reaction_priority": 1, "layer": "core"},
        {"name": "范增", "faction": "楚军", "title": "谋士", "stance": "主杀者", "interest": "除掉刘邦", "reaction_priority": 2, "layer": "core"},
        {"name": "项伯", "faction": "楚军", "title": "贵族", "stance": "调解者", "interest": "维护和平", "reaction_priority": 3, "layer": "core"},
        {"name": "张良", "faction": "汉军", "title": "谋士", "stance": "保护者", "interest": "保护刘邦", "reaction_priority": 2, "layer": "core"},
        {"name": "樊哙", "faction": "汉军", "title": "武将", "stance": "护卫者", "interest": "保护刘邦", "reaction_priority": 3, "layer": "suggested"},
    ]
    
    print(f"\n[场景] {scene}")
    print(f"[角色] {len(stakeholders)} 个")
    for s in stakeholders:
        print(f"   [{s['faction']}] {s['name']} ({s['title']}) - {s['stance']}")
    
    sim_id = create_simulation_dir(scene)
    print(f"\n[推演目录] {sim_id}")
    
    engine = TheaterEngine(sim_id, scene, stakeholders)
    
    print("\n" + "=" * 70)
    print("第 1 回合开始")
    print("=" * 70)
    
    events = list(engine.run_round())
    
    for event_json in events:
        event = json.loads(event_json) if isinstance(event_json, str) else event_json
        event_type = event.get('type', '')
        d = event.get('data', {})
        
        if event_type == 'round_start':
            print(f"\n{'='*50}")
            print(f"第 {d.get('round')} 回合 | {d.get('agent_count')} 个Agent")
            
        elif event_type == 'agent_turn_start':
            print(f"\n{'-'*50}")
            print(f"[{d.get('faction')} {d.get('name')}] 的回合")
            
        elif event_type == 'agent_public_speech':
            print(f"\n[{d.get('faction')} {d.get('name')}] ({d.get('emotion', '平静')})")
            print(f"  发言: {d.get('content', '')}")
            if d.get('inner_monologue'):
                print(f"  内心: {d.get('inner_monologue', '')}")
            if d.get('will_escalate'):
                print(f"  [升级局势!]")
            if d.get('new_stance'):
                print(f"  [立场变化: {d.get('new_stance')}]")
                
        elif event_type == 'agent_secret_action':
            print(f"\n[秘密] {d.get('name')} -> {d.get('target')}")
            print(f"  类型: {d.get('action_type')}")
            print(f"  内容: {d.get('content', '')}")
            
        elif event_type == 'alliance_requested':
            print(f"\n[联盟请求] {d.get('initiator')} -> {d.get('target')}")
            print(f"  类型: {d.get('alliance_type', 'public')}")
            print(f"  条款: {d.get('terms', '')}")
            
        elif event_type == 'alliance_responded':
            icon = "[接受]" if d.get('decision') == 'accept' else "[拒绝]"
            print(f"\n{icon} [联盟响应] {d.get('responder')}")
            print(f"  决定: {d.get('decision')}")
            print(f"  理由: {d.get('reason', '')}")
            
        elif event_type == 'diagram_updated':
            print(f"\n[推演图更新] 步 {d.get('step')}")
            
        elif event_type == 'situation_evolve':
            print(f"\n[局势分析] {d.get('analysis', '')}")
            
        elif event_type == 'pause_summary':
            print(f"\n{'='*50}")
            print(f"第 {d.get('round')} 回合结束")
            print(f"  公开发言: {d.get('public_turns', 0)} 次")
            print(f"  秘密行动: {d.get('secret_turns', 0)} 次")
            print(f"  活跃Agent: {d.get('active_agents')}/{d.get('total_agents')}")
            if d.get('alliances'):
                print(f"  当前联盟:")
                for a in d.get('alliances', []):
                    t = "秘密" if a.get('alliance_type') == 'secret' else "公开"
                    print(f"    [{t}] {a.get('initiator')} <-> {a.get('target')}")
            print(f"\n{d.get('message', '')}")
            
        elif event_type == 'waiting':
            print(f"\n[等待] {d.get('message', '等待用户决定')}")
    
    engine._save_state()
    engine._save_narrative()
    engine.diagram_generator.save_diagrams(engine.sim_dir)
    
    print("\n" + "=" * 70)
    print("生成的文件")
    print("=" * 70)
    
    sim_path = engine.sim_dir
    for root, dirs, files in os.walk(sim_path):
        level = root.replace(sim_path, '').count(os.sep)
        indent = '  ' * level
        print(f"{indent}{os.path.basename(root)}/")
        subindent = '  ' * (level + 1)
        for file in files:
            filepath = os.path.join(root, file)
            size = os.path.getsize(filepath)
            print(f"{subindent}{file} ({size} bytes)")
    
    print("\n" + "=" * 70)
    print("推演叙事")
    print("=" * 70)
    narrative = engine._generate_narrative()
    print(narrative[:3000])
    if len(narrative) > 3000:
        print(f"\n... (共 {len(narrative)} 字符)")
    
    print("\n" + "=" * 70)
    print(f"推演图: {len(engine.diagram_generator.diagrams)} 张")
    print("=" * 70)
    
    return engine

if __name__ == '__main__':
    demo()
