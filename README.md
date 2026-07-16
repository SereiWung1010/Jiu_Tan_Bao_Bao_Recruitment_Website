# 招聘网站【酒坛宝宝】 の 文档

## 1. 项目概述

本项目围绕实习招聘信息完成 “网页爬虫 - JSON 存储 - HTML 可视化展示” 的完整流程。项目先通过 `crawl_to_json.py` 从【实习僧】网站采集职位、公司等信息，保存为 `recruitment_data.json` 文件；再通过 `json_to_html.py` 对数据进行二次清洗、标准化和前端页面生成，最终输出可直接打开的 `index.html` 招聘数据查询与分析页面。

## 2. 系统功能设计

### 2.1 数据采集功能

`crawl_to_json.py` 的核心函数是 `crawl_shixiseng_assignment(max_pages=250)`。脚本从全国实习岗位列表页开始，逐页采集职位卡片，并进一步进入详情页和公司页补充深层信息。采集时主要使用 Selenium 控制 Chrome 浏览器打开动态网页，通过 CSS 选择器、XPath 和页面源码提取职位信息；`requests` 主要用于下载页面中的动态字体文件，`re` 正则表达式用于从源码中补充提取公司 ID、行业、规模等字段。代码中也引入了 BeautifulSoup，适合处理静态 HTML 解析，不过当前主要采集逻辑以 Selenium DOM 查询为主。

主要采集字段如下：

| 字段                   | 含义                 |
| ---------------------- | -------------------- |
| `job_name`             | 职位名称             |
| `job_description`      | 岗位职责和任职要求   |
| `origin_url`           | 职位原始链接         |
| `work_place`           | 工作城市             |
| `salary_range`         | 日薪范围             |
| `experience_required`  | 经验或实习周期等要求 |
| `degree_required`      | 学历要求             |
| `publish_time`         | 发布时间             |
| `company_name`         | 公司名称             |
| `company_id`           | 公司唯一标识         |
| `company_url`          | 公司页面链接         |
| `company_logo`         | 公司 Logo            |
| `company_industry`     | 公司行业             |
| `company_size`         | 公司规模             |
| `financing_stage`      | 融资阶段             |
| `company_introduction` | 公司介绍             |

采集流程如下：

```mermaid
flowchart TD
    A["打开实习僧全国实习列表页"] --> B["解析职位卡片"]
    B --> C["提取职位名称、薪资、城市、公司名"]
    C --> D["进入职位详情页"]
    D --> E["采集学历、发布时间、岗位描述、公司标签"]
    E --> F["进入公司详情页"]
    F --> G["采集公司介绍、行业、规模、融资阶段"]
    G --> H["按 origin_url 去重"]
    H --> I["保存 recruitment_data.json"]
```

### 2.2 反爬字体解密与清洗

实习僧页面中部分文字会通过动态字体进行混淆。脚本先用正则表达式从页面源码里找到 `.woff` 字体地址，再用 `requests` 下载字体文件，最后使用 `fontTools.ttLib.TTFont` 解析字体映射，建立混淆字符到真实字符的对应关系。之后调用 `decrypt_with_map()` 逐字替换，还原薪资、城市、公司信息等字段。

关键逻辑如下：

```python
def get_dynamic_font_map(page_source):
    font_url_match = re.search(r'url\((/interns/iconfonts/file\?rand=[0-9.]+)\)', page_source)
    font_url = "https://www.shixiseng.com" + font_url_match.group(1)
    font_res = requests.get(font_url, headers=headers, timeout=10)
    font = TTFont("current_font.woff")
    cmap = font.getBestCmap()
```

同时，脚本使用 `clean_text()` 去除多余空白、换行和 HTML 转义字符，使 JSON 中的文本更加稳定。`first_regex()` 则用于按多个正则规则依次尝试提取字段，避免页面 DOM 元素缺失时完全拿不到数据。

### 2.3 数据存储与去重

项目使用 JSON 数组保存数据。每一条职位记录是一个字典对象。脚本启动时会先读取已有 `recruitment_data.json`，通过 `origin_url` 建立 Set 去重集合，避免重复采集。采集过程中还使用 `company_cache` 缓存公司详情，同一家公司只需要访问一次公司页，可以减少重复请求。

```python
seen_urls = {item.get("origin_url") for item in existing if item.get("origin_url")}
if detail_link in seen_urls:
    continue
```

数据保存采用临时文件替换方式：

```python
tmp_filename = output_filename + ".tmp"
json.dump(all_results, f, ensure_ascii=False, indent=4)
os.replace(tmp_filename, output_filename)
```

这样可以降低写入过程中断导致 JSON 文件损坏的风险。

## 3. HTML 页面生成设计

`json_to_html.py` 读取 `recruitment_data.json` 后，会先将每条记录标准化，再用 Python 字符串模板生成完整 HTML 页面。页面数据通过 `<script type="application/json">` 内嵌到 `index.html` 中，因此打开单个 HTML 文件即可查询数据，不依赖后端服务。前端部分使用原生 JavaScript 实现搜索、分页、详情切换和统计数字展示。

### 3.1 数据标准化

脚本通过 `_normalize_record()` 统一字段格式，并结合正则表达式从混合字段中提取学历、实习周期和每周出勤天数。例如：

- 将薪资统一补充为 `￥150-200/天` 形式。
- 从混合字段中识别学历、实习周期、每周出勤天数。
- 当公司 ID 缺失时，使用公司名称生成稳定 ID。
- 对空值、未知值设置默认展示文案。

学历、周期和出勤天数提取逻辑主要依赖正则表达式：

```python
DEGREE_KEYWORDS = ["博士", "研究生", "硕士", "本科", "大专", "高中", "不限"]
DURATION_RE = re.compile(r"实习(\d+(?:\.\d+)?(?:[-–]\d+)?个月)")
DAYS_RE = re.compile(r"(\d+天[/／]周)")
```

### 3.2 公司集合构建

脚本将职位按 `company_id` 聚合，生成公司列表：

```python
companies[company_id]["job_ids"].append(job["id"])
```

这样页面既可以从职位跳转到公司，也可以从公司详情页查看该公司发布的全部职位。

### 3.3 前端查询功能

页面支持两类查询：

- 职位查询：搜索职位名称、岗位描述、城市、公司名称。
- 公司查询：搜索公司名称、行业、公司介绍。

核心查询使用的是前端线性搜索算法。程序把职位名称、职位描述、城市、公司名拼成一段可搜索文本，再用 `filter()` 遍历数组，用 `includes()` 判断是否包含用户输入的关键词。公司搜索同理，会在公司名、行业和公司介绍中匹配。

核心查询逻辑如下：

```javascript
state.filteredJobs = query
    ? jobs.filter((job) => searchTextJob(job).includes(query))
    : jobs;

state.filteredCompanies = query
    ? companies.filter((company) => searchTextCompany(company).includes(query))
    : companies;
```

页面还实现了职位列表、公司列表、职位详情、公司详情、分页浏览和搜索耗时展示等功能。由于当前数据量为几千条，前端直接遍历搜索速度足够快，也不需要额外引入数据库、后端接口或搜索引擎。

## 4. 数据分析

### 4.1 问题一：互联网/游戏/软件行业招聘的主要城市分布

![互联网/游戏/软件岗位城市分布 Top 10](readme_assets/game_city_distribution.png)

图表生成代码：

```python
import json
from collections import Counter
from pathlib import Path
import matplotlib.pyplot as plt

with open("recruitment_data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

out_dir = Path("readme_assets")
out_dir.mkdir(exist_ok=True)

def clean_text(value):
    if value is None:
        return ""
    return str(value).strip().replace("\\u002F", "/").replace("\\/", "/").replace("／", "/")

industry_target = "\u4e92\u8054\u7f51/\u6e38\u620f/\u8f6f\u4ef6"
internet_game_software_jobs = [
    item for item in data
    if clean_text(item.get("company_industry")) == industry_target
]

city_counter = Counter(clean_text(item.get("work_place")) for item in internet_game_software_jobs)
top_cities = city_counter.most_common(10)

city_name_map = {
    "\u5317\u4eac": "Beijing",
    "\u4e0a\u6d77": "Shanghai",
    "\u6df1\u5733": "Shenzhen",
    "\u5e7f\u5dde": "Guangzhou",
    "\u676d\u5dde": "Hangzhou",
    "\u6210\u90fd": "Chengdu",
    "\u5357\u4eac": "Nanjing",
    "\u6b66\u6c49": "Wuhan",
    "\u897f\u5b89": "Xi'an",
    "\u53a6\u95e8": "Xiamen",
}

cities = [city_name_map.get(city, city) for city, count in top_cities]
counts = [count for city, count in top_cities]

plt.figure(figsize=(10, 5))
plt.bar(cities, counts, color="#6b21a8")
plt.title("Internet/Game/Software Internship Jobs by City (Top 10)")
plt.xlabel("City")
plt.ylabel("Job Count")
plt.xticks(rotation=25)
plt.tight_layout()
plt.savefig(out_dir / "game_city_distribution.png", dpi=160)
```

**结论：互联网/游戏/软件岗位主要集中在北京和上海，两地合计占比超过六成。**

### 4.2 问题二：本科生招聘的薪资范围

本科岗位共有 3056 条，其中可解析日薪的岗位有 2716 条，平均日薪约为 181.9 元/天。

![本科生岗位日薪范围分布](readme_assets/undergraduate_salary_distribution.png)

图表生成代码：

```python
import json
import re
from pathlib import Path
import matplotlib.pyplot as plt

with open("recruitment_data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

out_dir = Path("readme_assets")
out_dir.mkdir(exist_ok=True)

def clean_text(value):
    if value is None:
        return ""
    return str(value).strip().replace("\\u002F", "/").replace("\\/", "/").replace("／", "/")

def parse_degree(item):
    keywords = ["博士", "研究生", "硕士", "本科", "大专", "高中", "不限"]
    exp = clean_text(item.get("experience_required"))
    deg = clean_text(item.get("degree_required"))
    meta = exp if any(x in exp for x in ["/天", "/周", "实习"]) else deg
    plain_degree = "" if any(x in deg for x in ["/天", "/周", "实习"]) else deg

    for keyword in keywords:
        if plain_degree and keyword in plain_degree:
            return keyword
    for keyword in keywords:
        if meta and keyword in meta:
            return keyword
    return "不限"

def parse_salary_mid(value):
    salary = clean_text(value).replace("￥", "")
    if "/天" not in salary:
        return None
    nums = [float(x) for x in re.findall(r"[0-9]+(?:\.[0-9]+)?", salary)]
    if not nums:
        return None
    return (nums[0] + nums[1]) / 2 if len(nums) >= 2 else nums[0]

undergraduate_salaries = [
    parse_salary_mid(item.get("salary_range"))
    for item in data
    if parse_degree(item) == "本科"
]
undergraduate_salaries = [x for x in undergraduate_salaries if x is not None]

salary_bins = {
    "<100": 0,
    "100-150": 0,
    "150-200": 0,
    "200-300": 0,
    ">=300": 0,
}

for salary in undergraduate_salaries:
    if salary < 100:
        salary_bins["<100"] += 1
    elif salary < 150:
        salary_bins["100-150"] += 1
    elif salary < 200:
        salary_bins["150-200"] += 1
    elif salary < 300:
        salary_bins["200-300"] += 1
    else:
        salary_bins[">=300"] += 1

plt.figure(figsize=(8, 5))
plt.bar(salary_bins.keys(), salary_bins.values(), color="#2563eb")
plt.title("Undergraduate Internship Daily Salary Distribution")
plt.xlabel("Daily Salary Range (CNY/day)")
plt.ylabel("Job Count")
plt.tight_layout()
plt.savefig(out_dir / "undergraduate_salary_distribution.png", dpi=160)
```

**结论：本科生岗位薪资主要集中在 100-200 元/天，其中 150-200 元/天最多。**

### 4.3 问题三：薪资跟学历是否有明显关系

![不同学历要求岗位的平均日薪](readme_assets/degree_salary_relation.png)

图表生成代码：

```python
import json
import re
from collections import defaultdict
from pathlib import Path
import matplotlib.pyplot as plt

with open("recruitment_data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

out_dir = Path("readme_assets")
out_dir.mkdir(exist_ok=True)

def clean_text(value):
    if value is None:
        return ""
    return str(value).strip().replace("\\u002F", "/").replace("\\/", "/").replace("／", "/")

def parse_degree(item):
    keywords = ["博士", "研究生", "硕士", "本科", "大专", "高中", "不限"]
    exp = clean_text(item.get("experience_required"))
    deg = clean_text(item.get("degree_required"))
    meta = exp if any(x in exp for x in ["/天", "/周", "实习"]) else deg
    plain_degree = "" if any(x in deg for x in ["/天", "/周", "实习"]) else deg

    for keyword in keywords:
        if plain_degree and keyword in plain_degree:
            return keyword
    for keyword in keywords:
        if meta and keyword in meta:
            return keyword
    return "不限"

def parse_salary_mid(value):
    salary = clean_text(value).replace("￥", "")
    if "/天" not in salary:
        return None
    nums = [float(x) for x in re.findall(r"[0-9]+(?:\.[0-9]+)?", salary)]
    if not nums:
        return None
    return (nums[0] + nums[1]) / 2 if len(nums) >= 2 else nums[0]

degree_salary = defaultdict(list)

for item in data:
    degree = parse_degree(item)
    salary = parse_salary_mid(item.get("salary_range"))
    if salary is not None:
        degree_salary[degree].append(salary)

degree_order = ["不限", "大专", "本科", "硕士", "博士"]
label_map = {
    "不限": "No limit",
    "大专": "Junior college",
    "本科": "Bachelor",
    "硕士": "Master",
    "博士": "PhD",
}
valid_degrees = [degree for degree in degree_order if degree_salary[degree]]
avg_salaries = [
    sum(degree_salary[degree]) / len(degree_salary[degree])
    for degree in valid_degrees
]
labels = [label_map[degree] for degree in valid_degrees]

plt.figure(figsize=(8, 5))
plt.bar(labels, avg_salaries, color="#059669")
plt.title("Average Daily Salary by Degree Requirement")
plt.xlabel("Degree Requirement")
plt.ylabel("Average Daily Salary (CNY/day)")
plt.xticks(rotation=15)
plt.tight_layout()
plt.savefig(out_dir / "degree_salary_relation.png", dpi=160)
```

**结论：薪资与学历存在一定正相关趋势，但仍受城市、行业和岗位类型影响。**

## 5. 运行方法

安装依赖后，可以按以下顺序运行：

```bash
python crawl_to_json.py
python json_to_html.py
```

运行完成后，打开 `index.html` 即可查看招聘数据页面。

如果只想重新生成页面，不重新爬取数据，只需要执行：

```bash
python json_to_html.py
```
