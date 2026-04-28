# scene_analyzer.py - 场景分析器
import json
import re
from llm import call_llm, call_llm_with_timeout

_LOG_DEBUG = True

def _log(msg: str):
    if _LOG_DEBUG:
        print(f"[SceneAnalyzer] {msg}")

def search_event_background(scene: str) -> str:
    """搜索事件背景信息 - 使用多种方式尝试真实搜索"""
    _log(f"开始搜索事件背景: {scene[:50]}...")
    
    # 使用 LLM 提取搜索关键词
    system = "你是一个搜索关键词提取专家。请从用户描述的事件中提取2-3个最相关的搜索关键词，用于搜索该事件的历史背景。只输出关键词，用逗号分隔。"
    keywords_raw = call_llm(system, f"事件描述：{scene}\n\n请提取搜索关键词。", temperature=0.3, timeout=20)
    
    keywords = [k.strip() for k in keywords_raw.replace('，', ',').split(',') if k.strip()]
    if not keywords:
        keywords = [scene[:20]]
    
    search_query = ' '.join(keywords[:3])
    _log(f"提取关键词: {keywords} -> 搜索: {search_query}")
    
    # 方式0: 使用 Playwright + 百度搜索（最高优先级，能渲染 JavaScript）
    try:
        from playwright_search import search_with_playwright
        _log("尝试 Playwright 百度搜索...")
        results = search_with_playwright(search_query, count=5)
        if results:
            background_lines = []
            for r in results[:3]:
                title = r.get('title', '')
                snippet = r.get('snippet', '')
                if title:
                    background_lines.append(f"- {title}: {snippet}")
            if background_lines:
                background = '\n'.join(background_lines)
                _log(f"Playwright 百度搜索成功，获取 {len(background_lines)} 条结果")
                return background
    except Exception as e:
        _log(f"Playwright 搜索失败: {e}")
    
    # 方式1: 使用 duckduckgo_search (DDGS)
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(search_query, max_results=5))
            if results:
                background_lines = []
                for r in results[:3]:
                    title = r.get('title', '')
                    body = r.get('body', '')
                    if title and body:
                        background_lines.append(f"- {title}: {body}")
                
                if background_lines:
                    background = '\n'.join(background_lines)
                    _log(f"DuckDuckGo 搜索成功，获取 {len(background_lines)} 条结果")
                    return background
    except Exception as e:
        _log(f"DuckDuckGo 搜索失败: {e}")
    
    # 方式2: 使用 OpenClaw 的 web_search 工具 (如果可用)
    try:
        import subprocess
        result = subprocess.run(
            ['python', '-c', 
             f'import json; from web_search import search; r=search("{search_query}", count=3); print(json.dumps(r, ensure_ascii=False))'],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0 and result.stdout.strip():
            import json
            results = json.loads(result.stdout.strip())
            if results:
                background_lines = []
                for r in results[:3]:
                    if isinstance(r, dict):
                        title = r.get('title', '')
                        snippet = r.get('snippet', '')
                        if title and snippet:
                            background_lines.append(f"- {title}: {snippet}")
                if background_lines:
                    _log(f"web_search 工具搜索成功")
                    return '\n'.join(background_lines)
    except Exception as e:
        _log(f"web_search 工具不可用: {e}")
    
    # 方式3: 直接 requests 请求 DuckDuckGo HTML
    try:
        import requests
        from html.parser import HTMLParser
        
        url = f"https://html.duckduckgo.com/html/?q={requests.utils.quote(search_query)}"
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        resp = requests.get(url, headers=headers, timeout=15)
        
        if resp.status_code == 200:
            # 简单提取结果标题和摘要
            html = resp.text
            results = []
            # 提取 class="result__title" 和 class="result__snippet"
            import re
            titles = re.findall(r'class="result__title"[^>]*>.*?<a[^>]*>(.*?)</a>', html, re.DOTALL)
            snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</div>', html, re.DOTALL)
            
            background_lines = []
            for i in range(min(3, len(titles))):
                title = re.sub(r'<[^>]+>', '', titles[i]).strip()
                snippet = re.sub(r'<[^>]+>', '', snippets[i]).strip() if i < len(snippets) else ''
                if title:
                    background_lines.append(f"- {title}: {snippet}")
            
            if background_lines:
                _log(f"DuckDuckGo HTML 搜索成功")
                return '\n'.join(background_lines)
    except Exception as e:
        _log(f"DuckDuckGo HTML 搜索失败: {e}")
    
    _log("所有搜索方式均失败，使用 LLM 知识")
    # Fallback: 使用 LLM 提供背景知识
    system = "你是一个历史知识专家。请简要介绍以下事件的历史背景和关键信息（200字以内）。"
    background = call_llm(system, f"事件：{scene}\n\n请介绍背景。", temperature=0.5, timeout=20)
    if not background.startswith('[错误：'):
        return background[:500]
    
    return ""

def analyze_scene(scene: str, manual_background: str = "") -> dict:
    """
    分析场景：
    1. 搜索事件背景（或接受手动输入的背景）
    2. 推断利益相关方
    3. 返回结构化数据
    """
    # 1. 获取背景：优先使用手动输入的，否则尝试搜索
    if manual_background.strip():
        background = manual_background.strip()
        _log(f"使用手动输入的背景: {background[:100]}...")
    else:
        background = search_event_background(scene)
        if not background:
            _log("网络搜索无结果，使用 LLM 知识补充")
    
    # 2. 先尝试关键词快速匹配
    scene_lower = scene.lower()
    quick_match = _quick_keyword_match(scene_lower)
    
    if quick_match:
        _log(f"关键词快速匹配成功: {len(quick_match)} 个角色")
        return _build_result(scene, quick_match, background)
    
    # 3. LLM 推断利益相关方
    _log("使用 LLM 推断利益相关方...")
    
    system = '''你是一个历史战略分析专家。用户描述了一个改变历史走向的重大事件。

请你分两层分析利益相关方：

【第一层：核心相关方】
- 直接参与事件的人物
- 事件的直接决策者、执行者、受害者

【第二层：溯补充建议】
- 间接受影响的势力代表
- 可能借机行动的第三方
- 事件后续连锁反应中会卷入的人物

严格要求：
1. 必须输出有效的 JSON 格式
2. core_stakeholders 至少包含2个角色
3. suggested_stakeholders 至少包含3个角色
4. 每个角色必须有 name, faction, title, stance, interest, reaction_priority, layer 字段
5. suggested 层必须有 reason 字段

输出格式示例：
{"event_summary":"事件总结","core_stakeholders":[{"name":"关羽","faction":"蜀汉","title":"汉寿亭侯","stance":"执行军令","interest":"完成任务","reaction_priority":1,"layer":"core"}],"suggested_stakeholders":[{"name":"曹丕","faction":"曹魏","title":"世子","stance":"继承者","interest":"争夺继承权","reaction_priority":2,"layer":"suggested","reason":"曹操死后将成为继承人"}]}'''
    
    user = f"事件描述：\n{scene}\n"
    if background:
        user += f"\n事件背景（来自网络搜索）：\n{background}\n"
    user += "\n请分层分析所有利益相关方，严格按照 JSON 格式输出。"
    
    raw = call_llm(system, user, temperature=0.7, timeout=60)
    _log(f"LLM 返回: {raw[:200]}...")
    
    if raw.startswith('[错误：'):
        _log(f"LLM 调用失败，使用 fallback")
        return _fallback_stakeholders(scene, background)
    
    json_match = re.search(r'\{.*\}', raw, re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group())
            core = data.get('core_stakeholders', [])
            suggested = data.get('suggested_stakeholders', [])
            _log(f"成功解析 JSON: core={len(core)}, suggested={len(suggested)}")
            if len(core) >= 2 and len(suggested) >= 2:
                return _build_result(scene, core + suggested, background)
        except json.JSONDecodeError as e:
            _log(f"JSON 解析失败: {e}")
    
    return _fallback_stakeholders(scene, background)

def _build_result(scene: str, stakeholders: list, background: str) -> dict:
    """构建返回结果"""
    half = max(2, len(stakeholders) // 2)
    core = stakeholders[:half]
    suggested = stakeholders[half:]
    
    for s in core:
        s['layer'] = 'core'
        s['selected'] = True
        if 'interest' not in s:
            s['interest'] = '自保'
    for s in suggested:
        s['layer'] = 'suggested'
        s['selected'] = True
        if 'reason' not in s:
            s['reason'] = '系统推断的关联角色'
        if 'interest' not in s:
            s['interest'] = '观望自保'
    
    # 推断势力关系
    factions = list(set(s['faction'] for s in stakeholders if 'faction' in s))
    faction_relations = _infer_faction_relations(factions)
    
    return {
        'scene': scene,
        'event_summary': scene[:80],
        'background': background,
        'core_stakeholders': core,
        'suggested_stakeholders': suggested,
        'total_stakeholders': len(stakeholders),
        'factions': factions,
        'faction_relations': faction_relations
    }

def _infer_faction_relations(factions: list) -> list:
    """推断势力之间的关系"""
    _FACTION_RELATIONS = {
        '蜀汉': {'曹魏': '敌对', '东吴': '临时联盟', '西凉': '中立'},
        '曹魏': {'蜀汉': '敌对', '东吴': '敌对', '西凉': '敌对'},
        '东吴': {'蜀汉': '临时联盟', '曹魏': '敌对', '西凉': '中立'},
        '西凉': {'曹魏': '复仇'},
        '汉军': {'楚军': '敌对'},
        '楚军': {'汉军': '敌对'},
        '燕国': {'秦国': '敌对'},
        '秦国': {'燕国': '敌对'},
        '唐军': {'唐朝': '隶属'},
        '唐朝': {'唐军': '统领'}
    }
    
    relations = []
    seen = set()
    for i, f1 in enumerate(factions):
        for f2 in factions[i+1:]:
            if (f1, f2) in seen or (f2, f1) in seen:
                continue
            seen.add((f1, f2))
            rel = _FACTION_RELATIONS.get(f1, {}).get(f2, '中立')
            if rel != '中立':
                relations.append({'from': f1, 'to': f2, 'relation': rel})
    return relations

def _quick_keyword_match(scene_lower: str) -> list:
    """关键词快速匹配"""
    if any(k in scene_lower for k in ['华容道', '关羽', '曹操', '赤壁', '斩杀曹操']):
        return [
            {"name": "关羽", "faction": "蜀汉", "title": "汉寿亭侯", "stance": "执行军令", "interest": "完成任务", "reaction_priority": 1},
            {"name": "曹操", "faction": "曹魏", "title": "魏王", "stance": "败逃者", "interest": "保住性命", "reaction_priority": 1},
            {"name": "张辽", "faction": "曹魏", "title": "五子良将", "stance": "护主者", "interest": "保护曹操", "reaction_priority": 2},
            {"name": "诸葛亮", "faction": "蜀汉", "title": "军师", "stance": "布局者", "interest": "天下大势", "reaction_priority": 2},
            {"name": "刘备", "faction": "蜀汉", "title": "汉中王", "stance": "受益者", "interest": "扩张势力", "reaction_priority": 3},
            {"name": "孙权", "faction": "东吴", "title": "吴王", "stance": "观望者", "interest": "趁机北上", "reaction_priority": 3},
            {"name": "周瑜", "faction": "东吴", "title": "大都督", "stance": "战略家", "interest": "击败曹操", "reaction_priority": 3},
            {"name": "曹丕", "faction": "曹魏", "title": "世子", "stance": "继承者", "interest": "争夺继承权", "reaction_priority": 2},
            {"name": "荀彧", "faction": "曹魏", "title": "谋士", "stance": "忠臣", "interest": "稳定局势", "reaction_priority": 4},
            {"name": "马超", "faction": "西凉", "title": "西凉军阀", "stance": "复仇者", "interest": "攻打曹操", "reaction_priority": 4}
        ]
    elif any(k in scene_lower for k in ['鸿门宴', '刘邦', '项羽']):
        return [
            {"name": "刘邦", "faction": "汉军", "title": "汉王", "stance": "受威胁者", "interest": "保全性命", "reaction_priority": 1},
            {"name": "项羽", "faction": "楚军", "title": "西楚霸王", "stance": "决策者", "interest": "消灭对手", "reaction_priority": 1},
            {"name": "范增", "faction": "楚军", "title": "谋士", "stance": "主杀者", "interest": "除掉刘邦", "reaction_priority": 2},
            {"name": "张良", "faction": "汉军", "title": "谋士", "stance": "保护者", "interest": "保护刘邦", "reaction_priority": 2},
            {"name": "项伯", "faction": "楚军", "title": "贵族", "stance": "调解者", "interest": "维护和平", "reaction_priority": 3},
            {"name": "樊哙", "faction": "汉军", "title": "武将", "stance": "护卫者", "interest": "保护刘邦", "reaction_priority": 3},
            {"name": "韩信", "faction": "汉军", "title": "大将", "stance": "观望者", "interest": "选择明主", "reaction_priority": 4}
        ]
    elif any(k in scene_lower for k in ['荆轲', '刺秦', '秦王', '嬴政']):
        return [
            {"name": "荆轲", "faction": "燕国", "title": "刺客", "stance": "执行者", "interest": "完成使命", "reaction_priority": 1},
            {"name": "嬴政", "faction": "秦国", "title": "秦王", "stance": "受害者", "interest": "保住性命", "reaction_priority": 1},
            {"name": "太子丹", "faction": "燕国", "title": "燕太子", "stance": "策划者", "interest": "阻止秦国", "reaction_priority": 2},
            {"name": "樊於期", "faction": "燕国", "title": "降将", "stance": "牺牲者", "interest": "复仇", "reaction_priority": 3},
            {"name": "李斯", "faction": "秦国", "title": "丞相", "stance": "保护者", "interest": "保护秦王", "reaction_priority": 2},
            {"name": "蒙恬", "faction": "秦国", "title": "大将", "stance": "追击者", "interest": "抓捕刺客", "reaction_priority": 3}
        ]
    elif any(k in scene_lower for k in ['玄武门', '李世民', '李渊']):
        return [
            {"name": "李世民", "faction": "唐军", "title": "秦王", "stance": "政变者", "interest": "夺取皇位", "reaction_priority": 1},
            {"name": "李建成", "faction": "唐军", "title": "太子", "stance": "受害者", "interest": "保住太子位", "reaction_priority": 1},
            {"name": "李元吉", "faction": "唐军", "title": "齐王", "stance": "同盟者", "interest": "支持太子", "reaction_priority": 2},
            {"name": "李渊", "faction": "唐朝", "title": "皇帝", "stance": "决策者", "interest": "稳定局势", "reaction_priority": 2},
            {"name": "长孙无忌", "faction": "唐军", "title": "谋士", "stance": "策划者", "interest": "拥立李世民", "reaction_priority": 3},
            {"name": "尉迟恭", "faction": "唐军", "title": "大将", "stance": "执行者", "interest": "支持秦王", "reaction_priority": 3},
            {"name": "魏征", "faction": "唐军", "title": "谋士", "stance": "原太子党", "interest": "自保并择主", "reaction_priority": 4}
        ]
    return []

def _fallback_stakeholders(scene: str, background: str) -> dict:
    """Fallback：用 LLM 简单提取角色"""
    _log("进入 fallback 模式")
    system = '''你是一个历史场景分析助手。请从用户描述的历史事件中，提取所有关键角色。
要求：
1. 列出至少5个角色
2. 每个角色包含：姓名、所属势力、身份、在此事件中的立场
3. 输出 JSON 数组格式

示例输出：
[
  {"name":"关羽","faction":"蜀汉","title":"汉寿亭侯","stance":"执行军令","interest":"完成任务"},
  {"name":"曹操","faction":"曹魏","title":"魏王","stance":"败逃者","interest":"保住性命"}
]'''
    
    user = f"场景：{scene}\n"
    if background:
        user += f"背景：{background[:500]}\n"
    user += "\n请提取所有关键角色。"
    
    raw = call_llm(system, user, temperature=0.6, timeout=30)
    
    stakeholders = []
    json_match = re.search(r'\[.*\]', raw, re.DOTALL)
    if json_match:
        try:
            stakeholders = json.loads(json_match.group())
        except:
            pass
    
    if not stakeholders:
        stakeholders = [
            {"name": "决策者A", "faction": "势力A", "title": "领袖", "stance": "主导者", "interest": "掌控局势", "reaction_priority": 1},
            {"name": "决策者B", "faction": "势力B", "title": "领袖", "stance": "应对者", "interest": "应对挑战", "reaction_priority": 1},
            {"name": "谋士A", "faction": "势力A", "title": "谋士", "stance": "策划者", "interest": "出谋划策", "reaction_priority": 3},
            {"name": "将领A", "faction": "势力B", "title": "将领", "stance": "执行者", "interest": "军事行动", "reaction_priority": 3}
        ]
    
    return _build_result(scene, stakeholders, background)
