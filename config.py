"""配置管理"""
import json
import os

# 剧场根目录
THEATER_ROOT = os.path.dirname(os.path.abspath(__file__))
SIMULATIONS_DIR = os.path.join(THEATER_ROOT, 'simulations')

def load_llm_config():
    """加载 LLM 配置
    
    优先级：
    1. 环境变量 KIMI_API_KEY / OPENAI_API_KEY
    2. 本地 .env 文件（如果 python-dotenv 已安装）
    3. 回退到空配置（用户需手动设置）
    """
    # 1. 环境变量
    api_key = os.getenv('KIMI_API_KEY', '') or os.getenv('OPENAI_API_KEY', '')
    base_url = os.getenv('KIMI_BASE_URL', '') or os.getenv('OPENAI_BASE_URL', '')
    model = os.getenv('MODEL', 'kimi-code-2.6')
    
    if not api_key:
        # 2. 尝试 .env 文件
        try:
            from dotenv import load_dotenv
            load_dotenv()
            api_key = os.getenv('KIMI_API_KEY', '') or os.getenv('OPENAI_API_KEY', '')
            base_url = os.getenv('KIMI_BASE_URL', '') or os.getenv('OPENAI_BASE_URL', '')
        except ImportError:
            pass
    
    # 3. 尝试从 OpenClaw 配置读取（仅本地开发时）
    if not api_key:
        try:
            openclaw_config = os.path.expanduser(r'~\.openclaw\openclaw.json')
            if os.path.exists(openclaw_config):
                with open(openclaw_config, 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
                providers = cfg.get('models', {}).get('providers', {})
                # 使用 kimi-coding 的 apiKey
                kimi_coding = providers.get('kimi-coding', {})
                api_key = kimi_coding.get('apiKey', '')
                # 使用 Coding API 的 base_url
                base_url = 'https://api.kimi.com/coding'
                # 使用 coding 模型
                model = 'kimi-code-2.6'
        except Exception:
            pass
    
    # 使用 Kimi Coding 默认值
    if not base_url:
        base_url = 'https://api.kimi.com/coding'
    if not model:
        model = 'kimi-code-2.6'
    
    return {
        'api_key': api_key,
        'base_url': base_url,
        'model': model
    }

LLM_CONFIG = load_llm_config()
print(f"[LLM Config] API Key: {'已配置' if LLM_CONFIG['api_key'] else '未配置'}")
print(f"[LLM Config] Base URL: {LLM_CONFIG['base_url']}")
print(f"[LLM Config] Model: {LLM_CONFIG['model']}")

def ensure_simulations_dir():
    """确保推演目录存在"""
    os.makedirs(SIMULATIONS_DIR, exist_ok=True)

def get_simulation_dir(simulation_id: str) -> str:
    """获取某个推演的目录"""
    return os.path.join(SIMULATIONS_DIR, simulation_id)

def create_simulation_dir(scene_desc: str) -> str:
    """创建新的推演目录，返回目录名"""
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    # 取场景描述前10个字符作为标识
    scene_tag = scene_desc[:10].strip().replace(' ', '_').replace('/', '_')
    sim_id = f"sim_{timestamp}_{scene_tag}"
    sim_path = os.path.join(SIMULATIONS_DIR, sim_id)
    os.makedirs(sim_path, exist_ok=True)
    os.makedirs(os.path.join(sim_path, 'agents'), exist_ok=True)
    return sim_id
