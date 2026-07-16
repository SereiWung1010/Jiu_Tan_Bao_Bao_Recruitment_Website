import json
import os
import random
import re
import time
from html import unescape
from bs4 import BeautifulSoup
import requests
from fontTools.ttLib import TTFont
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__)) 
# X:\0. 大一夏\大作业 1\招聘网站
def resolve_output_path(output_filename):
    if os.path.isabs(output_filename): # isabs -> X:\0. 大一夏\大作业 1\招聘网站\recruitment_data.json
        return output_filename
    return os.path.join(SCRIPT_DIR, output_filename)


def get_dynamic_font_map(page_source):
    """动态下载并解析当前会话的 woff 字体，生成 100% 精确的解密映射字典"""
    font_url_match = re.search(r'url\((/interns/iconfonts/file\?rand=[0-9.]+)\)', page_source)
    if not font_url_match:
        return {}
    font_url = "https://www.shixiseng.com" + font_url_match.group(1)
    
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        font_res = requests.get(font_url, headers=headers, timeout=10)
        with open("current_font.woff", "wb") as f:
            f.write(font_res.content)
        
        font = TTFont("current_font.woff")
        cmap = font.getBestCmap()
        dynamic_map = {}
        for code, glyph_name in cmap.items():
            if glyph_name.startswith("uni"):
                try:
                    real_char = chr(int(glyph_name.replace("uni", ""), 16))
                    dynamic_map[chr(code)] = real_char
                except:
                    pass
        if os.path.exists("current_font.woff"):
            os.remove("current_font.woff")
        return dynamic_map
    except Exception as e:
        print(f"⚠️ 字体解析失败: {e}")
        return {}

def decrypt_with_map(encrypted_str, font_map):
    """利用映射表精确还原被加密混淆的文字"""
    if not encrypted_str or not font_map:
        return encrypted_str
    return "".join([font_map[char] if char in font_map else char for char in encrypted_str])

def clean_text(text):
    """压缩多余空白，避免 JSON 里出现大量换行和缩进。"""
    if not text:
        return ""
    text = unescape(text).replace("\\n", " ").replace("\\t", " ")
    return re.sub(r"\s+", " ", text).strip()

def first_regex(patterns, text, default=""):
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return unescape(match.group(1).replace("\\/", "/"))
    return default

def safe_get(driver, url, timeout=25, retries=1):
    """打开页面时避免 driver.get 长时间卡死；超时后停止加载并重试/跳过。"""
    for attempt in range(retries + 1):
        try:
            driver.set_page_load_timeout(timeout)
            driver.get(url)
            return True
        except TimeoutException:
            print(f"      ⚠️ 页面加载超时，停止加载: {url}")
            try:
                driver.execute_script("window.stop();")
            except Exception:
                pass
        except WebDriverException as e:
            print(f"      ⚠️ WebDriver 打开失败 [{url}]: {e}")
            try:
                driver.execute_script("window.stop();")
            except Exception:
                pass

        if attempt < retries:
            time.sleep(1.0 + attempt)

    return False

def save_results(output_filename, all_results):
    tmp_filename = output_filename + ".tmp"
    with open(tmp_filename, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=4)

    for attempt in range(5):
        try:
            os.replace(tmp_filename, output_filename)
            break
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.5)
    print(f"      💾 已保存 {len(all_results)} 条到 {output_filename}")

def load_existing_results(output_filename):
    if not os.path.exists(output_filename):
        return [], set()

    try:
        with open(output_filename, "r", encoding="utf-8") as f:
            existing = json.load(f)
        if not isinstance(existing, list):
            print(f"⚠️ {output_filename} 不是列表格式，将重新开始。")
            return [], set()
        seen_urls = {item.get("origin_url") for item in existing if item.get("origin_url")}
        print(f"📦 发现已有数据 {len(existing)} 条，将继续 append 并按 origin_url 去重。")
        return existing, seen_urls
    except Exception as e:
        print(f"⚠️ 读取已有 JSON 失败，将重新开始: {e}")
        return [], set()

def crawl_company_detail(driver, company_id, font_map=None):
    """
    公司名在职位详情页里是 javascript: 链接，但公司页可直接用 /com/{company_id} 访问。
    优先抓公司页 class="com-detail" 里的企业介绍；失败时由调用方使用列表页 company_label 兜底。
    """
    if not company_id or company_id == "未知ID":
        return {}

    company_url = f"https://www.shixiseng.com/com/{company_id}"
    try:
        if not safe_get(driver, company_url, timeout=20, retries=1):
            return {}
        WebDriverWait(driver, 7).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".com-detail-page, .com-detail"))
        )

        source = driver.page_source
        company_font_map = get_dynamic_font_map(source) or font_map or {}

        introduction = ""
        try:
            intro_el = driver.find_element(
                By.XPATH,
                "//div[contains(@class, 'com-til') and contains(., '企业介绍')]/following-sibling::div[contains(@class, 'com-detail')]"
            )
            introduction = intro_el.get_attribute("textContent")
        except Exception:
            intro_el = None

        if not introduction:
            introduction = first_regex([r'\.info="(.*?)";', r'info:"(.*?)"'], source)

        description = first_regex([r'\.description="(.*?)";', r'description:"(.*?)"'], source)
        logo = first_regex([r'\.logo="(.*?)";', r'logo:"(.*?)"'], source)
        scale = first_regex([r'\.scale="(.*?)";', r'scale:"(.*?)"'], source, "未知")
        industry = first_regex([r'\.industry="(.*?)";', r'industry:"(.*?)"'], source, "未知")
        financing = first_regex([r'\.stock_status="(.*?)";', r'stock_status:"(.*?)"'], source, "未知")

        return {
            "company_url": company_url,
            "company_introduction": decrypt_with_map(clean_text(introduction or description), company_font_map),
            "company_logo": logo,
            "industry": decrypt_with_map(clean_text(industry), company_font_map) or "未知",
            "company_size": decrypt_with_map(clean_text(scale), company_font_map) or "未知",
            "financing_stage": decrypt_with_map(clean_text(financing), company_font_map) or "未知",
        }
    except Exception as e:
        print(f"      ⚠️ 公司页解析失败 [{company_url}]: {e}")
        return {}

def crawl_job_detail(driver, detail_url):
    """
    进入职位详情页，提取深层数据：
    工作地点、经验、学历、发布时间、岗位职责/要求、公司 ID、行业、规模、融资阶段
    """
    try:
        if not safe_get(driver, detail_url, timeout=20, retries=1):
            return {}
        # 等待详情页关键内容加载
        WebDriverWait(driver, 7).until(
            EC.presence_of_element_located((By.CLASS_NAME, "job_detail"))
        )
        
        # 实时捕获详情页的源码并建立专属解密映射
        detail_source = driver.page_source
        detail_font_map = get_dynamic_font_map(detail_source)
        
        # --- 1. 提取职位基本标签 (地点/经验/学历/时间) ---
        try:
            msg_el = driver.find_element(By.CLASS_NAME, "job_msg")
            raw_msg = msg_el.get_attribute("textContent")
            clean_msg = decrypt_with_map(raw_msg, detail_font_map)
        except:
            clean_msg = ""
            
        tags = [t.strip() for k in clean_msg.split("\n") for t in k.split("|") if t.strip()]
        
        experience = "不限"
        degree_req = "不限"
        publish_time = "近期发布"
        
        for tag in tags:
            if "本" in tag or "硕" in tag or "大专" in tag or "博" in tag:
                degree_req = tag
            elif "天" in tag or "个" in tag:
                experience = tag

        try:
            date_el = driver.find_element(By.CLASS_NAME, "job_date")
            raw_date = date_el.get_attribute("textContent")
            publish_time = clean_text(decrypt_with_map(raw_date.replace("刷新", ""), detail_font_map))
        except:
            publish_time = first_regex([r'\.refresh="(.*?)";', r'refresh:"(.*?)"'], detail_source, publish_time)

        # --- 2. 岗位职责与任职要求 ---
        try:
            detail_el = driver.find_element(By.CLASS_NAME, "job_detail")
            raw_desc = detail_el.get_attribute("textContent")
            job_description = decrypt_with_map(raw_desc.strip(), detail_font_map)
        except:
            job_description = "未获取到详情"

        # --- 3. 公司 ID/行业/规模/融资等标签 ---
        company_id = first_regex([r'\.cuuid="(com_[a-zA-Z0-9]+)"', r'cuuid:"(com_[a-zA-Z0-9]+)"'], detail_source, "未知ID")
        industry = first_regex([r'\.industry="(.*?)";', r'industry:"(.*?)"'], detail_source, "未知")
        company_size = first_regex([r'\.scale="(.*?)";', r'scale:"(.*?)"'], detail_source, "未知")
        financing = first_regex([r'\.stock_status="(.*?)";', r'stock_status:"(.*?)"'], detail_source, "未知")
        
        try:
            com_tags_el = driver.find_elements(By.CLASS_NAME, "com_tag")
            com_tags = [decrypt_with_map(el.get_attribute("textContent").strip(), detail_font_map) for el in com_tags_el]
            if len(com_tags) >= 1: industry = com_tags[0]
            if len(com_tags) >= 2: company_size = com_tags[1]
            if len(com_tags) >= 3: financing = com_tags[2]
        except:
            pass

        return {
            "experience": experience,
            "degree_required": degree_req,
            "publish_time": publish_time,
            "job_description": job_description,
            "company_id": company_id,
            "industry": decrypt_with_map(clean_text(industry), detail_font_map) or "未知",
            "company_size": decrypt_with_map(clean_text(company_size), detail_font_map) or "未知",
            "financing_stage": decrypt_with_map(clean_text(financing), detail_font_map) or "未知"
        }
    except Exception as e:
        print(f"      ❌ 详情页解析异常 [{detail_url}]: {e}")
        return {}

def crawl_shixiseng_assignment(max_pages=10, output_filename="recruitment_data_test.json"):
    output_filename = resolve_output_path(output_filename) # 修： output 到 招聘网站 (folder) 里

    # 0. 配置 Chrome
    chrome_options = Options()
    chrome_options.page_load_strategy = "eager" 
    chrome_options.add_argument("--headless") # no GUI，run in background
    chrome_options.add_argument("--disable-gpu") # legacy，可有可无
    chrome_options.add_argument("--window-size=1920,1080") # headless 0x0 <- 防备网页搞你
    chrome_options.add_argument("--disable-blink-features=AutomationControlled") # 关 flag: nagivator.webdriver
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--blink-settings=imagesEnabled=false") # Blink -> Chorme's Rendering Engine
    chrome_options.add_experimental_option( # 2: Block -> 减少资源消耗
        "prefs",
        {
            "profile.managed_default_content_settings.images": 2,
            "profile.managed_default_content_settings.stylesheets": 2,
            "profile.managed_default_content_settings.fonts": 2,
        },
    )

    # 1. 开 浏览器
    driver_list = webdriver.Chrome(options=chrome_options) # 职位列表
    driver_detail = webdriver.Chrome(options=chrome_options) # 职位 + 公司
    driver_list.set_script_timeout(20) # wait for async
    driver_detail.set_script_timeout(20)
    
    # 2. 爬虫
    base_url = "https://www.shixiseng.com/interns?keyword=&city=%E5%85%A8%E5%9B%BD&type=intern"
    all_results, seen_urls = load_existing_results(output_filename)
    company_cache = {}
    job_sleep_range = (0.05, 0.15)
    sleep_every_jobs = 250
    batch_sleep_range = (5.0, 10.0)
    save_every_pages = 5

    try:
        for page in range(1, max_pages + 1):
            target_url = f"{base_url}&page={page}"
            print(f"\n================ [列表第 {page}/{max_pages} 页] ================")
            
            if not safe_get(driver_list, target_url, timeout=25, retries=1):
                print("⚠️ 列表页加载失败，跳过本页。")
                continue
            
            wait = WebDriverWait(driver_list, 10)
            try:
                wait.until(EC.presence_of_element_located((By.CLASS_NAME, "intern-wrap")))
            except:
                print("⚠️ 未加载到职位列表，流程结束。")
                break
            
            list_source = driver_list.page_source
            list_font_map = get_dynamic_font_map(list_source) # 解密 font
            
            job_cards = driver_list.find_elements(By.CLASS_NAME, "intern-wrap")
            print(f"-> 发现 {len(job_cards)} 个职位，准备逐个进入详情页深度采集...")

            for card in job_cards:
                try:
                    # 1. 抓取列表页基础信息
                    title_el = card.find_element(By.CSS_SELECTOR, ".title.ellipsis")
                    raw_title = title_el.get_attribute("textContent")
                    detail_link = title_el.get_attribute("href")
                    if detail_link in seen_urls:
                        continue

                    raw_salary = card.find_element(By.CSS_SELECTOR, ".day.font").get_attribute("textContent")
                    raw_city = card.find_element(By.CSS_SELECTOR, ".city.ellipsis").get_attribute("textContent")
                    
                    company_link_el = card.find_element(By.XPATH, ".//div[contains(@class, 'intern-detail__company')]//a[contains(@class, 'title')]")
                    raw_company = company_link_el.get_attribute("textContent")
                    
                    company_href = company_link_el.get_attribute("href") or ""
                    company_onclick = company_link_el.get_attribute("onclick") or ""
                    company_outer_html = company_link_el.get_attribute("outerHTML") or ""
                    company_id_match = re.search(r'com_[a-zA-Z0-9]+', company_href + company_onclick + company_outer_html)
                    company_id = company_id_match.group(0) if company_id_match else "未知ID"

                    try:
                        company_logo = card.find_element(By.CSS_SELECTOR, "img.company, .company img").get_attribute("src")
                    except:
                        company_logo = ""

                    try:
                        raw_company_label = card.find_element(By.CSS_SELECTOR, ".company_label, .company-label").get_attribute("textContent")
                        company_label = decrypt_with_map(clean_text(raw_company_label), list_font_map)
                    except:
                        company_label = ""

                    # 2. 基础信息解密
                    job_name = decrypt_with_map(raw_title.strip(), list_font_map)
                    salary = decrypt_with_map(raw_salary.strip(), list_font_map)
                    work_place = decrypt_with_map(raw_city.strip(), list_font_map)
                    company_name = decrypt_with_map(raw_company.strip(), list_font_map)

                    print(f"   🚀 进入: [{company_name}] - {job_name}")

                    # 3. 联动职位详情页引擎
                    detail_info = crawl_job_detail(driver_detail, detail_link)
                    if company_id == "未知ID":
                        company_id = detail_info.get("company_id", "未知ID")

                    if company_id in company_cache:
                        company_info = company_cache[company_id]
                    else:
                        company_info = crawl_company_detail(driver_detail, company_id, list_font_map)
                        company_cache[company_id] = company_info
                    company_introduction = company_info.get("company_introduction") or company_label
                    company_industry = company_info.get("industry") or detail_info.get("industry", "未知")
                    company_size = company_info.get("company_size") or detail_info.get("company_size", "未知")
                    financing_stage = company_info.get("financing_stage") or detail_info.get("financing_stage", "未知")
                    if not company_introduction and company_industry != "未知":
                        company_introduction = f"该企业属于{company_industry}行业，人员规模{company_size}，融资阶段为{financing_stage}。"
                    
                    # 4. 拼装完整且结构统一的数据包
                    full_record = {
                        "job_name": job_name,
                        "job_description": detail_info.get("job_description", ""),
                        "origin_url": detail_link,
                        "work_place": work_place,
                        "salary_range": salary,
                        "experience_required": detail_info.get("experience", "不限"),
                        "degree_required": detail_info.get("degree_required", "不限"),
                        "publish_time": detail_info.get("publish_time", "近期"),
                        "company_name": company_name,
                        "company_id": company_id,
                        "company_url": company_info.get("company_url", ""),
                        "company_logo": company_info.get("company_logo") or company_logo,
                        "company_industry": company_industry,
                        "company_size": company_size,
                        "financing_stage": financing_stage,
                        "company_introduction": company_introduction or "暂无简介"
                    }
                    
                    all_results.append(full_record)
                    if detail_link:
                        seen_urls.add(detail_link)
                    time.sleep(random.uniform(*job_sleep_range))
                    if len(all_results) % sleep_every_jobs == 0:
                        batch_sleep_seconds = random.uniform(*batch_sleep_range)
                        print(f"      ⏸ 已采集 {len(all_results)} 条，暂停 {batch_sleep_seconds:.1f}s...")
                        time.sleep(batch_sleep_seconds)

                except Exception as card_error:
                    print(f"      ⚠️ 单条职位解析失败，已跳过: {card_error}")
                    continue

            if page % save_every_pages == 0:
                save_results(output_filename, all_results)

        save_results(output_filename, all_results)
        print(f"\n📊 任务圆满完成！数据已按最新标准无缝合流至 '{output_filename}'，共计 {len(all_results)} 条。")

    finally:
        driver_list.quit()
        driver_detail.quit()

if __name__ == "__main__":
    crawl_shixiseng_assignment(max_pages=1)
