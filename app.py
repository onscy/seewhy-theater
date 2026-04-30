"""
溯推演剧场 v4.5 - 对话链式推演
----------------
- 真实对话链：Agent 依次发言，后面的看到前面的
- 私有信息：秘密行动只有指定 Agent 知道
- 联盟协商：私下结盟、密约
- 动态目标：实时调整立场
- 推演图剧场：每步一张图，可翻页、可导出 GIF
"""

import os, sys, json, time, uuid
from flask import Flask, request, jsonify, Response, render_template_string, send_file

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import ensure_simulations_dir, create_simulation_dir, get_simulation_dir, SIMULATIONS_DIR
from scene_analyzer import analyze_scene
from engine import TheaterEngine
from agent_manager import AgentManager

app = Flask(__name__)
ensure_simulations_dir()

# 读取最新的 page.html
with open(os.path.join(os.path.dirname(__file__), 'page.html'), 'r', encoding='utf-8') as f:
    HTML_PAGE = f.read()

_engines = {}  # session_id -> TheaterEngine

# ==================== 引擎持久化 ====================

ENGINES_FILE = os.path.join(SIMULATIONS_DIR, 'active_engines.json')

def _save_engines():
    """保存活跃引擎列表到文件"""
    try:
        data = {
            'updated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'engines': {}
        }
        for session_id, engine in _engines.items():
            data['engines'][session_id] = {
                'simulation_id': engine.simulation_id,
                'scene': engine.scene,
                'sim_dir': engine.sim_dir,
                'round': engine.round,
                'step': engine.step,
                'agent_count': len(engine.agents)
            }
        with open(ENGINES_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[引擎持久化] 保存失败: {e}")

def _load_engines():
    """从文件恢复引擎列表（恢复元数据，引擎实例会在需要时重建）"""
    try:
        if not os.path.exists(ENGINES_FILE):
            return {}
        with open(ENGINES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        restored = {}
        for session_id, info in data.get('engines', {}).items():
            sim_dir = info.get('sim_dir', '')
            if sim_dir and os.path.exists(sim_dir):
                # 尝试从 sim_dir 的 state.json 恢复
                state_file = os.path.join(sim_dir, 'state.json')
                if os.path.exists(state_file):
                    try:
                        with open(state_file, 'r', encoding='utf-8') as f:
                            state = json.load(f)
                        
                        # 重建 stakeholders 列表
                        stakeholders = []
                        for key, agent_info in state.get('agents', {}).items():
                            stakeholders.append({
                                'name': agent_info.get('name', ''),
                                'faction': agent_info.get('faction', ''),
                                'title': agent_info.get('title', ''),
                                'stance': agent_info.get('stance', '中立'),
                                'interest': agent_info.get('interest', '自保'),
                                'reaction_priority': 3,
                                'layer': 'core',
                                'selected': True
                            })
                        
                        if stakeholders:
                            # 重建引擎
                            engine = TheaterEngine(info['simulation_id'], state.get('scene', ''), stakeholders)
                            engine.round = state.get('round', 0)
                            engine.step = state.get('step', 0)
                            
                            # 恢复对话历史
                            for turn_data in state.get('dialogue_history', []):
                                from engine import DialogueTurn
                                turn = DialogueTurn(
                                    round_num=turn_data.get('round', 0),
                                    step=turn_data.get('step', 0),
                                    speaker=turn_data.get('speaker', ''),
                                    faction=turn_data.get('faction', ''),
                                    content=turn_data.get('content', ''),
                                    turn_type=turn_data.get('turn_type', 'public'),
                                    visible_to=turn_data.get('visible_to', ['*']),
                                    target=turn_data.get('target', ''),
                                    emotion=turn_data.get('emotion', '平静'),
                                    inner_monologue=turn_data.get('inner_monologue', ''),
                                    will_escalate=turn_data.get('will_escalate', False),
                                    new_stance=turn_data.get('new_stance', '')
                                )
                                engine.dialogue_history.append(turn)
                            
                            # 恢复联盟
                            for alliance_data in state.get('alliances', []):
                                from engine import Alliance
                                alliance = Alliance(
                                    initiator=alliance_data.get('initiator', ''),
                                    target=alliance_data.get('target', ''),
                                    alliance_type=alliance_data.get('alliance_type', 'secret'),
                                    terms=alliance_data.get('terms', ''),
                                    initiator_faction=alliance_data.get('initiator_faction', ''),
                                    target_faction=alliance_data.get('target_faction', '')
                                )
                                alliance.status = alliance_data.get('status', 'pending')
                                engine.alliances.append(alliance)
                            
                            restored[session_id] = engine
                            print(f"[引擎恢复] {session_id} -> {info['simulation_id']} (Round {engine.round})")
                    except Exception as e:
                        print(f"[引擎恢复] {session_id} 恢复失败: {e}")
        
        return restored
    except Exception as e:
        print(f"[引擎恢复] 加载失败: {e}")
        return {}

# 启动时尝试恢复引擎
_engines = _load_engines()
print(f"[启动] 已恢复 {len(_engines)} 个活跃会话")

# ==================== 工具函数 ====================

def _load_history() -> list:
    history_index = os.path.join(SIMULATIONS_DIR, 'history_index.json')
    try:
        if os.path.exists(history_index):
            with open(history_index, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return []

def _save_to_history_index(record: dict):
    history_index = os.path.join(SIMULATIONS_DIR, 'history_index.json')
    try:
        history = _load_history()
        record['saved_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        history.insert(0, record)
        if len(history) > 100:
            history = history[:100]
        with open(history_index, 'w', encoding='utf-8') as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[历史索引] 保存失败: {e}")

def _update_history_index(simulation_id: str, updates: dict):
    history_index = os.path.join(SIMULATIONS_DIR, 'history_index.json')
    try:
        history = _load_history()
        for h in history:
            if h.get('simulation_id') == simulation_id:
                h.update(updates)
                break
        with open(history_index, 'w', encoding='utf-8') as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[历史索引] 更新失败: {e}")

# ==================== Flask 路由 ====================

@app.route('/')
def index():
    return HTML_PAGE

@app.route('/api/parse', methods=['POST'])
def api_parse():
    """解析场景"""
    text = request.json.get('text', '')
    manual_background = request.json.get('background', '')
    if not text:
        return jsonify({'error': '请输入场景描述'})
    
    result = analyze_scene(text, manual_background=manual_background)
    
    all_stakeholders = []
    for s in result.get('core_stakeholders', []):
        s['layer'] = 'core'
        s['selected'] = True
        all_stakeholders.append(s)
    for s in result.get('suggested_stakeholders', []):
        s['layer'] = 'suggested'
        s['selected'] = True
        all_stakeholders.append(s)
    
    return jsonify({
        'scene': result.get('scene', text),
        'event_summary': result.get('event_summary', ''),
        'background': result.get('background', ''),
        'stakeholders': all_stakeholders,
        'total_stakeholders': len(all_stakeholders),
        'factions': result.get('factions', []),
        'faction_relations': result.get('faction_relations', [])
    })

@app.route('/api/simulate')
def api_simulate():
    """SSE 流式推演"""
    scene = request.args.get('scene', '')
    stakeholders_json = request.args.get('stakeholders', '[]')
    action = request.args.get('action', 'start')
    session_id = request.args.get('session_id', 'default')
    
    try:
        stakeholders = json.loads(stakeholders_json)
    except Exception as e:
        app.logger.error(f"Stakeholders parse error: {e}, json={stakeholders_json[:200]}")
        return jsonify({'error': '角色配置格式错误'}), 400
    
    if action == 'start':
        sim_id = create_simulation_dir(scene)
        
        try:
            engine = TheaterEngine(sim_id, scene, stakeholders)
            _engines[session_id] = engine
        except Exception as e:
            return jsonify({'error': f'引擎创建失败: {e}'}), 500
        
        _save_to_history_index({
            'simulation_id': sim_id,
            'scene': scene,
            'rounds': 0,
            'status': '进行中',
            'stakeholders': [{'name': s['name'], 'faction': s['faction']} for s in stakeholders],
            'agent_count': len(stakeholders)
        })
        
        def event_stream():
            engine = _engines.get(session_id)
            if not engine:
                yield f"data: {json.dumps({'type': 'error', 'data': {'message': '会话不存在'}})}\n\n"
                return
            
            yield f"data: {json.dumps({'type': 'start', 'data': {'scene': scene, 'simulation_id': sim_id, 'agents': [{'name': a.name, 'faction': a.faction, 'stance': a.stance, 'layer': a.layer} for a in engine.agents.values()]}})}\n\n"
            
            # 发送初始推演图
            diagram = engine.get_diagram_code()
            yield f"data: {json.dumps({'type': 'diagram_updated', 'data': {'round': 0, 'step': 0, 'diagram_code': diagram, 'mermaid_code': diagram}})}\n\n"
            
            for event in engine.run_round():
                yield f"data: {event}\n\n"
            
            # 回合结束后保存引擎状态
            _save_engines()
            engine._save_state()
            
            yield f"data: {json.dumps({'type': 'waiting', 'data': {'message': '等待用户决定是否继续'}})}\n\n"
        
        return Response(event_stream(), mimetype='text/event-stream')
    
    elif action == 'continue':
        engine = _engines.get(session_id)
        if not engine:
            return jsonify({'error': '会话不存在或已过期'}), 400
        
        def event_stream():
            engine = _engines.get(session_id)
            if not engine:
                yield f"data: {json.dumps({'type': 'error', 'data': {'message': '会话不存在'}})}\n\n"
                return
            
            yield f"data: {json.dumps({'type': 'resume', 'data': {'round': engine.round + 1}})}\n\n"
            
            for event in engine.run_round():
                yield f"data: {event}\n\n"
            
            # 回合结束后保存引擎状态
            _save_engines()
            engine._save_state()
            
            yield f"data: {json.dumps({'type': 'waiting', 'data': {'message': '等待用户决定是否继续'}})}\n\n"
        
        return Response(event_stream(), mimetype='text/event-stream')
    
    else:
        return jsonify({'error': '未知 action'}), 400

@app.route('/api/diagram/<session_id>')
def api_diagram(session_id):
    """获取指定会话的当前推演图"""
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'}), 404
    
    step = request.args.get('step', type=int)
    code = engine.get_diagram_code(step)
    return jsonify({'diagram_code': code, 'step': step or engine.step})

@app.route('/api/diagrams/<session_id>')
def api_all_diagrams(session_id):
    """获取所有推演图"""
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'}), 404
    
    diagrams = engine.get_all_diagrams()
    return jsonify({
        'diagrams': [{'step': s, 'code': c} for s, c in diagrams],
        'total': len(diagrams)
    })

@app.route('/api/gif/<session_id>', methods=['POST'])
def api_generate_gif(session_id):
    """生成 GIF 脚本"""
    try:
        engine = _engines.get(session_id)
        if not engine:
            return jsonify({'success': False, 'error': '会话不存在或已过期，请重新开始推演'}), 404
        
        script_path = engine.generate_gif()
        return jsonify({
            'success': True,
            'script_path': script_path,
            'message': 'GIF 生成脚本已创建，请在命令行运行该脚本'
        })
    except Exception as e:
        import traceback
        print(f"[GIF Export Error] {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': f'服务器错误: {str(e)}'}), 500

@app.route('/api/save_progress', methods=['POST'])
def api_save_progress():
    session_id = request.json.get('session_id', 'default')
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'})
    
    narrative = engine._generate_narrative()
    _update_history_index(engine.simulation_id, {
        'rounds': engine.round,
        'status': '进行中',
        'narrative_preview': narrative[:500]
    })
    _save_engines()  # 保存引擎状态
    
    return jsonify({'success': True, 'round': engine.round})

@app.route('/api/finalize', methods=['POST'])
def api_finalize():
    session_id = request.json.get('session_id', 'default')
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'})
    
    narrative = engine._generate_narrative()
    
    # 保存所有推演图
    engine.diagram_generator.save_diagrams(engine.sim_dir)
    
    # 生成 GIF 脚本
    gif_script = engine.generate_gif()
    
    _update_history_index(engine.simulation_id, {
        'rounds': engine.round,
        'status': '已完成',
        'narrative': narrative
    })
    
    return jsonify({
        'narrative': narrative,
        'diagram_count': len(engine.diagram_generator.diagrams),
        'gif_script': gif_script
    })

@app.route('/api/report', methods=['POST'])
def api_generate_report():
    """生成指定类型的推演报告"""
    session_id = request.json.get('session_id', 'default')
    report_type = request.json.get('report_type', 'narrative')
    
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'}), 404
    
    valid_types = ['narrative', 'report', 'brief', 'timeline', 'analysis']
    if report_type not in valid_types:
        return jsonify({'error': f'无效的报告类型。可选: {", ".join(valid_types)}'}), 400
    
    try:
        report = engine.generate_report(report_type)
        
        # 同时更新历史索引
        _update_history_index(engine.simulation_id, {
            'rounds': engine.round,
            'status': '已完成',
            'report_type': report_type,
            'report_preview': report[:300] if report else ''
        })
        
        return jsonify({
            'success': True,
            'report': report,
            'report_type': report_type,
            'report_file': os.path.join(engine.sim_dir, f'report_{report_type}.md')
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'报告生成失败: {str(e)}'}), 500

@app.route('/api/add_agent', methods=['POST'])
def api_add_agent():
    """在推演过程中添加新Agent"""
    session_id = request.json.get('session_id', 'default')
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'success': False, 'error': '会话不存在或已过期'}), 404
    
    try:
        agent_data = {
            'name': request.json.get('name', ''),
            'faction': request.json.get('faction', ''),
            'title': request.json.get('title', '未知'),
            'stance': request.json.get('stance', '中立'),
            'interest': request.json.get('interest', '自保'),
            'reaction_priority': request.json.get('priority', 3),
            'layer': 'dynamic'
        }
        
        if not agent_data['name'] or not agent_data['faction']:
            return jsonify({'success': False, 'error': '姓名和势力为必填项'}), 400
        
        engine.add_agent(agent_data)
        _save_engines()  # 保存更新后的引擎列表
        
        return jsonify({
            'success': True,
            'agent': agent_data,
            'total_agents': len(engine.agents)
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/auto_add_agent', methods=['POST'])
def api_auto_add_agent():
    """自动分析并添加新Agent"""
    session_id = request.json.get('session_id', 'default')
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'success': False, 'error': '会话不存在或已过期'}), 404
    
    try:
        scene = request.json.get('scene', engine.scene)
        current_round = request.json.get('current_round', engine.round)
        
        # 使用LLM分析当前局势，建议新角色
        from llm import call_llm_with_timeout
        
        world_state = engine._build_world_state()
        prompt = f"""基于以下推演场景和当前局势，分析是否需要引入新的角色/势力。

场景：{scene}
当前回合：第 {current_round} 回合

当前局势：
{world_state}

请分析：
1. 当前局势中是否缺少关键角色？
2. 是否有新的势力应该介入？
3. 是否有旁观者应该被卷入？

如果需要添加新角色，请以JSON格式输出：
{{
    "should_add": true/false,
    "reason": "为什么需要这个角色",
    "agent": {{
        "name": "角色姓名",
        "faction": "所属势力",
        "title": "身份/职位",
        "stance": "初始立场",
        "interest": "核心利益"
    }}
}}

如果不需要添加，输出：
{{
    "should_add": false,
    "reason": "为什么不需要"
}}"""

        success, raw, _ = call_llm_with_timeout(
            "你是一位历史推演分析师，擅长分析复杂局势中的关键角色。",
            prompt,
            temperature=0.85,
            timeout_sec=60
        )
        
        if not success:
            return jsonify({'success': False, 'error': 'LLM分析失败'}), 500
        
        # 解析JSON
        import re
        json_match = re.search(r'\{.*\}', raw, re.DOTALL)
        if not json_match:
            return jsonify({'success': False, 'error': '无法解析LLM响应'}), 500
        
        result = json.loads(json_match.group())
        
        if not result.get('should_add', False):
            return jsonify({
                'success': True,
                'should_add': False,
                'reason': result.get('reason', '当前局势不需要新角色')
            })
        
        agent_data = result.get('agent', {})
        agent_data['reaction_priority'] = 3
        agent_data['layer'] = 'auto'
        
        engine.add_agent(agent_data)
        _save_engines()  # 保存更新后的引擎列表
        
        return jsonify({
            'success': True,
            'should_add': True,
            'agent': agent_data,
            'reason': result.get('reason', ''),
            'total_agents': len(engine.agents)
        })
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/history', methods=['GET'])
def api_history():
    return jsonify({'history': _load_history()})

@app.route('/api/history/<simulation_id>', methods=['GET'])
def api_history_detail(simulation_id):
    sim_dir = get_simulation_dir(simulation_id)
    
    narrative_path = os.path.join(sim_dir, 'narrative.md')
    narrative = ''
    if os.path.exists(narrative_path):
        with open(narrative_path, 'r', encoding='utf-8') as f:
            narrative = f.read()
    
    state_path = os.path.join(sim_dir, 'state.json')
    state_data = {}
    if os.path.exists(state_path):
        with open(state_path, 'r', encoding='utf-8') as f:
            state_data = json.load(f)
    
    # 读取推演图
    diagrams_dir = os.path.join(sim_dir, 'diagrams')
    diagrams = []
    if os.path.exists(diagrams_dir):
        index_path = os.path.join(diagrams_dir, 'index.json')
        if os.path.exists(index_path):
            with open(index_path, 'r', encoding='utf-8') as f:
                diagrams = json.load(f)
    
    agents_dir = os.path.join(sim_dir, 'agents')
    agents = []
    if os.path.exists(agents_dir):
        for agent_name in os.listdir(agents_dir):
            agent_dir = os.path.join(agents_dir, agent_name)
            meta_path = os.path.join(agent_dir, 'meta.json')
            if os.path.exists(meta_path):
                with open(meta_path, 'r', encoding='utf-8') as f:
                    agents.append(json.load(f))
    
    return jsonify({
        'simulation_id': simulation_id,
        'narrative': narrative,
        'state': state_data,
        'agents': agents,
        'diagrams': diagrams
    })

@app.route('/api/history/<simulation_id>', methods=['DELETE'])
def api_delete_history(simulation_id):
    import shutil
    sim_dir = get_simulation_dir(simulation_id)
    
    if os.path.exists(sim_dir):
        shutil.rmtree(sim_dir)
    
    history_index = os.path.join(SIMULATIONS_DIR, 'history_index.json')
    try:
        history = _load_history()
        history = [h for h in history if h.get('simulation_id') != simulation_id]
        with open(history_index, 'w', encoding='utf-8') as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        return jsonify({'error': f'删除失败: {e}'})
    
    return jsonify({'success': True})

@app.route('/api/retry_agent', methods=['POST'])
def api_retry_agent():
    """重试当前 Agent 的推演"""
    session_id = request.json.get('session_id', 'default')
    agent_name = request.json.get('agent_name', '')
    agent_faction = request.json.get('agent_faction', '')
    
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'success': False, 'error': '会话不存在'}), 404
    
    try:
        # 找到该 agent
        agent_key = f"{agent_faction}_{agent_name}" if agent_faction else None
        if not agent_key:
            # 尝试通过名字查找
            for key, agent in engine.agents.items():
                if agent.name == agent_name:
                    agent_key = key
                    break
        
        if not agent_key or agent_key not in engine.agents:
            return jsonify({'success': False, 'error': f'找不到角色: {agent_name}'}), 404
        
        agent = engine.agents[agent_key]
        
        # 构建当前状态
        world_state = engine._build_world_state()
        pending_alliances = [a for a in engine.alliances if a.status == 'pending']
        my_alliances = [a for a in engine.alliances 
                      if (a.initiator == agent.name or a.target == agent.name) 
                      and a.status in ['accepted', 'pending']]
        
        # 重新让该 agent 思考并发言
        success, reaction, is_timeout = agent.think_and_speak(
            engine.scene, world_state, engine.dialogue_history,
            pending_alliances, my_alliances
        )
        
        if success:
            # 处理 reaction
            public_speech = reaction.get('public_speech', '')
            public_action = reaction.get('public_action', '')
            content = public_speech if public_speech else public_action
            
            if content:
                from engine import DialogueTurn
                
                turn = DialogueTurn(
                    round_num=engine.round,
                    step=engine.step,
                    speaker=agent.name,
                    faction=agent.faction,
                    content=content,
                    turn_type='public',
                    emotion=reaction.get('emotion', '平静'),
                    inner_monologue=reaction.get('inner_monologue', ''),
                    will_escalate=reaction.get('will_escalate', False),
                    new_stance=reaction.get('new_stance', '')
                )
                
                # 更新 agent 状态
                new_stance = reaction.get('new_stance', '')
                if new_stance and new_stance != agent.stance:
                    agent.new_stance = new_stance
                
                engine.dialogue_history.append(turn)
                engine.step += 1
                
                # 更新推演图
                diagram = engine.diagram_generator.generate(
                    engine.step, engine.agents, engine.dialogue_history,
                    engine.alliances, engine.round
                )
                
                engine._save_state()
                _save_engines()  # 保存更新后的引擎列表
                
                return jsonify({
                    'success': True,
                    'agent': agent_name,
                    'message': f'{agent_name} 重新推演成功',
                    'content': content,
                    'emotion': reaction.get('emotion', '平静')
                })
            else:
                return jsonify({
                    'success': False,
                    'message': f'{agent_name} 没有产生发言内容'
                })
        else:
            return jsonify({
                'success': False,
                'message': f'{agent_name} 推演失败: {reaction.get("error", "未知错误")}'
            })
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7865, debug=False)
