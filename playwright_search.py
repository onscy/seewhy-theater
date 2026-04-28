"""
Playwright 百度搜索模块
"""
import re

def search_baidu_with_playwright(query: str, count: int = 5) -> list:
    """
    使用 Playwright + Chromium 无头浏览器搜索百度
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    
    results = []
    
    with sync_playwright() as p:
        # 启动 Chromium（无头模式）
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        
        try:
            # 访问百度搜索
            search_url = f"https://www.baidu.com/s?wd={query.replace(' ', '+')}"
            page.goto(search_url, wait_until='networkidle', timeout=30000)
            
            # 等待结果加载
            page.wait_for_selector('.result, .c-container', timeout=15000)
            
            # 提取搜索结果
            result_elements = page.query_selector_all('.result, .c-container')
            
            for el in result_elements[:count]:
                try:
                    # 提取标题
                    title_el = el.query_selector('h3 a, .t a, .result-title a')
                    title = ''
                    if title_el:
                        title = title_el.inner_text().strip()
                    
                    # 提取摘要
                    snippet_el = el.query_selector('.content-right_8Zs40, .c-span9, .result-content, .abstract')
                    snippet = ''
                    if snippet_el:
                        snippet = snippet_el.inner_text().strip()
                    else:
                        # 尝试其他选择器
                        snippet_el = el.query_selector('div[class*="abstract"], div[class*="content"], .c-color-text')
                        if snippet_el:
                            snippet = snippet_el.inner_text().strip()
                    
                    if title and len(title) > 3:
                        results.append({
                            'title': title,
                            'snippet': snippet,
                            'source': 'baidu'
                        })
                except:
                    continue
            
        except Exception as e:
            print(f"[PlaywrightSearch] 搜索出错: {e}")
        finally:
            context.close()
            browser.close()
    
    return results


def search_bing_with_playwright(query: str, count: int = 5) -> list:
    """
    使用 Playwright + Chromium 无头浏览器搜索 Bing
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        
        try:
            search_url = f"https://cn.bing.com/search?q={query.replace(' ', '+')}"
            page.goto(search_url, wait_until='networkidle', timeout=30000)
            
            page.wait_for_selector('.b_algo, .b_caption', timeout=15000)
            
            result_elements = page.query_selector_all('li.b_algo')
            
            for el in result_elements[:count]:
                try:
                    title_el = el.query_selector('h2 a')
                    title = ''
                    if title_el:
                        title = title_el.inner_text().strip()
                    
                    snippet_el = el.query_selector('.b_caption p')
                    snippet = ''
                    if snippet_el:
                        snippet = snippet_el.inner_text().strip()
                    
                    if title:
                        results.append({
                            'title': title,
                            'snippet': snippet,
                            'source': 'bing'
                        })
                except:
                    continue
            
        except Exception as e:
            print(f"[PlaywrightSearch] Bing 搜索出错: {e}")
        finally:
            context.close()
            browser.close()
    
    return results


def search_with_playwright(query: str, count: int = 5) -> list:
    """
    使用 Playwright 搜索：先尝试百度，再尝试 Bing
    """
    # 先尝试百度
    results = search_baidu_with_playwright(query, count)
    if results:
        return results
    
    # 百度失败，尝试 Bing
    print("[PlaywrightSearch] 百度搜索无结果，尝试 Bing...")
    results = search_bing_with_playwright(query, count)
    if results:
        return results
    
    return []


if __name__ == '__main__':
    print("测试 Playwright 百度搜索...")
    results = search_with_playwright("韦世豪 北京国安 成都蓉城", count=3)
    print(f"获取到 {len(results)} 条结果")
    for r in results:
        print(f"[{r['source']}] {r['title']}")
        print(f"  {r['snippet'][:150]}...")
        print()
