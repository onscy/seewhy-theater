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

_engines = {}  # session_id -> TheaterEngine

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
    return render_template_string(HTML_PAGE)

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
    """重试或溯代劳某个 Agent（简化版）"""
    session_id = request.json.get('session_id', 'default')
    agent_name = request.json.get('agent_name', '')
    
    engine = _engines.get(session_id)
    if not engine:
        return jsonify({'error': '会话不存在'})
    
    # 在对话链模式下，重试意味着在当前回合重新让该 Agent 发言
    # 这需要修改对话历史，比较复杂，这里先返回提示
    return jsonify({
        'success': False,
        'message': '对话链模式下，重试功能需要特殊处理。建议继续下一回合或重新开始推演。'
    })

# ==================== 前端 HTML ====================
HTML_PAGE = r"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>See Why 推演剧场 v4.5</title>
    <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/gif.js/0.2.0/gif.js"></script>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #0f0f1a 0%, #1a1a2e 50%, #16213e 100%);
            color: #eee;
            min-height: 100vh;
        }
        .header { 
            text-align: center; 
            padding: 20px; 
            background: rgba(0,0,0,0.4);
            border-bottom: 1px solid rgba(233,69,96,0.3);
        }
        .header h1 { color: #e94560; font-size: 2.2em; text-shadow: 0 0 20px rgba(233,69,96,0.3); }
        .header p { color: #888; margin-top: 8px; font-size: 0.95em; }
        .main { display: flex; gap: 20px; padding: 20px; max-width: 1800px; margin: 0 auto; }
        .left { flex: 1; min-width: 380px; }
        .right { flex: 1.8; min-width: 600px; }
        .panel {
            background: rgba(255,255,255,0.03);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 20px;
            backdrop-filter: blur(10px);
        }
        .panel h3 { 
            color: #e94560; 
            margin-bottom: 18px; 
            font-size: 1.15em;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        label { display: block; margin-bottom: 6px; color: #aaa; font-size: 0.9em; }
        textarea {
            width: 100%;
            padding: 14px;
            border: 1px solid rgba(255,255,255,0.15);
            border-radius: 12px;
            background: rgba(0,0,0,0.25);
            color: #eee;
            font-family: inherit;
            font-size: 1em;
            resize: vertical;
            min-height: 100px;
            transition: border-color 0.3s;
        }
        textarea:focus {
            outline: none;
            border-color: #e94560;
        }
        .btn {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 12px 28px;
            background: linear-gradient(135deg, #e94560, #ff6b6b);
            color: white;
            border: none;
            border-radius: 10px;
            font-size: 1em;
            cursor: pointer;
            transition: transform 0.2s, box-shadow 0.2s;
            margin-right: 10px;
            margin-bottom: 8px;
        }
        .lang-switch {
            position: absolute;
            top: 20px;
            right: 20px;
            background: rgba(255,255,255,0.08);
            border: 1px solid rgba(255,255,255,0.15);
            border-radius: 8px;
            padding: 6px 12px;
            color: #aaa;
            cursor: pointer;
            font-size: 0.85em;
            transition: all 0.2s;
        }
        .lang-switch:hover {
            background: rgba(233,69,96,0.2);
            color: #eee;
            border-color: rgba(233,69,96,0.4);
        }
        .btn:disabled { opacity: 0.4; cursor: not-allowed; transform: none; }
        .btn-secondary { background: rgba(255,255,255,0.1); }
        .btn-secondary:hover { background: rgba(255,255,255,0.15); }
        .btn-success { background: linear-gradient(135deg, #22c55e, #4ade80); }
        .btn-info { background: linear-gradient(135deg, #3b82f6, #60a5fa); }
        .btn-warning { background: linear-gradient(135deg, #f59e0b, #fbbf24); color: #1a1a2e; }
        .btn-sm { padding: 8px 16px; font-size: 0.85em; }
        .status-bar {
            padding: 12px 16px;
            border-radius: 10px;
            margin-bottom: 15px;
            font-size: 0.9em;
        }
        .status-bar.info { background: rgba(59, 130, 246, 0.15); border-left: 3px solid #3b82f6; }
        .status-bar.success { background: rgba(34, 197, 94, 0.15); border-left: 3px solid #22c55e; }
        .status-bar.error { background: rgba(239, 68, 68, 0.15); border-left: 3px solid #ef4444; }
        .status-bar.warning { background: rgba(251, 191, 36, 0.15); border-left: 3px solid #fbbf24; }
        
        .layer-header {
            color: #888;
            font-size: 0.85em;
            margin: 18px 0 12px;
            padding-bottom: 6px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
            font-weight: 600;
        }
        .layer-header.core { color: #34d399; }
        .layer-header.suggested { color: #a78bfa; }
        .layer-header.custom { color: #fbbf24; }
        
        .stakeholder-card {
            background: rgba(0,0,0,0.2);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 10px;
            padding: 14px;
            margin-bottom: 10px;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            transition: all 0.2s;
        }
        .stakeholder-card:hover { border-color: rgba(255,255,255,0.15); }
        .stakeholder-card.unselected {
            opacity: 0.35;
            border-color: rgba(239, 68, 68, 0.2);
        }
        .stakeholder-card h4 { color: #fbbf24; margin-bottom: 6px; font-size: 1.05em; }
        .stakeholder-card p { color: #999; font-size: 0.85em; }
        .stakeholder-card .meta { color: #666; font-size: 0.78em; margin-top: 6px; }
        .stakeholder-card .reason {
            color: #a78bfa;
            font-size: 0.78em;
            margin-top: 6px;
            font-style: italic;
        }
        .layer-tag {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 6px;
            font-size: 0.7em;
            margin-left: 10px;
            font-weight: 600;
        }
        .layer-tag.core { background: rgba(52, 211, 153, 0.2); color: #34d399; }
        .layer-tag.suggested { background: rgba(167, 139, 250, 0.2); color: #a78bfa; }
        .layer-tag.custom { background: rgba(251, 191, 36, 0.2); color: #fbbf24; }
        .priority-tag {
            display: inline-block;
            padding: 2px 8px;
            border-radius: 5px;
            font-size: 0.68em;
            margin-left: 8px;
        }
        .priority-1 { background: #dc2626; color: white; }
        .priority-2 { background: #ea580c; color: white; }
        .priority-3 { background: #ca8a04; color: white; }
        .priority-4 { background: #65a30d; color: white; }
        .priority-5 { background: #0891b2; color: white; }
        
        .toggle-btn {
            background: rgba(52, 211, 153, 0.15);
            border: 1px solid rgba(52, 211, 153, 0.4);
            color: #34d399;
            padding: 5px 14px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.82em;
            transition: all 0.2s;
        }
        .toggle-btn:hover { background: rgba(52, 211, 153, 0.25); }
        .toggle-btn.remove {
            background: rgba(239, 68, 68, 0.15);
            border-color: rgba(239, 68, 68, 0.4);
            color: #f87171;
        }
        .toggle-btn.remove:hover { background: rgba(239, 68, 68, 0.25); }
        
        .add-stakeholder-form {
            background: rgba(255,255,255,0.02);
            border: 2px dashed rgba(255,255,255,0.15);
            border-radius: 12px;
            padding: 18px;
            margin-top: 18px;
        }
        .add-stakeholder-form h5 { color: #fbbf24; margin-bottom: 12px; font-size: 1em; }
        .add-stakeholder-form input {
            background: rgba(0,0,0,0.3);
            border: 1px solid rgba(255,255,255,0.15);
            border-radius: 8px;
            padding: 10px 14px;
            color: #eee;
            margin-right: 10px;
            margin-bottom: 10px;
            font-size: 0.9em;
            transition: border-color 0.2s;
        }
        .add-stakeholder-form input:focus {
            outline: none;
            border-color: #e94560;
        }
        .add-stakeholder-form input::placeholder { color: #555; }
        
        /* 对话流样式 */
        .dialogue-stream {
            background: rgba(0,0,0,0.25);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            padding: 20px;
            max-height: 500px;
            overflow-y: auto;
            font-size: 0.9em;
            line-height: 1.7;
        }
        .dialogue-entry {
            padding: 14px 0;
            border-bottom: 1px solid rgba(255,255,255,0.06);
            animation: fadeIn 0.5s ease;
        }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .dialogue-entry:last-child { border-bottom: none; }
        .dialogue-entry .speaker {
            font-weight: 700;
            margin-bottom: 6px;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .dialogue-entry .speaker-name { color: #fbbf24; font-size: 1.05em; }
        .dialogue-entry .speaker-faction { color: #a78bfa; font-size: 0.8em; }
        .dialogue-entry .speaker-emotion {
            font-size: 0.75em;
            padding: 2px 8px;
            border-radius: 4px;
            background: rgba(255,255,255,0.08);
        }
        .dialogue-entry .content {
            color: #ddd;
            padding-left: 16px;
            border-left: 2px solid rgba(255,255,255,0.1);
            margin: 8px 0;
        }
        .dialogue-entry .inner-mono {
            color: #666;
            font-size: 0.82em;
            font-style: italic;
            padding-left: 16px;
            margin-top: 6px;
        }
        .dialogue-entry .secret-badge {
            display: inline-block;
            background: rgba(167, 139, 250, 0.2);
            color: #a78bfa;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 0.7em;
            margin-left: 8px;
        }
        .dialogue-entry .escalate-badge {
            display: inline-block;
            background: rgba(220, 38, 38, 0.2);
            color: #f87171;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 0.7em;
            margin-left: 8px;
        }
        .dialogue-entry .stance-change {
            color: #34d399;
            font-size: 0.85em;
        }
        .dialogue-entry.round-marker {
            text-align: center;
            padding: 20px 0;
            border-bottom: 2px solid rgba(233, 69, 96, 0.3);
        }
        .dialogue-entry.round-marker span {
            color: #e94560;
            font-size: 1.2em;
            font-weight: 700;
        }
        .dialogue-entry.analysis {
            background: rgba(59, 130, 246, 0.08);
            border-radius: 10px;
            padding: 14px;
            margin: 10px 0;
        }
        .dialogue-entry.analysis .speaker { color: #60a5fa; }
        
        /* 推演图剧场 */
        .diagram-theater {
            background: rgba(0,0,0,0.3);
            border: 1px solid rgba(255,255,255,0.1);
            border-radius: 14px;
            padding: 20px;
            position: relative;
        }
        .diagram-controls {
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 15px;
            margin-bottom: 15px;
            padding-bottom: 15px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
        }
        .diagram-controls button {
            background: rgba(255,255,255,0.08);
            border: 1px solid rgba(255,255,255,0.15);
            color: #eee;
            padding: 8px 16px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 0.9em;
        }
        .diagram-controls button:hover { background: rgba(255,255,255,0.12); }
        .diagram-controls .step-info {
            color: #888;
            font-size: 0.9em;
            min-width: 120px;
            text-align: center;
        }
        .diagram-container {
            min-height: 500px;
            display: flex;
            justify-content: center;
            align-items: center;
            background: rgba(255,255,255,0.02);
            border-radius: 10px;
            padding: 15px;
            overflow: hidden;
            cursor: grab;
        }
        .diagram-container:active {
            cursor: grabbing;
        }
        .diagram-container .mermaid {
            transition: transform 0.2s ease;
            transform-origin: center center;
            font-size: 1.1em;
        }
        .diagram-export {
            margin-top: 15px;
            text-align: center;
        }
        
        /* 联盟面板 */
        .alliance-panel {
            background: rgba(167, 139, 250, 0.08);
            border: 1px solid rgba(167, 139, 250, 0.2);
            border-radius: 12px;
            padding: 16px;
            margin-top: 15px;
        }
        .alliance-panel h4 { color: #a78bfa; margin-bottom: 10px; }
        .alliance-item {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 8px 0;
            border-bottom: 1px solid rgba(255,255,255,0.06);
        }
        .alliance-item:last-child { border-bottom: none; }
        .alliance-icon { font-size: 1.2em; }
        
        /* 暂停面板 */
        .pause-panel {
            background: rgba(233, 69, 96, 0.08);
            border: 2px solid rgba(233, 69, 96, 0.4);
            border-radius: 16px;
            padding: 24px;
            margin: 20px 0;
        }
        .pause-panel h4 { color: #e94560; margin-bottom: 16px; font-size: 1.2em; }
        .summary-box {
            background: rgba(0,0,0,0.2);
            border-radius: 12px;
            padding: 18px;
            white-space: pre-wrap;
            line-height: 1.9;
            font-size: 0.95em;
            margin-bottom: 16px;
            overflow-y: auto;
        }
        
        .history-item {
            background: rgba(0,0,0,0.2);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 10px;
            padding: 14px;
            margin-bottom: 10px;
            cursor: pointer;
            transition: all 0.2s;
        }
        .history-item:hover { background: rgba(255,255,255,0.05); border-color: rgba(255,255,255,0.15); }
        .history-item h5 { color: #fbbf24; margin-bottom: 6px; }
        .history-item p { color: #888; font-size: 0.82em; }
        .history-item .delete-btn {
            float: right;
            background: rgba(239,68,68,0.2);
            border: none;
            color: #f87171;
            padding: 3px 10px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.78em;
        }
        .hidden { display: none !important; }
        
        .report-type-selector {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin: 15px 0;
        }
        .report-type-btn {
            padding: 12px 20px;
            border: 2px solid rgba(255,255,255,0.15);
            border-radius: 10px;
            background: rgba(0,0,0,0.2);
            color: #aaa;
            cursor: pointer;
            font-size: 0.9em;
            transition: all 0.2s;
            text-align: center;
            min-width: 100px;
        }
        .report-type-btn:hover {
            border-color: rgba(233,69,96,0.5);
            color: #eee;
        }
        .report-type-btn.selected {
            border-color: #e94560;
            background: rgba(233,69,96,0.15);
            color: #e94560;
        }
        .report-type-btn .emoji {
            font-size: 1.5em;
            display: block;
            margin-bottom: 5px;
        }
        .report-panel {
            background: rgba(0,0,0,0.3);
            border: 1px solid rgba(233,69,96,0.3);
            border-radius: 14px;
            padding: 24px;
            margin-top: 20px;
        }
        .report-panel h4 {
            color: #e94560;
            margin-bottom: 16px;
            font-size: 1.2em;
        }
        .background-info {
            background: rgba(59, 130, 246, 0.08);
            border-left: 3px solid #3b82f6;
            padding: 12px 18px;
            border-radius: 0 10px 10px 0;
            margin-bottom: 16px;
            font-size: 0.88em;
            color: #aaa;
        }
        .background-info h5 { color: #60a5fa; margin-bottom: 6px; }
        
        /* 标签页 */
        .tabs {
            display: flex;
            gap: 5px;
            margin-bottom: 15px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
            padding-bottom: 10px;
        }
        .tab {
            padding: 8px 18px;
            background: transparent;
            border: none;
            color: #888;
            cursor: pointer;
            border-radius: 8px;
            font-size: 0.9em;
            transition: all 0.2s;
        }
        .tab:hover { color: #eee; background: rgba(255,255,255,0.05); }
        .tab.active { color: #e94560; background: rgba(233,69,96,0.1); }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
    </style>
</head>
<body>
    <div class="header">
        <div style="position:relative;">
            <button class="lang-switch" id="lang-switch-btn" onclick="toggleLanguage()">🌐 EN</button>
        </div>
        <h1>⚡ See Why 推演剧场 v4.5</h1>
        <p data-i18n="subtitle">对话链式推演 · 历史或未来 · 动态推演图</p>
    </div>
    
    <div class="main">
        <div class="left">
            <div class="panel" id="input-panel">
                <h3 data-i18n="scene_desc">📜 场景描述</h3>
                <textarea id="scene-text" rows="5" data-i18n-placeholder="scene_placeholder" placeholder="描述一个你需要推演的事件...&#10;&#10;例如：鸿门宴上，项羽宴请刘邦，范增主张趁机杀掉刘邦..."></textarea>
                <div style="margin-top:12px;">
                    <label style="color:#888;font-size:0.85em;" data-i18n="manual_bg_label">💡 补充背景信息（可选）：网络搜索受限，可手动粘贴相关背景</label>
                    <textarea id="manual-background" rows="3" data-i18n-placeholder="manual_bg_placeholder" placeholder="粘贴事件背景信息（如 Wikipedia/百度百科摘要）..." style="margin-top:6px;font-size:0.9em;"></textarea>
                </div>
                <div style="margin-top:15px;">
                    <button class="btn" id="parse-btn" onclick="parseScene()"><span data-i18n="parse_btn">🔍 解析场景 & 推断势力</span></button>
                    <button class="btn btn-secondary" onclick="loadHistory()"><span data-i18n="history_btn">📚 历史记录</span></button>
                </div>
                <div id="parse-status" style="margin-top:12px;"></div>
            </div>
            
            <div class="panel hidden" id="stakeholders-panel">
                <h3 data-i18n="select_stakeholders">🎭 利益相关方选择</h3>
                <div id="background-info" class="background-info hidden">
                    <h5 data-i18n="bg_from_web">📖 事件背景（来自网络搜索）</h5>
                    <div id="background-content"></div>
                </div>
                <div id="stakeholders-list"></div>
                
                <div class="add-stakeholder-form" id="add-stakeholder-form">
                    <h5 data-i18n="add_party">➕ 增加利益方</h5>
                    <input type="text" id="new-name" data-i18n-placeholder="name" placeholder="姓名" style="width:90px;">
                    <input type="text" id="new-faction" data-i18n-placeholder="faction" placeholder="势力" style="width:90px;">
                    <input type="text" id="new-title" data-i18n-placeholder="title" placeholder="身份" style="width:90px;">
                    <input type="text" id="new-stance" data-i18n-placeholder="stance" placeholder="立场" style="width:90px;">
                    <input type="text" id="new-interest" data-i18n-placeholder="interest" placeholder="核心利益" style="width:140px;">
                    <br>
                    <button class="btn btn-info btn-sm" onclick="addStakeholder()"><span data-i18n="add_btn">添加</span></button>
                </div>
                
                <div style="margin-top:15px;">
                    <button class="btn btn-success" id="confirm-btn" onclick="confirmStakeholders()" disabled><span data-i18n="confirm_start">🎬 确认并开始推演</span></button>
                    <span style="color:#666;font-size:0.85em;margin-left:10px;"><span data-i18n="selected_count_label">已选中</span> <span id="selected-count">0</span> <span data-i18n="count_unit">个</span></span>
                </div>
            </div>
            
            <div class="panel hidden" id="history-panel">
                <h3>📚 <span data-i18n="history_btn">历史记录</span> <button class="btn btn-secondary btn-sm" onclick="showInputPanel()"><span data-i18n="parse_btn" style="font-size:0.9em;">返回</span></button></h3>
                <div id="history-list"></div>
            </div>
        </div>
        
        <div class="right">
            <!-- 推演图剧场 -->
            <div class="panel">
                <h3 data-i18n="diagram_title">🗺️ 推演图</h3>
                <div class="diagram-theater">
                    <div class="diagram-controls">
                        <button onclick="prevDiagram()"><span data-i18n="prev_step">◀ 上一步</span></button>
                        <span class="step-info" id="diagram-step-info" data-i18n="waiting">等待开始</span>
                        <button onclick="nextDiagram()"><span data-i18n="next_step">下一步 ▶</span></button>
                        <button onclick="playDiagrams()" id="play-btn"><span data-i18n="play">▶ 播放</span></button>
                        <button class="btn-warning btn-sm" onclick="exportGIF()"><span data-i18n="export_gif">🎬 导出GIF</span></button>
                        <span style="margin-left:10px;"></span>
                        <button onclick="zoomIn()" title="Zoom In" data-i18n="zoom_in">🔍+</button>
                        <button onclick="zoomOut()" title="Zoom Out" data-i18n="zoom_out">🔍-</button>
                        <button onclick="resetZoom()" title="Reset" data-i18n="reset_zoom">⟲</button>
                        <span id="zoom-level" style="font-size:0.8em;color:#888;margin-left:5px;">100%</span>
                    </div>
                    <div class="diagram-container" id="diagram-container">
                        <div class="mermaid" id="theater-diagram">graph TD
    A[推演开始 / Start Simulation]</div>
                    </div>
                </div>
                <div class="legend">
                    <span data-i18n="legend_leader">⬤ 领袖/主导</span>
                    <span data-i18n="legend_advisor">◆ 谋士/策划</span>
                    <span data-i18n="legend_warrior">▱ 执行/武将</span>
                    <span data-i18n="legend_public">━━ 公开联盟</span>
                    <span data-i18n="legend_secret">-.- 秘密联盟</span>
                    <span style="color:#f87171;" data-i18n="legend_hostile">━━ 敌对行动</span>
                </div>
            </div>
            
            <!-- 对话流 -->
            <div class="panel">
                <div class="tabs">
                    <button class="tab active" onclick="switchTab('dialogue')"><span data-i18n="dialogue_tab">💬 对话流</span></button>
                    <button class="tab" onclick="switchTab('alliances')"><span data-i18n="alliance_tab">🤝 联盟</span></button>
                    <button class="tab" onclick="switchTab('secrets')"><span data-i18n="secret_tab">🔒 秘密</span></button>
                </div>
                
                <div id="tab-dialogue" class="tab-content active">
                    <div class="dialogue-stream" id="dialogue-stream">
                        <div style="color:#666;text-align:center;padding:40px;">
                            <span data-i18n="waiting_sim">🎭 等待推演开始...</span><br>
                            <span style="font-size:0.85em;" data-i18n="waiting_hint">输入场景描述后点击"解析场景"</span>
                        </div>
                    </div>
                </div>
                
                <div id="tab-alliances" class="tab-content">
                    <div class="alliance-panel">
                        <h4><span data-i18n="alliance_tab">🤝 联盟</span></h4>
                        <div id="alliances-list">
                            <p style="color:#666;" data-i18n="no_alliance">暂无联盟</p>
                        </div>
                    </div>
                </div>
                
                <div id="tab-secrets" class="tab-content">
                    <div style="color:#666;padding:20px;text-align:center;">
                        <span data-i18n="secret_hint">🔒 秘密行动将在此显示</span><br>
                        <span style="font-size:0.85em;" data-i18n="secret_hint2">只有你知道的秘密信息</span>
                    </div>
                </div>
            </div>
            
            <!-- 暂停面板 -->
            <div class="panel hidden" id="pause-panel">
                <div class="pause-panel">
                    <h4 data-i18n="pause_title">⏸️ 推演暂停 - 局势总结</h4>
                    <div class="summary-box" id="summary-text"></div>
                    <div id="alliance-summary" style="margin-bottom:15px;"></div>
                    <div style="margin-top:15px;">
                        <button class="btn btn-success" onclick="continueSimulation()"><span data-i18n="continue_sim">▶ 继续推演</span></button>
                        <button class="btn btn-secondary" onclick="endSimulation()"><span data-i18n="end_sim">⏹ 结束推演</span></button>
                    </div>
                </div>
            </div>
            
            <!-- 报告类型选择面板 -->
            <div class="panel hidden" id="report-type-panel">
                <div class="report-panel">
                    <h4 data-i18n="report_title">📊 选择报告类型</h4>
                    <p style="color:#888;margin-bottom:15px;font-size:0.9em;" data-i18n="report_hint">推演已结束，请选择你希望生成的报告样式：</p>
                    <div class="report-type-selector">
                        <div class="report-type-btn selected" data-type="narrative" onclick="selectReportType(this)">
                            <span class="emoji">📖</span>
                            <span data-i18n="narrative">故事叙事</span>
                            <span style="font-size:0.75em;color:#666;display:block;margin-top:3px;" data-i18n="narrative_desc">像小说一样讲述</span>
                        </div>
                        <div class="report-type-btn" data-type="report" onclick="selectReportType(this)">
                            <span class="emoji">📋</span>
                            <span data-i18n="report">正式报告</span>
                            <span style="font-size:0.75em;color:#666;display:block;margin-top:3px;" data-i18n="report_desc">结构化汇报</span>
                        </div>
                        <div class="report-type-btn" data-type="brief" onclick="selectReportType(this)">
                            <span class="emoji">📌</span>
                            <span data-i18n="brief">简报摘要</span>
                            <span style="font-size:0.75em;color:#666;display:block;margin-top:3px;" data-i18n="brief_desc">一页纸精华</span>
                        </div>
                        <div class="report-type-btn" data-type="timeline" onclick="selectReportType(this)">
                            <span class="emoji">⏱️</span>
                            <span data-i18n="timeline">时间线</span>
                            <span style="font-size:0.75em;color:#666;display:block;margin-top:3px;" data-i18n="timeline_desc">按时间排列</span>
                        </div>
                        <div class="report-type-btn" data-type="analysis" onclick="selectReportType(this)">
                            <span class="emoji">🔍</span>
                            <span data-i18n="analysis">深度分析</span>
                            <span style="font-size:0.75em;color:#666;display:block;margin-top:3px;" data-i18n="analysis_desc">专业局势分析</span>
                        </div>
                    </div>
                    <div style="margin-top:20px;text-align:center;">
                        <button class="btn" onclick="generateSelectedReport()"><span data-i18n="generate_report">✨ 生成报告</span></button>
                        <button class="btn btn-secondary" onclick="skipReport()"><span data-i18n="skip">跳过</span></button>
                    </div>
                </div>
            </div>
            
            <!-- 报告展示面板 -->
            <div class="panel hidden" id="report-display-panel">
                <h3 data-i18n="report_display">📄 推演报告</h3>
                <div style="margin-bottom:15px;">
                    <button class="btn btn-sm btn-secondary" onclick="downloadReport()"><span data-i18n="download">💾 下载报告</span></button>
                    <button class="btn btn-sm btn-secondary" onclick="regenerateReport()"><span data-i18n="regenerate">🔄 换种格式</span></button>
                    <span id="report-type-label" style="color:#888;font-size:0.85em;margin-left:15px;"></span>
                </div>
                <div class="summary-box" id="report-content" style="max-height:600px;overflow-y:auto;"></div>
            </div>
        </div>
    </div>
    
    <script>
        // ===== 多语言支持 =====
        const i18n = {
            zh: {
                subtitle: '对话链式推演 · 历史或未来 · 动态推演图',
                scene_desc: '📜 场景描述',
                scene_placeholder: '描述一个你需要推演的事件...\n\n例如：鸿门宴上，项羽宴请刘邦，范增主张趁机杀掉刘邦...',
                manual_bg_label: '💡 补充背景信息（可选）：网络搜索受限，可手动粘贴相关背景',
                manual_bg_placeholder: '粘贴事件背景信息（如 Wikipedia/百度百科摘要）...',
                parse_btn: '🔍 解析场景 & 推断势力',
                history_btn: '📚 历史记录',
                select_stakeholders: '🎭 利益相关方选择',
                bg_from_web: '📖 事件背景（来自网络搜索）',
                add_party: '➕ 增加利益方',
                name: '姓名',
                faction: '势力',
                title: '身份',
                stance: '立场',
                interest: '核心利益',
                add_btn: '添加',
                confirm_start: '🎬 确认并开始推演',
                selected_count_label: '已选中',
                count_unit: '个',
                no_scene: '请输入场景描述',
                parsing: '🔍 正在推断利益相关方...',
                core_parties: '核心相关方（场景直接涉及）',
                su_suggested: '溯补充建议（连锁反应影响）',
                custom: '自定义',
                remove: '移除',
                restore: '恢复',
                core: '核心',
                su_label: '溯建议',
                custom_label: '自定义',
                priority: 'P',
                position: '立场：',
                core_interest: '核心利益：',
                reason: '💡',
                need_one: '至少需要保留一名利益相关方',
                too_many: '建议不超过15个角色',
                diagram_title: '🗺️ 推演图',
                prev_step: '◀ 上一步',
                next_step: '下一步 ▶',
                play: '▶ 播放',
                pause: '⏸ 暂停',
                export_gif: '🎬 导出GIF',
                zoom_in: '🔍+',
                zoom_out: '🔍-',
                reset_zoom: '⟲',
                waiting: '等待开始',
                legend_leader: '⬤ 领袖/主导',
                legend_advisor: '◆ 谋士/策划',
                legend_warrior: '▱ 执行/武将',
                legend_public: '━━ 公开联盟',
                legend_secret: '-.- 秘密联盟',
                legend_hostile: '━━ 敌对行动',
                dialogue_tab: '💬 对话流',
                alliance_tab: '🤝 联盟',
                secret_tab: '🔒 秘密',
                waiting_sim: '🎭 等待推演开始...',
                waiting_hint: '输入场景描述后点击"解析场景"',
                no_alliance: '暂无联盟',
                secret_hint: '🔒 秘密行动将在此显示',
                secret_hint2: '只有你知道的秘密信息',
                pause_title: '⏸️ 推演暂停 - 局势总结',
                current_alliance: '🤝 当前联盟',
                continue_sim: '▶ 继续推演',
                end_sim: '⏹ 结束推演',
                report_title: '📊 选择报告类型',
                report_hint: '推演已结束，请选择你希望生成的报告样式：',
                narrative: '📖 故事叙事',
                narrative_desc: '像小说一样讲述',
                report: '📋 正式报告',
                report_desc: '结构化汇报',
                brief: '📌 简报摘要',
                brief_desc: '一页纸精华',
                timeline: '⏱️ 时间线',
                timeline_desc: '按时间排列',
                analysis: '🔍 深度分析',
                analysis_desc: '专业局势分析',
                generate_report: '✨ 生成报告',
                skip: '跳过',
                report_display: '📄 推演报告',
                download: '💾 下载报告',
                regenerate: '🔄 换种格式',
                sim_start: '🎬 推演开始：',
                agents: '参与Agent：',
                round_prefix: '===== 第',
                round_suffix: '回合 =====',
                thinking: '💭',
                turn_suffix: '的回合',
                faction_delimiter: '·',
                public_speech: '公开发言',
                secret_action: '秘密行动',
                alliance_request: '🤝 联盟请求',
                alliance_response_accept: '✅',
                alliance_response_reject: '❌',
                alliance_accepted: '已结盟',
                alliance_rejected: '已拒绝',
                alliance_pending: '待响应',
                situation_analysis: '📊 局势分析',
                waiting_user: '⏸️ 等待用户决定...',
                resume_prefix: '▶️ 继续推演第',
                resume_suffix: '回合',
                agent_error: '❌',
                error_thinking: '思考失败：',
                timeout_suffix: '(超时)',
                general_error: '❌ 错误：',
                no_history: '暂无推演记录',
                delete_confirm: '确定要删除这条记录吗？',
                delete: '删除',
                rounds: '轮次：',
                agents_count: 'Agent：',
                count_unit2: '个',
                unnamed: '未命名推演',
                in_progress: '进行中',
                completed: '已完成',
                status_in_progress: '进行中',
                status_completed: '已完成',
                no_diagram: '暂无推演图可导出',
                gif_created: 'GIF 生成脚本已创建：',
                run_script: '请在命令行运行该脚本生成 GIF',
                export_fail: '导出失败：',
                unknown_error: '未知错误',
                no_sim_to_export: '暂无推演图可导出',
                llm_timeout: '代理响应超时',
                retry: '重试',
                switch_en: '🌐 EN',
                parse_fail: '解析失败：',
                required_fields: '姓名和势力为必填项',
                unknown_default: '未知',
                neutral_default: '中立',
                self_preservation: '自保',
                user_added: '用户手动添加',
                escalate: '🔥 升级局势',
                secret_label: '秘密',
                alliance_req_label: '🤝 联盟请求',
                analysis_label: '📊 局势分析',
                step_label: '步 ',
                render_fail: '⚠️ 图表渲染失败，显示原始代码',
                delete_fail: '删除失败：',
                report_gen_fail: '报告生成失败: ',
                report_gen_error: '报告生成出错: '
            },
            en: {
                subtitle: 'Chain Dialogue Simulation · History or Future · Dynamic Diagrams',
                scene_desc: '📜 Scenario Description',
                scene_placeholder: 'Describe an event you want to simulate...\n\nExample: At the Hongmen Banquet, Xiang Yu invites Liu Bang, Fan Zeng insists on killing Liu Bang...',
                manual_bg_label: '💡 Additional Background (Optional): Manual paste due to search limitations',
                manual_bg_placeholder: 'Paste event background (e.g. Wikipedia/Baidu Baike summary)...',
                parse_btn: '🔍 Parse Scene & Infer Parties',
                history_btn: '📚 History',
                select_stakeholders: '🎭 Select Stakeholders',
                bg_from_web: '📖 Event Background (from Web Search)',
                add_party: '➕ Add Party',
                name: 'Name',
                faction: 'Faction',
                title: 'Title',
                stance: 'Stance',
                interest: 'Core Interest',
                add_btn: 'Add',
                confirm_start: '🎬 Confirm & Start Simulation',
                selected_count_label: 'Selected',
                count_unit: '',
                no_scene: 'Please enter a scene description',
                parsing: '🔍 Analyzing stakeholders...',
                core_parties: 'Core Parties (Directly Involved)',
                su_suggested: 'Su Suggested (Ripple Effect)',
                custom: 'Custom',
                remove: 'Remove',
                restore: 'Restore',
                core: 'Core',
                su_label: 'Su Suggested',
                custom_label: 'Custom',
                priority: 'P',
                position: 'Stance: ',
                core_interest: 'Core Interest: ',
                reason: '💡',
                need_one: 'At least one stakeholder required',
                too_many: 'Recommend max 15 characters',
                diagram_title: '🗺️ Strategy Map',
                prev_step: '◀ Prev',
                next_step: 'Next ▶',
                play: '▶ Play',
                pause: '⏸ Pause',
                export_gif: '🎬 Export GIF',
                zoom_in: '🔍+',
                zoom_out: '🔍-',
                reset_zoom: '⟲',
                waiting: 'Waiting',
                legend_leader: '⬤ Leader',
                legend_advisor: '◆ Advisor',
                legend_warrior: '▱ Executor',
                legend_public: '━━ Public Alliance',
                legend_secret: '-.- Secret Alliance',
                legend_hostile: '━━ Hostile',
                dialogue_tab: '💬 Dialogue',
                alliance_tab: '🤝 Alliances',
                secret_tab: '🔒 Secrets',
                waiting_sim: '🎭 Waiting for simulation...',
                waiting_hint: 'Enter scene description and click "Parse Scene"',
                no_alliance: 'No alliances yet',
                secret_hint: '🔒 Secret actions will appear here',
                secret_hint2: 'Secret information only you know',
                pause_title: '⏸️ Simulation Paused - Situation Summary',
                current_alliance: '🤝 Current Alliances',
                continue_sim: '▶ Continue',
                end_sim: '⏹ End',
                report_title: '📊 Select Report Type',
                report_hint: 'Simulation ended. Choose your preferred report format:',
                narrative: '📖 Narrative',
                narrative_desc: 'Story-like telling',
                report: '📋 Formal Report',
                report_desc: 'Structured briefing',
                brief: '📌 Brief',
                brief_desc: 'One-page summary',
                timeline: '⏱️ Timeline',
                timeline_desc: 'Chronological order',
                analysis: '🔍 Deep Analysis',
                analysis_desc: 'Professional analysis',
                generate_report: '✨ Generate Report',
                skip: 'Skip',
                report_display: '📄 Simulation Report',
                download: '💾 Download',
                regenerate: '🔄 Change Format',
                sim_start: '🎬 Simulation Started: ',
                agents: 'Agents: ',
                round_prefix: '===== Round ',
                round_suffix: ' =====',
                thinking: '💭',
                turn_suffix: '\'s Turn',
                faction_delimiter: ' · ',
                public_speech: 'Public Speech',
                secret_action: 'Secret Action',
                alliance_request: '🤝 Alliance Request',
                alliance_response_accept: '✅',
                alliance_response_reject: '❌',
                alliance_accepted: 'Accepted',
                alliance_rejected: 'Rejected',
                alliance_pending: 'Pending',
                situation_analysis: '📊 Situation Analysis',
                waiting_user: '⏸️ Waiting for user decision...',
                resume_prefix: '▶️ Continuing Round ',
                resume_suffix: '',
                agent_error: '❌',
                error_thinking: 'Thinking failed: ',
                timeout_suffix: '(Timeout)',
                general_error: '❌ Error: ',
                no_history: 'No simulation history',
                delete_confirm: 'Delete this record?',
                delete: 'Delete',
                rounds: 'Rounds: ',
                agents_count: 'Agents: ',
                count_unit2: '',
                unnamed: 'Unnamed Simulation',
                in_progress: 'In Progress',
                completed: 'Completed',
                status_in_progress: 'In Progress',
                status_completed: 'Completed',
                no_diagram: 'No diagrams to export',
                gif_created: 'GIF script created: ',
                run_script: 'Please run the script in terminal to generate GIF',
                export_fail: 'Export failed: ',
                unknown_error: 'Unknown error',
                no_sim_to_export: 'No diagrams to export',
                llm_timeout: 'LLM response timeout',
                retry: 'Retry',
                switch_en: '🌐 中文',
                parse_fail: '解析失败：',
                required_fields: '姓名和势力为必填项',
                unknown_default: '未知',
                neutral_default: '中立',
                self_preservation: '自保',
                user_added: '用户手动添加',
                escalate: '🔥 升级局势',
                secret_label: '秘密',
                alliance_req_label: '🤝 联盟请求',
                analysis_label: '📊 局势分析',
                step_label: '步 ',
                render_fail: '⚠️ 图表渲染失败，显示原始代码',
                delete_fail: '删除失败：',
                report_gen_fail: '报告生成失败: ',
                report_gen_error: '报告生成出错: '
            }
        };
        
        let currentLang = 'zh';
        
        function _(key) {
            return i18n[currentLang][key] || key;
        }
        
        function toggleLanguage() {
            currentLang = currentLang === 'zh' ? 'en' : 'zh';
            document.getElementById('lang-switch-btn').textContent = i18n[currentLang].switch_en;
            document.documentElement.lang = currentLang === 'zh' ? 'zh-CN' : 'en';
            applyLanguage();
        }
        
        function applyLanguage() {
            // 1. 静态 data-i18n 元素
            document.querySelectorAll('[data-i18n]').forEach(el => {
                const key = el.getAttribute('data-i18n');
                if (i18n[currentLang][key]) {
                    el.textContent = i18n[currentLang][key];
                }
            });
            
            // 2. data-i18n-placeholder
            document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
                const key = el.getAttribute('data-i18n-placeholder');
                if (i18n[currentLang][key]) {
                    el.placeholder = i18n[currentLang][key];
                }
            });
            
            // 3. data-i18n-html
            document.querySelectorAll('[data-i18n-html]').forEach(el => {
                const key = el.getAttribute('data-i18n-html');
                if (i18n[currentLang][key]) {
                    el.textContent = i18n[currentLang][key];
                }
            });
            
            // 4. 重新渲染动态列表（如历史记录、联盟列表等）
            if (allianceHistory.length > 0) updateAlliancesPanel();
            if (currentStakeholders.length > 0) renderStakeholdersList();
            updateSelectedCount();
        }
        
        // 初始化 Mermaid
        mermaid.initialize({ startOnLoad: false, theme: 'dark', securityLevel: 'loose' });
        
        let currentScene = '';
        let currentStakeholders = [];
        let currentFactionRelations = [];
        let sessionId = 'sess_' + Date.now();
        let evtSource = null;
        let isPaused = false;
        let dialogueHistory = [];
        let allianceHistory = [];
        let diagramCodes = [];
        let currentDiagramIndex = 0;
        let isPlaying = false;
        let playInterval = null;
        let diagramZoom = 1.2;
        let diagramOffsetX = 0;
        let diagramOffsetY = 0;
        let isDragging = false;
        let dragStartX = 0;
        let dragStartY = 0;
        
        // ==================== 推演图缩放控制 ====================
        
        function zoomIn() {
            diagramZoom = Math.min(diagramZoom + 0.2, 3.0);
            applyDiagramTransform();
        }
        
        function zoomOut() {
            diagramZoom = Math.max(diagramZoom - 0.2, 0.3);
            applyDiagramTransform();
        }
        
        function resetZoom() {
            diagramZoom = 1.0;
            diagramOffsetX = 0;
            diagramOffsetY = 0;
            applyDiagramTransform();
        }
        
        function applyDiagramTransform() {
            const diagram = document.querySelector('#theater-diagram svg') || document.querySelector('#diagram-container .mermaid');
            if (diagram) {
                diagram.style.transform = 'translate(' + diagramOffsetX + 'px, ' + diagramOffsetY + 'px) scale(' + diagramZoom + ')';
                diagram.style.transformOrigin = 'center center';
            }
            document.getElementById('zoom-level').textContent = Math.round(diagramZoom * 100) + '%';
        }
        
        // 鼠标滚轮缩放
        document.getElementById('diagram-container').addEventListener('wheel', function(e) {
            e.preventDefault();
            const delta = e.deltaY > 0 ? -0.1 : 0.1;
            diagramZoom = Math.max(0.3, Math.min(3.0, diagramZoom + delta));
            applyDiagramTransform();
        });
        
        // 拖拽平移
        document.getElementById('diagram-container').addEventListener('mousedown', function(e) {
            isDragging = true;
            dragStartX = e.clientX - diagramOffsetX;
            dragStartY = e.clientY - diagramOffsetY;
            e.preventDefault();
        });
        
        document.addEventListener('mousemove', function(e) {
            if (isDragging) {
                diagramOffsetX = e.clientX - dragStartX;
                diagramOffsetY = e.clientY - dragStartY;
                applyDiagramTransform();
            }
        });
        
        document.addEventListener('mouseup', function() {
            isDragging = false;
        });
        
        // ==================== 场景解析 ====================
        
        async function parseScene() {
            const btn = document.getElementById('parse-btn');
            const status = document.getElementById('parse-status');
            const text = document.getElementById('scene-text').value.trim();
            const manualBg = document.getElementById('manual-background').value.trim();
            
            if (!text) {
                status.innerHTML = '<div class="status-bar error">' + _('no_scene') + '</div>';
                return;
            }
            
            btn.disabled = true;
            status.innerHTML = '<div class="status-bar info">' + _('parsing') + '</div>';
            
            try {
                const resp = await fetch('/api/parse', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({text: text, background: manualBg})
                });
                const data = await resp.json();
                
                if (data.error) {
                    status.innerHTML = '<div class="status-bar error">' + data.error + '</div>';
                } else {
                    currentScene = data.scene;
                    currentStakeholders = data.stakeholders || [];
                    currentFactionRelations = data.faction_relations || [];
                    
                    const bgDiv = document.getElementById('background-info');
                    const bgContent = document.getElementById('background-content');
                    if (data.background) {
                        bgContent.textContent = data.background;
                        bgDiv.classList.remove('hidden');
                    } else {
                        bgDiv.classList.add('hidden');
                    }
                    
                    renderStakeholdersList();
                    
                    document.getElementById('stakeholders-panel').classList.remove('hidden');
                    status.innerHTML = '<div class="status-bar success">✅ ' + _('core_parties') + ' <b>' + data.total_stakeholders + '</b> ' + _('count_unit') + '<br>' + _('reason') + '</div>';
                    document.getElementById('confirm-btn').disabled = false;
                    updateSelectedCount();
                }
            } catch (e) {
                status.innerHTML = '<div class="status-bar error">' + _('parse_fail') + e.message + '</div>';
            } finally {
                btn.disabled = false;
            }
        }
        
        function renderStakeholdersList() {
            const listDiv = document.getElementById('stakeholders-list');
            const core = currentStakeholders.filter(s => s.layer === 'core');
            const suggested = currentStakeholders.filter(s => s.layer === 'suggested');
            const custom = currentStakeholders.filter(s => s.layer === 'custom');
            
            let html = '';
            if (core.length > 0) {
                html += '<div class="layer-header core">' + _('core_parties') + '</div>';
                html += core.map((s, idx) => renderCard(s, currentStakeholders.indexOf(s))).join('');
            }
            if (suggested.length > 0) {
                html += '<div class="layer-header suggested">' + _('su_suggested') + '</div>';
                html += suggested.map((s, idx) => renderCard(s, currentStakeholders.indexOf(s))).join('');
            }
            if (custom.length > 0) {
                html += '<div class="layer-header custom">' + _('custom') + '</div>';
                html += custom.map((s, idx) => renderCard(s, currentStakeholders.indexOf(s))).join('');
            }
            listDiv.innerHTML = html;
        }
        
        function renderCard(s, idx) {
            const isSelected = s.selected !== false;
            const layerLabel = s.layer === 'core' ? _('core') : (s.layer === 'suggested' ? _('su_label') : _('custom_label'));
            return '<div class="stakeholder-card ' + (isSelected ? '' : 'unselected') + '" id="card-' + idx + '">' +
                '<div style="flex:1;">' +
                '<h4>' + s.name +
                '<span class="layer-tag ' + (s.layer || 'core') + '">' + layerLabel + '</span>' +
                '<span class="priority-tag priority-' + (s.reaction_priority || 3) + '">' + _('priority') + (s.reaction_priority || 3) + '</span>' +
                '</h4>' +
                '<p><span style="color:#a78bfa;">[' + s.faction + ']</span> ' + (s.title || '') + '</p>' +
                '<p style="color:#aaa;margin-top:3px;">' + _('position') + s.stance + '</p>' +
                '<div class="meta">' + _('core_interest') + s.interest + '</div>' +
                (s.reason ? '<div class="reason">' + _('reason') + ' ' + s.reason + '</div>' : '') +
                '</div>' +
                '<div>' +
                '<button class="toggle-btn ' + (isSelected ? 'remove' : '') + '" id="toggle-' + idx + '" onclick="toggleStakeholder(' + idx + ')">' + (isSelected ? _('remove') : _('restore')) + '</button>' +
                '</div>' +
                '</div>';
        }
        
        function toggleStakeholder(idx) {
            currentStakeholders[idx].selected = !currentStakeholders[idx].selected;
            const card = document.getElementById('card-' + idx);
            const btn = document.getElementById('toggle-' + idx);
            const isSelected = currentStakeholders[idx].selected;
            
            if (isSelected) {
                card.classList.remove('unselected');
                btn.textContent = _('remove');
                btn.classList.add('remove');
            } else {
                card.classList.add('unselected');
                btn.textContent = _('restore');
                btn.classList.remove('remove');
            }
            updateSelectedCount();
        }
        
        function addStakeholder() {
            const name = document.getElementById('new-name').value.trim();
            const faction = document.getElementById('new-faction').value.trim();
            const title = document.getElementById('new-title').value.trim();
            const stance = document.getElementById('new-stance').value.trim();
            const interest = document.getElementById('new-interest').value.trim();
            
            if (!name || !faction) {
                alert(_('required_fields'));
                return;
            }
            
            currentStakeholders.push({
                name: name, faction: faction, title: title || _('unknown_default'),
                stance: stance || _('neutral_default'), interest: interest || _('self_preservation'),
                reaction_priority: 3, layer: 'custom', selected: true,
                reason: _('user_added')
            });
            renderStakeholdersList();
            updateSelectedCount();
            
            document.getElementById('new-name').value = '';
            document.getElementById('new-faction').value = '';
            document.getElementById('new-title').value = '';
            document.getElementById('new-stance').value = '';
            document.getElementById('new-interest').value = '';
        }
        
        function updateSelectedCount() {
            document.getElementById('selected-count').textContent = 
                currentStakeholders.filter(s => s.selected !== false).length;
        }
        
        // ==================== 推演控制 ====================
        
        function confirmStakeholders() {
            const selected = currentStakeholders.filter(s => s.selected !== false);
            if (selected.length === 0) { alert(_('need_one')); return; }
            if (selected.length > 15) { alert(_('too_many')); return; }
            sessionId = 'sess_' + Date.now();
            startSimulation(selected);
        }
        
        function startSimulation(stakeholders) {
            const btn = document.getElementById('confirm-btn');
            btn.disabled = true;
            
            // 重置状态
            dialogueHistory = [];
            allianceHistory = [];
            diagramCodes = [];
            currentDiagramIndex = 0;
            document.getElementById('dialogue-stream').innerHTML = '';
            document.getElementById('pause-panel').classList.add('hidden');
            var np = document.getElementById('narrative-panel');
            if (np) np.classList.add('hidden');
            isPaused = false;
            
            const params = new URLSearchParams();
            params.set('scene', currentScene);
            params.set('stakeholders', JSON.stringify(stakeholders));
            params.set('action', 'start');
            params.set('session_id', sessionId);
            
            connectSSE(params);
        }
        
        function continueSimulation() {
            document.getElementById('pause-panel').classList.add('hidden');
            isPaused = false;
            
            const params = new URLSearchParams();
            params.set('action', 'continue');
            params.set('session_id', sessionId);
            
            connectSSE(params);
        }
        
        function connectSSE(params) {
            if (evtSource) evtSource.close();
            
            evtSource = new EventSource('/api/simulate?' + params.toString());
            
            evtSource.onmessage = function(e) {
                const msg = JSON.parse(e.data);
                if (msg.type === 'close') return;
                handleEvent(msg);
            };
            
            evtSource.onerror = function() {
                evtSource.close();
            };
        }
        
        // ==================== 事件处理 ====================
        
        function handleEvent(msg) {
            const d = msg.data || {};
            const type = msg.type;
            
            switch(type) {
                case 'start':
                    addDialogueEntry('system', 'system', _('sim_start') + d.scene, 'info');
                    addDialogueEntry('system', 'system', _('agents') + (d.agents || []).map(a => a.faction + _('faction_delimiter') + a.name).join('、'), 'info');
                    break;
                    
                case 'round_start':
                    addRoundMarker(d.round);
                    break;
                    
                case 'agent_turn_start':
                    addDialogueEntry('system', d.faction + _('faction_delimiter') + d.name, 
                        _('thinking') + ' ' + d.name + '（' + d.faction + '）' + _('turn_suffix'), 'turn_start');
                    break;
                    
                case 'agent_public_speech':
                    dialogueHistory.push({
                        speaker: d.name, faction: d.faction, content: d.content,
                        emotion: d.emotion, inner_monologue: d.inner_monologue,
                        will_escalate: d.will_escalate, new_stance: d.new_stance,
                        round: d.round, type: 'public'
                    });
                    addPublicSpeech(d);
                    break;
                    
                case 'agent_secret_action':
                    dialogueHistory.push({
                        speaker: d.name, faction: d.faction, content: d.content,
                        target: d.target, action_type: d.action_type,
                        round: d.round, type: 'secret'
                    });
                    addSecretAction(d);
                    break;
                    
                case 'alliance_requested':
                    allianceHistory.push({
                        initiator: d.initiator, target: d.target,
                        type: d.alliance_type, terms: d.terms, status: 'pending'
                    });
                    addAllianceRequest(d);
                    break;
                    
                case 'alliance_responded':
                    addAllianceResponse(d);
                    break;
                    
                case 'diagram_updated':
                    if (d.diagram_code) {
                        diagramCodes.push({step: d.step, code: d.diagram_code});
                        currentDiagramIndex = diagramCodes.length - 1;
                        renderDiagram(d.diagram_code, d.step);
                    }
                    break;
                    
                case 'analysis_start':
                    addDialogueEntry('system', 'system', '📊 ' + _('situation_analysis'), 'info');
                    break;
                    
                case 'situation_evolve':
                    addAnalysis(d.analysis, d.round);
                    break;
                    
                case 'pause_summary':
                    showPausePanel(d);
                    isPaused = true;
                    break;
                    
                case 'waiting':
                    addDialogueEntry('system', 'system', _('waiting_user'), 'info');
                    break;
                    
                case 'resume':
                    addDialogueEntry('system', 'system', _('resume_prefix') + ' ' + d.round + ' ' + _('resume_suffix'), 'info');
                    break;
                    
                case 'agent_error':
                    addDialogueEntry('system', d.name, 
                        _('agent_error') + ' ' + d.name + ' ' + _('error_thinking') + (d.error || _('unknown_error')) + (d.is_timeout ? ' ' + _('timeout_suffix') : ''), 'error');
                    break;
                    
                case 'error':
                    addDialogueEntry('system', 'system', _('general_error') + d.message, 'error');
                    break;
                    
                default:
                    console.log('Unhandled event type:', type, d);
                    break;
            }
        }
        
        // ==================== 对话展示 ====================
        
        function addRoundMarker(round) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry round-marker';
            div.innerHTML = '<span>===== ' + _('round_prefix') + ' ' + round + ' ' + _('round_suffix') + ' =====</span>';
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
        }
        
        function addPublicSpeech(d) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry';
            
            let badges = '';
            if (d.will_escalate) badges += '<span class="escalate-badge">' + _('escalate') + '</span>';
            if (d.new_stance) badges += '<span class="stance-change">🔄 ' + d.new_stance + '</span>';
            
            div.innerHTML = 
                '<div class="speaker">' +
                '<span class="speaker-name">' + d.name + '</span>' +
                '<span class="speaker-faction">[' + d.faction + ']</span>' +
                '<span class="speaker-emotion">' + d.emotion + '</span>' +
                badges +
                '</div>' +
                '<div class="content">' + d.content + '</div>' +
                (d.inner_monologue ? '<div class="inner-mono">💭 ' + d.inner_monologue + '</div>' : '');
            
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
        }
        
        function addSecretAction(d) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry';
            div.style.opacity = '0.7';
            div.innerHTML = 
                '<div class="speaker">' +
                '<span class="speaker-name">' + d.name + '</span>' +
                '<span class="secret-badge">🔒 ' + _('secret_label') + ' ' + d.action_type + '</span>' +
                '<span style="color:#666;font-size:0.85em;"> → ' + d.target + '</span>' +
                '</div>' +
                '<div class="content" style="color:#a78bfa;">' + d.content + '</div>';
            
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
            
            // 添加到秘密标签页
            updateSecretsPanel(d);
        }
        
        function addAllianceRequest(d) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry';
            div.innerHTML = 
                '<div class="speaker">' +
                '<span class="speaker-name">' + d.initiator + '</span>' +
                '<span class="secret-badge">' + _('alliance_req_label') + '</span>' +
                '<span style="color:#666;font-size:0.85em;"> → ' + d.target + '</span>' +
                '</div>' +
                '<div class="content" style="color:#34d399;">' + d.terms + '</div>';
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
            updateAlliancesPanel();
        }
        
        function addAllianceResponse(d) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry';
            const icon = d.decision === 'accept' ? '✅' : '❌';
            const color = d.decision === 'accept' ? '#34d399' : '#f87171';
            div.innerHTML = 
                '<div class="speaker">' +
                '<span class="speaker-name">' + d.responder + '</span>' +
                '<span style="color:' + color + ';font-size:0.85em;">' + icon + ' ' + d.decision + '</span>' +
                '</div>' +
                '<div class="content" style="color:' + color + ';">' + d.reason + '</div>';
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
            updateAlliancesPanel();
        }
        
        function addAnalysis(analysis, round) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry analysis';
            div.innerHTML = 
                '<div class="speaker">' + _('analysis_label') + '</div>' +
                '<div class="content">' + analysis + '</div>';
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
        }
        
        function addDialogueEntry(type, actor, content, style) {
            const stream = document.getElementById('dialogue-stream');
            const div = document.createElement('div');
            div.className = 'dialogue-entry';
            
            let color = '#aaa';
            if (style === 'error') color = '#f87171';
            else if (style === 'warning') color = '#fbbf24';
            else if (style === 'success') color = '#34d399';
            else if (style === 'info') color = '#888';
            
            div.innerHTML = '<span style="color:' + color + ';">' + content + '</span>';
            stream.appendChild(div);
            stream.scrollTop = stream.scrollHeight;
        }
        
        // ==================== 联盟面板 ====================
        
        function updateAlliancesPanel() {
            const list = document.getElementById('alliances-list');
            if (allianceHistory.length === 0) {
                list.innerHTML = '<p style="color:#666;">' + _('no_alliance') + '</p>';
                return;
            }
            
            list.innerHTML = allianceHistory.map(a => {
                const icon = a.type === 'secret' ? '🤫' : '🤝';
                const statusColor = a.status === 'accepted' ? '#34d399' : (a.status === 'rejected' ? '#f87171' : '#fbbf24');
                const statusText = a.status === 'accepted' ? _('alliance_accepted') : (a.status === 'rejected' ? _('alliance_rejected') : _('alliance_pending'));
                return '<div class="alliance-item">' +
                    '<span class="alliance-icon">' + icon + '</span>' +
                    '<span>' + a.initiator + ' ↔ ' + a.target + '</span>' +
                    '<span style="color:' + statusColor + ';font-size:0.8em;">' + statusText + '</span>' +
                    '</div>';
            }).join('');
        }
        
        // ==================== 秘密面板 ====================
        
        function updateSecretsPanel(d) {
            const tab = document.getElementById('tab-secrets');
            let secretsList = tab.querySelector('.secrets-list');
            if (!secretsList) {
                secretsList = document.createElement('div');
                secretsList.className = 'secrets-list';
                tab.innerHTML = '';
                tab.appendChild(secretsList);
            }
            
            const div = document.createElement('div');
            div.className = 'alliance-item';
            div.style.borderBottom = '1px solid rgba(167,139,250,0.1)';
            div.innerHTML = 
                '<span style="color:#a78bfa;">🔒</span>' +
                '<span>' + d.name + ' → ' + d.target + '</span>' +
                '<span style="color:#666;font-size:0.8em;">' + d.action_type + '</span>';
            secretsList.appendChild(div);
        }
        
        // ==================== 推演图控制 ====================
        
        async function renderDiagram(code, step) {
            const container = document.getElementById('theater-diagram');
            document.getElementById('diagram-step-info').textContent = 
                step !== undefined ? '步 ' + step : '等待开始';
            
            try {
                // 使用 mermaid.render() 生成 SVG（Mermaid 10 推荐方式）
                const id = 'mermaid-diagram-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9);
                const { svg } = await mermaid.render(id, code);
                container.innerHTML = svg;
                
                // 应用缩放
                const svgEl = container.querySelector('svg');
                if (svgEl) {
                    svgEl.style.maxWidth = '100%';
                    svgEl.style.height = 'auto';
                    applyDiagramTransform();
                }
                console.log('Mermaid rendered successfully for step', step);
            } catch (e) {
                console.error('Mermaid render error:', e);
                // 如果渲染失败，显示原始代码以便调试
                container.innerHTML = '<pre style="color:#f87171;font-size:0.8em;white-space:pre-wrap;overflow:auto;max-height:400px;">' + escapeHtml(code) + '</pre>' +
                    '<div style="color:#fbbf24;font-size:0.8em;margin-top:8px;">⚠️ 图表渲染失败，显示原始代码</div>';
            }
        }
        
        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }
        
        function prevDiagram() {
            if (currentDiagramIndex > 0) {
                currentDiagramIndex--;
                const d = diagramCodes[currentDiagramIndex];
                renderDiagram(d.code, d.step);
            }
        }
        
        function nextDiagram() {
            if (currentDiagramIndex < diagramCodes.length - 1) {
                currentDiagramIndex++;
                const d = diagramCodes[currentDiagramIndex];
                renderDiagram(d.code, d.step);
            }
        }
        
        function playDiagrams() {
            const btn = document.getElementById('play-btn');
            if (isPlaying) {
                clearInterval(playInterval);
                isPlaying = false;
                btn.textContent = '▶ 播放';
            } else {
                if (diagramCodes.length === 0) return;
                currentDiagramIndex = 0;
                isPlaying = true;
                btn.textContent = '⏸ 暂停';
                
                playInterval = setInterval(() => {
                    if (currentDiagramIndex < diagramCodes.length) {
                        const d = diagramCodes[currentDiagramIndex];
                        renderDiagram(d.code, d.step);
                        currentDiagramIndex++;
                    } else {
                        clearInterval(playInterval);
                        isPlaying = false;
                        btn.textContent = '▶ 播放';
                    }
                }, 2000);
            }
        }
        
        async function exportGIF() {
            if (diagramCodes.length === 0) {
                alert(_('no_sim_to_export'));
                return;
            }
            
            // 调用后端生成 GIF 脚本
            try {
                const resp = await fetch('/api/gif/' + sessionId, {method: 'POST'});
                console.log('GIF export response status:', resp.status);
                console.log('GIF export response content-type:', resp.headers.get('content-type'));
                
                const contentType = resp.headers.get('content-type') || '';
                if (!contentType.includes('application/json')) {
                    const text = await resp.text();
                    console.error('GIF export non-JSON response:', text.substring(0, 200));
                    alert(_('export_fail') + '非 JSON 响应 (HTTP ' + resp.status + ')');
                    return;
                }
                
                const data = await resp.json();
                if (data.success) {
                    alert(_('gif_created') + data.script_path + '\n' + _('run_script'));
                } else {
                    alert(_('export_fail') + (data.error || data.message || _('unknown_error')));
                }
            } catch (e) {
                console.error('GIF export error:', e);
                alert(_('export_fail') + e.message);
            }
        }
        
        // ==================== 标签页切换 ====================
        
        function switchTab(tabName) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
            
            event.target.classList.add('active');
            document.getElementById('tab-' + tabName).classList.add('active');
        }
        
        // ==================== 暂停面板 ====================
        
        function showPausePanel(data) {
            const panel = document.getElementById('pause-panel');
            const summaryText = document.getElementById('summary-text');
            
            panel.classList.remove('hidden');
            summaryText.textContent = data.summary || _('waiting');
            
            // 联盟摘要
            const allianceDiv = document.getElementById('alliance-summary');
            if (data.alliances && data.alliances.length > 0) {
                allianceDiv.innerHTML = '<h5 style="color:#a78bfa;margin-bottom:8px;">' + _('current_alliance') + '</h5>' +
                    data.alliances.map(a => 
                        '<span style="display:inline-block;background:rgba(52,211,153,0.15);padding:4px 12px;border-radius:6px;margin:3px;font-size:0.85em;">' +
                        (a.alliance_type === 'secret' ? '🤫' : '🤝') + ' ' + a.initiator + ' ↔ ' + a.target +
                        '</span>'
                    ).join('');
            } else {
                allianceDiv.innerHTML = '';
            }
            
            panel.scrollIntoView({ behavior: 'smooth' });
        }
        
        // ==================== 结束推演 ====================
        
        async function endSimulation() {
            console.log('结束推演被点击');
            if (evtSource) {
                evtSource.close();
                evtSource = null;
            }
            if (playInterval) {
                clearInterval(playInterval);
                playInterval = null;
            }
            
            document.getElementById('pause-panel').classList.add('hidden');
            document.getElementById('confirm-btn').disabled = false;
            
            // 显示报告类型选择面板
            document.getElementById('report-type-panel').classList.remove('hidden');
            document.getElementById('report-type-panel').scrollIntoView({ behavior: 'smooth' });
            
            // 在后台保存进度（不阻塞UI）
            try {
                await fetch('/api/save_progress', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({session_id: sessionId})
                });
            } catch (e) {
                console.error('保存进度失败:', e);
            }
        }
        
        // ==================== 历史记录 ====================
        
        async function loadHistory() {
            const resp = await fetch('/api/history');
            const data = await resp.json();
            
            const listDiv = document.getElementById('history-list');
            const history = data.history || [];
            
            if (history.length === 0) {
                listDiv.innerHTML = '<p style="color:#888;text-align:center;padding:20px;">' + _('no_history') + '</p>';
            } else {
                listDiv.innerHTML = history.map((h, idx) => {
                    const statusTag = h.status === _('status_in_progress')
                        ? '<span style="display:inline-block;background:rgba(251,191,36,0.2);color:#fbbf24;padding:2px 8px;border-radius:4px;font-size:0.7em;margin-left:8px;">' + _('in_progress') + '</span>'
                        : '<span style="display:inline-block;background:rgba(52,211,153,0.2);color:#34d399;padding:2px 8px;border-radius:4px;font-size:0.7em;margin-left:8px;">' + _('completed') + '</span>';
                    return '<div class="history-item" onclick="viewHistory(\'' + (h.simulation_id || '') + '\')">' +
                        '<button class="delete-btn" onclick="event.stopPropagation();deleteHistory(\'' + (h.simulation_id || '') + '\')">' + _('delete') + '</button>' +
                        '<h5>' + (h.scene || _('unnamed')) + statusTag + '</h5>' +
                        '<p>' + _('rounds') + (h.rounds || 0) + ' | ' + _('agents_count') + (h.agent_count || 0) + _('count_unit2') + ' | ' + (h.saved_at || '') + '</p>' +
                        '</div>';
                }).join('');
            }
            
            document.getElementById('input-panel').classList.add('hidden');
            document.getElementById('stakeholders-panel').classList.add('hidden');
            document.getElementById('history-panel').classList.remove('hidden');
        }
        
        function showInputPanel() {
            document.getElementById('history-panel').classList.add('hidden');
            document.getElementById('input-panel').classList.remove('hidden');
            if (currentStakeholders.length > 0) {
                document.getElementById('stakeholders-panel').classList.remove('hidden');
            }
        }
        
        async function deleteHistory(simulationId) {
            if (!simulationId) return;
            if (!confirm(_('delete_confirm'))) return;
            const resp = await fetch('/api/history/' + simulationId, {method: 'DELETE'});
            const data = await resp.json();
            if (data.success) loadHistory();
            else alert('删除失败：' + data.error);
        }
        
        async function viewHistory(simulationId) {
            if (!simulationId) return;
            const resp = await fetch('/api/history/' + simulationId);
            const data = await resp.json();
            
            if (data.narrative) {
                document.getElementById('report-content').textContent = data.narrative;
                document.getElementById('report-display-panel').classList.remove('hidden');
                document.getElementById('report-display-panel').scrollIntoView({ behavior: 'smooth' });
            }
        }
        
        let selectedReportType = 'narrative';
        let currentReport = '';
        
        // ==================== 报告类型选择 ====================
        
        function selectReportType(btn) {
            document.querySelectorAll('.report-type-btn').forEach(b => b.classList.remove('selected'));
            btn.classList.add('selected');
            selectedReportType = btn.dataset.type;
        }
        
        async function generateSelectedReport() {
            const panel = document.getElementById('report-type-panel');
            panel.querySelector('.report-panel').innerHTML = '<div style="text-align:center;padding:40px;"><p style="font-size:1.2em;color:#e94560;">✨ 正在生成报告...</p><p style="color:#888;margin-top:10px;">AI 正在整理推演素材，请稍候</p></div>';
            
            try {
                const resp = await fetch('/api/report', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({session_id: sessionId, report_type: selectedReportType})
                });
                
                const data = await resp.json();
                
                if (data.success) {
                    currentReport = data.report;
                    displayReport(currentReport, selectedReportType);
                    panel.classList.add('hidden');
                    document.getElementById('report-display-panel').classList.remove('hidden');
                    document.getElementById('report-display-panel').scrollIntoView({ behavior: 'smooth' });
                } else {
                    alert('报告生成失败: ' + (data.error || '未知错误'));
                    panel.classList.add('hidden');
                }
            } catch (e) {
                alert('报告生成出错: ' + e.message);
                panel.classList.add('hidden');
            }
        }
        
        function skipReport() {
            document.getElementById('report-type-panel').classList.add('hidden');
        }
        
        function displayReport(report, type) {
            const contentDiv = document.getElementById('report-content');
            const typeNames = {
                'narrative': '📖 故事叙事',
                'report': '📋 正式报告',
                'brief': '📌 简报摘要',
                'timeline': '⏱️ 时间线',
                'analysis': '🔍 深度分析'
            };
            document.getElementById('report-type-label').textContent = typeNames[type] || type;
            
            // 简单的 Markdown 渲染
            let html = report
                .replace(/# (.*)/g, '<h1 style="color:#e94560;font-size:1.5em;margin:20px 0 10px;">$1</h1>')
                .replace(/## (.*)/g, '<h2 style="color:#fbbf24;font-size:1.2em;margin:15px 0 8px;">$1</h2>')
                .replace(/### (.*)/g, '<h3 style="color:#a78bfa;font-size:1.05em;margin:10px 0 6px;">$1</h3>')
                .replace(/\*\*(.*?)\*\*/g, '<strong style="color:#fff;">$1</strong>')
                .replace(/\*(.*?)\*/g, '<em style="color:#aaa;">$1</em>')
                .replace(/> (.*)/g, '<blockquote style="border-left:3px solid #e94560;padding-left:10px;margin:8px 0;color:#ccc;">$1</blockquote>')
                .replace(/- (.*)/g, '<li style="margin:4px 0;color:#ddd;">$1</li>')
                .replace(/\n/g, '<br>');
            
            contentDiv.innerHTML = html;
        }
        
        function downloadReport() {
            if (!currentReport) return;
            const blob = new Blob([currentReport], {type: 'text/markdown'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `推演报告_${selectedReportType}_${new Date().toISOString().slice(0,10)}.md`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }
        
        function regenerateReport() {
            document.getElementById('report-display-panel').classList.add('hidden');
            document.getElementById('report-type-panel').classList.remove('hidden');
            document.getElementById('report-type-panel').scrollIntoView({ behavior: 'smooth' });
        }
    </script>
</body>
</html>
"""

if __name__ == '__main__':
    print('See Why 推演剧场 v4.5 启动中...')
    print('访问 http://localhost:7865')
    app.run(host='0.0.0.0', port=7865, threaded=True)
