# bing_search.py - Bing 搜索解析器
import requests
import re
import urllib.parse

def search_bing(query: str, count: int = 5) -> list:
    """
    通过 Bing 搜索获取结果
    使用 requests + HTML 解析，不依赖任何 API
    """
    encoded_query = urllib.parse.quote(query)
    url = f"https://www.bing.com/search?q={encoded_query}"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Referer': 'https://www.bing.com/',
    }
    
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        
        html = resp.text
        results = []
        
        # 解析 Bing 搜索结果
        # 结果在 class="b_algo" 的 div 中
        algo_blocks = re.findall(r'<div class="b_algo"(.*?)</div></div>', html, re.DOTALL)
        
        if not algo_blocks:
            # 尝试另一种格式
            algo_blocks = re.findall(r'<li class="b_algo"(.*?)</li>', html, re.DOTALL)
        
        for block in algo_blocks[:count]:
            # 提取标题
            title_match = re.search(r'<h2>.*?<a[^\u003e]*>(.*?)</a>', block, re.DOTALL)
            title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip() if title_match else ''
            
            # 提取摘要
            snippet_match = re.search(r'<p[^\u003e]*>(.*?)</p>', block, re.DOTALL)
            if not snippet_match:
                snippet_match = re.search(r'<div class="b_caption"[^\u003e]*><p>(.*?)</p>', block, re.DOTALL)
            snippet = re.sub(r'<[^>]+>', '', snippet_match.group(1)).strip() if snippet_match else ''
            
            if title and snippet:
                results.append({
                    'title': title,
                    'snippet': snippet,
                    'source': 'bing'
                })
        
        return results
        
    except Exception as e:
        print(f"[BingSearch] 搜索失败: {e}")
        return []


def search_baidu(query: str, count: int = 5) -> list:
    """
    通过百度搜索获取结果
    """
    encoded_query = urllib.parse.quote(query)
    url = f"https://www.baidu.com/s?wd={encoded_query}"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }
    
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        
        html = resp.text
        results = []
        
        # 百度结果在 class="result" 的 div 中
        result_blocks = re.findall(r'<div class="result"(.*?)</div></div>', html, re.DOTALL)
        
        for block in result_blocks[:count]:
            # 提取标题
            title_match = re.search(r'<h3>.*?<a[^\u003e]*>(.*?)</a>', block, re.DOTALL)
            title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip() if title_match else ''
            
            # 提取摘要
            snippet_match = re.search(r'<span class="content-right_8Zs40"[^\u003e]*>(.*?)</span>', block, re.DOTALL)
            if not snippet_match:
                # 尝试旧版格式
                snippet_match = re.search(r'<div class="content-right_8Zs40"[^\u003e]*>(.*?)</div>', block, re.DOTALL)
            snippet = re.sub(r'<[^>]+>', '', snippet_match.group(1)).strip() if snippet_match else ''
            
            if title:
                results.append({
                    'title': title,
                    'snippet': snippet,
                    'source': 'baidu'
                })
        
        return results
        
    except Exception as e:
        print(f"[BaiduSearch] 搜索失败: {e}")
        return []


def search(query: str, count: int = 5) -> list:
    """
    统一搜索接口：先尝试 Bing，失败再尝试百度
    """
    # 先尝试 Bing
    results = search_bing(query, count)
    if results:
        return results
    
    # Bing 失败，尝试百度
    print("[Search] Bing 搜索无结果，尝试百度...")
    results = search_baidu(query, count)
    if results:
        return results
    
    return []


# 测试
if __name__ == '__main__':
    print("测试 Bing 搜索...")
    results = search("鸿门宴 项羽 刘邦", count=3)
    for r in results:
        print(f"  [{r['source']}] {r['title']}")
        print(f"    {r['snippet'][:100]}...")
        print()
