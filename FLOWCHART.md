# 程序完整运行流程图

```mermaid
flowchart TD
    A["开始运行项目"] --> B{"选择运行脚本"}

    B --> C["运行 crawl_to_json.py"]
    C --> D["进入 crawl_shixiseng_assignment(max_pages=250)"]
    D --> E["解析输出路径 recruitment_data.json"]
    E --> F["配置 Selenium Chrome 无头浏览器"]
    F --> G["创建两个浏览器实例<br/>driver_list 负责列表页<br/>driver_detail 负责详情页"]
    G --> H["读取已有 recruitment_data.json"]
    H --> I["按 origin_url 建立 seen_urls 去重集合"]
    I --> J["初始化 company_cache 公司缓存"]

    J --> K["循环访问实习僧职位列表页"]
    K --> L["safe_get 打开当前页 URL"]
    L --> M{"页面是否成功加载"}
    M -- "否" --> N["跳过当前页或结束流程"]
    N --> K
    M -- "是" --> O["等待 intern-wrap 职位卡片出现"]
    O --> P{"是否加载到职位列表"}
    P -- "否" --> Q["打印未加载到职位列表<br/>结束翻页循环"]
    P -- "是" --> R["获取列表页 page_source"]

    R --> S["解析动态字体 get_dynamic_font_map"]
    S --> T["获取当前页所有职位卡片"]
    T --> U["遍历每一张职位卡片"]
    U --> V["提取职位名、详情链接、薪资、城市、公司名、公司 ID、Logo"]
    V --> W{"origin_url 是否已采集"}
    W -- "是" --> U
    W -- "否" --> X["使用字体映射解密基础字段"]

    X --> Y["进入职位详情页 crawl_job_detail"]
    Y --> Z["safe_get 打开职位详情 URL"]
    Z --> AA["等待 job_detail 元素"]
    AA --> AB["解析详情页动态字体"]
    AB --> AC["提取学历、经验/周期、发布时间、岗位描述"]
    AC --> AD["提取公司 ID、行业、规模、融资阶段"]
    AD --> AE["返回 detail_info"]

    AE --> AF{"公司信息是否已缓存"}
    AF -- "是" --> AG["从 company_cache 读取公司信息"]
    AF -- "否" --> AH["进入公司详情页 crawl_company_detail"]
    AH --> AI["拼接公司 URL /com/company_id"]
    AI --> AJ["safe_get 打开公司页"]
    AJ --> AK["解析公司页动态字体"]
    AK --> AL["提取公司介绍、Logo、行业、规模、融资阶段"]
    AL --> AM["写入 company_cache"]
    AM --> AG

    AG --> AN["合并列表页、职位详情页、公司详情页数据"]
    AN --> AO["生成 full_record 职位记录"]
    AO --> AP["追加到 all_results"]
    AP --> AQ["将 origin_url 加入 seen_urls"]
    AQ --> AR["随机短暂停，控制访问频率"]
    AR --> AS{"是否达到保存间隔"}
    AS -- "是" --> AT["save_results 写入临时 JSON<br/>再 os.replace 替换正式文件"]
    AS -- "否" --> U
    AT --> U

    U --> AU{"当前页职位是否遍历完成"}
    AU -- "否" --> U
    AU -- "是" --> AV{"是否还有下一页"}
    AV -- "是" --> K
    AV -- "否" --> AW["最终保存 recruitment_data.json"]
    AW --> AX["关闭 driver_list 和 driver_detail"]

    B --> BA["运行 json_to_html.py"]
    AX --> BA
    BA --> BB["进入 generate_recruitment_html()"]
    BB --> BC["解析输入 JSON 和输出 HTML 路径"]
    BC --> BD{"recruitment_data.json 是否存在"}
    BD -- "否" --> BE["打印错误并结束"]
    BD -- "是" --> BF["读取 recruitment_data.json"]
    BF --> BG{"JSON 顶层是否为列表"}
    BG -- "否" --> BH["打印格式错误并结束"]
    BG -- "是" --> BI["遍历原始职位数据"]

    BI --> BJ["_normalize_record 标准化字段"]
    BJ --> BK["清洗文本、补默认值、统一薪资格式"]
    BK --> BL["解析学历、实习周期、每周出勤、是否转正"]
    BL --> BM["生成 jobs 职位数组"]
    BM --> BN["_build_companies 按 company_id 聚合公司"]
    BN --> BO["生成 companies 公司数组"]
    BO --> BP["将 jobs 和 companies 转为 JSON payload"]
    BP --> BQ["替换 HTML 模板中的 __PAYLOAD__"]
    BQ --> BR["写出 index.html"]

    BR --> BS["浏览器打开 index.html"]
    BS --> BT["HTML 读取内嵌 recruitment-data JSON"]
    BT --> BU["JavaScript 初始化 jobs、companies、Map 查找表和 state"]
    BU --> BV["首次 render() 渲染职位列表"]
    BV --> BW{"用户操作"}
    BW -- "搜索职位/公司" --> BX["filter + includes 线性搜索"]
    BX --> BY["更新 filteredJobs / filteredCompanies"]
    BY --> BZ["render() 重新渲染结果"]
    BW -- "切换职位/公司列表" --> CA["setView 更新 state.view"]
    CA --> BZ
    BW -- "点击职位详情" --> CB["openJob 设置 selectedJobId"]
    CB --> CC["renderJobDetail 渲染职位详情"]
    BW -- "点击公司详情" --> CD["openCompany 设置 selectedCompanyId"]
    CD --> CE["renderCompanyDetail 渲染公司详情"]
    CC --> BW
    CE --> BW
    BZ --> BW
```
