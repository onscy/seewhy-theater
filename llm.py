# llm.py - LLM 接口
import requests
import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from config import LLM_CONFIG

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('llm')

_executor = ThreadPoolExecutor(max_workers=12)

def call_llm(system: str, user: str, temperature: float = 0.85, timeout: int = 120) -> str:
    """调用 Kimi LLM (Anthropic Messages API 格式)"""
    key = LLM_CONFIG['api_key']
    if not key:
        return '[错误：未配置 API Key]'
    try:
        payload = {
            'model': LLM_CONFIG['model'],
            'max_tokens': 2000,
            'temperature': temperature,
            'system': system,
            'messages': [{'role': 'user', 'content': user}]
        }
        logger.info(f"LLM Request: model={LLM_CONFIG['model']}, system_len={len(system)}, user_len={len(user)}")
        
        resp = requests.post(
            f"{LLM_CONFIG['base_url']}/v1/messages",
            headers={
                'x-api-key': key,
                'Content-Type': 'application/json',
                'anthropic-version': '2023-06-01'
            },
            json=payload,
            timeout=timeout
        )
        
        if resp.status_code != 200:
            logger.error(f"LLM Error {resp.status_code}: {resp.text[:500]}")
            return f'[错误：{resp.status_code} {resp.reason}: {resp.text[:300]}]'
        
        data = resp.json()
        if 'content' in data and len(data['content']) > 0:
            result = data['content'][0]['text']
            logger.info(f"LLM Success: response_len={len(result)}")
            return result
        logger.warning(f"LLM Empty response: {data}")
        return str(data)
    except Exception as e:
        logger.exception("LLM Exception")
        return f'[错误：{e}]'

def call_llm_with_timeout(system: str, user: str, temperature: float = 0.85, timeout_sec: int = 90) -> tuple:
    """调用LLM，带超时保护和重试。返回 (success, result, is_timeout)"""
    def _call():
        return call_llm(system, user, temperature, timeout=timeout_sec)
    
    # 重试 2 次
    for attempt in range(2):
        logger.info(f"[LLM] Attempt {attempt + 1}/2")
        future = _executor.submit(_call)
        try:
            result = future.result(timeout=timeout_sec + 10)
            if not result.startswith('[错误：'):
                logger.info(f"[LLM] Success on attempt {attempt + 1}")
                return (True, result, False)
            if 'timeout' in result.lower():
                logger.info(f"[LLM] Timeout on attempt {attempt + 1}")
                return (False, result, True)
            # 400 错误不重试
            if '400' in result:
                logger.info(f"[LLM] 400 error on attempt {attempt + 1}, no retry")
                return (False, result, False)
            # 其他错误，如果是第一次尝试则重试
            if attempt == 0:
                logger.info(f"[LLM] Error on attempt 1: {result[:100]}, retrying...")
                time.sleep(1)
                continue
            return (False, result, False)
        except FutureTimeoutError:
            logger.info(f"[LLM] Future timeout on attempt {attempt + 1}")
            if attempt == 0:
                time.sleep(1)
                continue
            return (False, '[错误：代理响应超时]', True)
        except Exception as e:
            logger.info(f"[LLM] Exception on attempt {attempt + 1}: {e}")
            if attempt == 0:
                time.sleep(1)
                continue
            return (False, f'[错误：{e}]', False)
    
    return (False, '[错误：所有重试均失败]', False)
