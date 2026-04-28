import urllib.request
import urllib.parse
import json
import time
import os

BASE_URL = 'http://localhost:7865'

def test_full_simulation():
    """完整推演测试"""
    print("完整推演测试")
    print("=" * 60)
    
    # 1. 解析场景
    print("\n[1/4] 解析场景...")
    scene = '赤壁之战后，关羽在华容道设伏拦截败逃的曹操，假设关羽违背诸葛亮军令斩杀曹操。'
    data = json.dumps({'text': scene}).encode()
    req = urllib.request.Request(f'{BASE_URL}/api/parse', data=data, headers={'Content-Type': 'application/json'})
    r = urllib.request.urlopen(req, timeout=60)
    result = json.loads(r.read().decode())
    stakeholders = result.get('stakeholders', [])
    print(f"  识别到 {len(stakeholders)} 个利益相关方")
    
    # 2. 添加自定义利益方
    print("\n[2/4] 添加自定义利益方...")
    new_stakeholder = {
        'name': '廖化',
        'faction': '蜀汉',
        'title': '先锋',
        'stance': '执行者',
        'interest': '保护关羽',
        'reaction_priority': 4,
        'layer': 'custom',
        'selected': True
    }
    stakeholders.append(new_stakeholder)
    print(f"  添加廖化，当前共 {len(stakeholders)} 个角色")
    
    # 3. 启动推演（通过 SSE）
    print("\n[3/4] 启动推演...")
    selected = [s for s in stakeholders if s.get('selected', True)]
    
    params = urllib.parse.urlencode({
        'scene': scene,
        'stakeholders': json.dumps(selected),
        'action': 'start',
        'session_id': 'test_session_' + str(int(time.time()))
    })
    
    url = f'{BASE_URL}/api/simulate?{params}'
    req = urllib.request.Request(url, method='GET')
    req.add_header('Accept', 'text/event-stream')
    
    r = urllib.request.urlopen(req, timeout=15)
    print(f"  SSE 连接成功: {r.status}")
    
    # 读取事件流
    events_received = []
    data_buffer = b''
    start_time = time.time()
    
    while time.time() - start_time < 30:  # 最多读30秒
        try:
            chunk = r.read(2048)
            if not chunk:
                break
            data_buffer += chunk
            
            # 解析事件
            text = data_buffer.decode('utf-8', errors='replace')
            events = text.split('\n\n')
            
            for event_text in events[:-1]:
                if event_text.startswith('data: '):
                    try:
                        event_data = json.loads(event_text[6:])
                        event_type = event_data.get('type', 'unknown')
                        events_received.append(event_type)
                        
                        if event_type == 'start':
                            agents = event_data.get('data', {}).get('agents', [])
                            print(f"  参与Agent: {len(agents)} 个")
                            for a in agents:
                                print(f"    - {a.get('faction')}·{a.get('name')} ({a.get('stance')}, {a.get('layer')})")
                        
                        elif event_type == 'round_start':
                            round_num = event_data.get('data', {}).get('round', 0)
                            print(f"  第 {round_num} 阶段开始")
                        
                        elif event_type == 'agent_think':
                            name = event_data.get('data', {}).get('name', '')
                            faction = event_data.get('data', {}).get('faction', '')
                            emotion = event_data.get('data', {}).get('emotion', '')
                            print(f"  [{faction}·{name}] 思考中... ({emotion})")
                        
                        elif event_type == 'agent_decide':
                            name = event_data.get('data', {}).get('name', '')
                            faction = event_data.get('data', {}).get('faction', '')
                            decision = event_data.get('data', {}).get('decision', '')
                            target = event_data.get('data', {}).get('target', '')
                            print(f"  [{faction}·{name}] 决策: {decision[:60]}")
                            if target:
                                print(f"    -> 针对: {target}")
                        
                        elif event_type == 'situation_evolve':
                            analysis = event_data.get('data', {}).get('analysis', '')
                            print(f"  [局势演变] {analysis[:100]}...")
                        
                        elif event_type == 'pause_summary':
                            summary = event_data.get('data', {}).get('summary', '')
                            active = event_data.get('data', {}).get('active_agents', 0)
                            total = event_data.get('data', {}).get('total_agents', 0)
                            print(f"\n  [暂停] 第 {event_data.get('data', {}).get('round', 0)} 阶段完成")
                            print(f"  活跃Agent: {active}/{total}")
                            print(f"  总结: {summary[:200]}...")
                            break
                            
                    except Exception as e:
                        print(f"  解析事件失败: {e}")
            
            data_buffer = events[-1].encode('utf-8')
            
            # 如果收到暂停总结，就退出
            if 'pause_summary' in events_received:
                break
                
        except Exception as e:
            print(f"  读取错误: {e}")
            break
    
    r.close()
    print(f"\n  收到事件: {', '.join(set(events_received))}")
    
    # 4. 检查生成的文件
    print("\n[4/4] 检查生成的文件...")
    sim_dir = 'C:\\Users\\38888\\.openclaw\\workspace\\su-theater-v4\\simulations'
    if os.path.exists(sim_dir):
        dirs = [d for d in os.listdir(sim_dir) if d.startswith('sim_')]
        if dirs:
            latest = sorted(dirs)[-1]
            latest_path = os.path.join(sim_dir, latest)
            print(f"  推演目录: {latest}")
            
            # 检查 agents 目录
            agents_dir = os.path.join(latest_path, 'agents')
            if os.path.exists(agents_dir):
                agents = os.listdir(agents_dir)
                print(f"  Agent数量: {len(agents)}")
                
                for agent_name in agents[:3]:
                    agent_path = os.path.join(agents_dir, agent_name)
                    files = os.listdir(agent_path)
                    print(f"    {agent_name}: {files}")
                    
                    # 读取 SOUL.md
                    soul_path = os.path.join(agent_path, 'SOUL.md')
                    if os.path.exists(soul_path):
                        with open(soul_path, 'r', encoding='utf-8') as f:
                            soul_content = f.read()
                        print(f"      SOUL.md 长度: {len(soul_content)} 字符")
            
            # 检查历史文件
            history_path = os.path.join(latest_path, 'history.json')
            if os.path.exists(history_path):
                with open(history_path, 'r', encoding='utf-8') as f:
                    history = json.load(f)
                print(f"  历史记录: 第 {history.get('round', 0)} 阶段")
                print(f"  决策数: {len([h for h in history.get('history', []) if h.get('type') == 'decision'])}")
            
            # 检查叙事文件
            narrative_path = os.path.join(latest_path, 'narrative.md')
            if os.path.exists(narrative_path):
                with open(narrative_path, 'r', encoding='utf-8') as f:
                    narrative = f.read()
                print(f"  叙事文本: {len(narrative)} 字符")
        else:
            print("  暂无推演目录")
    else:
        print("  simulations 目录不存在")
    
    print("\n" + "=" * 60)
    print("测试完成！")

if __name__ == '__main__':
    test_full_simulation()
