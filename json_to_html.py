import json
import os
import re
from html import escape


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEGREE_KEYWORDS = ["博士", "研究生", "硕士", "本科", "大专", "高中", "不限"]
DURATION_RE = re.compile(r"实习(\d+(?:\.\d+)?(?:[-–]\d+)?个月)")
DAYS_RE = re.compile(r"(\d+天[/／]周)")


def _resolve_script_path(filename):
    if os.path.isabs(filename):
        return filename
    return os.path.join(SCRIPT_DIR, filename)


def _text(value, default=""):
    if value is None:
        return default
    value = str(value).strip()
    value = (
        value.replace("\\u002F", "/")
        .replace("\\u002f", "/")
        .replace("\\/", "/")
        .replace("／", "/")
        .replace("\\u003A", ":")
        .replace("\\u003a", ":")
        .replace("\\u0026", "&")
    )
    return value if value else default


def _is_unknown(value):
    return not value or value in {"未知", "未知ID", "Unknown", "No company introduction available."}


def _is_concatenated(value):
    return any(mark in value for mark in ["/天", "/周", "实习"])


def _normalize_salary(value):
    salary = _text(value, "薪资面议")
    if salary.startswith("￥") or not re.search(r"\d", salary):
        return salary
    return f"￥{salary}"


def _parse_job_meta(raw):
    experience = _text(raw.get("experience_required"), "")
    degree_field = _text(raw.get("degree_required"), "")
    # 防止职位小细节全拷贝进去了
    meta = experience if _is_concatenated(experience) else degree_field if _is_concatenated(degree_field) else ""
    plain_degree = "" if _is_concatenated(degree_field) else degree_field

    degree = "不限"
    for keyword in DEGREE_KEYWORDS:
        if plain_degree and keyword in plain_degree:
            degree = keyword
            break

    if degree == "不限" and meta:
        for keyword in DEGREE_KEYWORDS:
            if keyword in meta:
                degree = keyword
                break

    duration_match = DURATION_RE.search(meta)
    days_match = DAYS_RE.search(meta)

    return {
        "degree": degree,
        "duration": f"实习{duration_match.group(1)}" if duration_match else "—",
        "days_per_week": days_match.group(1).replace("／", "/") if days_match else "—",
        "offer_conversion": "转正" in meta,
        "experience": experience if not _is_concatenated(experience) else "不限",
    }


def _normalize_record(item, index):
    company_name = _text(item.get("company_name"), "未命名公司")
    company_id = _text(item.get("company_id"), "")
    stable_company_id = company_id if company_id and company_id != "未知ID" else f"name::{company_name}"
    meta = _parse_job_meta(item)

    return {
        "id": index,
        "job_name": _text(item.get("job_name"), "未命名职位"),
        "job_description": _text(item.get("job_description"), "暂无职位描述。"),
        "origin_url": _text(item.get("origin_url"), "#"),
        "work_place": _text(item.get("work_place"), "地点未注明"),
        "salary_range": _normalize_salary(item.get("salary_range")),
        "experience_required": meta["experience"],
        "degree_required": meta["degree"],
        "duration": meta["duration"],
        "days_per_week": meta["days_per_week"],
        "offer_conversion": meta["offer_conversion"],
        "publish_time": _text(item.get("publish_time"), "发布时间未注明"),
        "company_name": company_name,
        "company_id": stable_company_id,
        "raw_company_id": company_id,
        "company_url": _text(item.get("company_url"), "#"),
        "company_logo": _text(item.get("company_logo"), ""),
        "company_industry": _text(item.get("company_industry"), "行业未注明"),
        "company_size": _text(item.get("company_size"), "规模未注明"),
        "financing_stage": _text(item.get("financing_stage"), "融资未注明"),
        "company_introduction": _text(item.get("company_introduction"), "暂无公司介绍。"),
    }


def _build_companies(jobs):
    companies = {}
    for job in jobs:
        company_id = job["company_id"]
        if company_id not in companies:
            companies[company_id] = {
                "id": company_id,
                "name": job["company_name"],
                "logo": job["company_logo"],
                "url": job["company_url"],
                "industry": job["company_industry"],
                "size": job["company_size"],
                "financing": job["financing_stage"],
                "introduction": job["company_introduction"],
                "job_ids": [],
            }
        companies[company_id]["job_ids"].append(job["id"])

    
        if not companies[company_id]["logo"] and job["company_logo"]: # 补充 logo
            companies[company_id]["logo"] = job["company_logo"]
        if _is_unknown(companies[company_id]["introduction"]) and job["company_introduction"]:
            companies[company_id]["introduction"] = job["company_introduction"]

    return sorted(companies.values(), key=lambda company: (-len(company["job_ids"]), company["name"]))


def generate_recruitment_html(json_filename="recruitment_data_test.json", output_html="test.html"):
    json_filename = _resolve_script_path(json_filename)
    output_html = _resolve_script_path(output_html)

    if not os.path.exists(json_filename):
        print(f"ERROR: 找不到 {json_filename}，请先生成招聘 JSON 数据。")
        return

    with open(json_filename, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    if not isinstance(raw_data, list):
        print("ERROR: 招聘 JSON 应该是职位记录数组。")
        return

    jobs = [_normalize_record(item, idx) for idx, item in enumerate(raw_data)]
    # jobs = []
    # for idx, item in enumerate(raw_data):
    #   jobs.append(_normalize_record(item, idx))
    companies = _build_companies(jobs)
    # jobs 和 companies 是 Python 对象，浏览器不能直接用。要通过 json.dumps() 转成 JSON 字符串
    payload = json.dumps({"jobs": jobs, "companies": companies}, ensure_ascii=False).replace("</", "<\\/")

    template = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>酒坛宝宝</title>
  <style>
    :root {
      --background: #f8f9fa;
      --foreground: #212529;
      --card: #ffffff;
      --primary: #6b21a8;
      --primary-foreground: #ffffff;
      --secondary: #f3eff8;
      --secondary-foreground: #6b21a8;
      --muted: #edeef0;
      --muted-foreground: #6c757d;
      --border: rgba(0, 0, 0, 0.09);
      --input-background: #ffffff;
      --success: #059669;
      --radius: 8px;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--background);
      color: var(--foreground);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      font-size: 14px;
      line-height: 1.5;
    }
    button, input { font: inherit; }
    button { cursor: pointer; }
    .app-shell { max-width: 1080px; margin: 0 auto; padding: 24px; }
    .topbar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 20px;
      margin-bottom: 20px;
    }
    .brand { display: flex; align-items: center; gap: 12px; }
    .site-logo {
      width: 52px;
      height: 52px;
      border-radius: var(--radius);
      object-fit: cover;
      border: 1px solid var(--border);
      background: var(--card);
    }
    .brand h1 { margin: 0; font-size: 24px; line-height: 1.2; }
    .brand p { margin: 4px 0 0; color: var(--muted-foreground); }
    .stats { display: flex; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
    .stat {
      min-width: 108px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 10px 12px;
    }
    .stat strong { display: block; font-size: 18px; font-variant-numeric: tabular-nums; }
    .stat span { color: var(--muted-foreground); font-size: 12px; }

    .toolbar {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 14px;
      align-items: center;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px;
      margin-bottom: 18px;
    }
    .search-row { display: flex; gap: 10px; align-items: center; min-width: 0; }
    .search-input {
      width: 100%;
      min-width: 160px;
      height: 38px;
      padding: 0 12px;
      border: 1px solid var(--border);
      border-radius: var(--radius);
      background: var(--input-background);
      outline: none;
    }
    .search-input:focus { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(107, 33, 168, .12); }
    .radio-group { display: flex; background: var(--secondary); border-radius: var(--radius); padding: 3px; }
    .radio-group label {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 6px 10px;
      border-radius: 6px;
      color: var(--secondary-foreground);
      white-space: nowrap;
    }
    .view-tabs { display: flex; gap: 8px; justify-content: flex-end; }
    .tab-btn, .plain-btn, .icon-btn, .pager button {
      min-height: 34px;
      border: 1px solid var(--border);
      border-radius: var(--radius);
      background: var(--card);
      color: var(--foreground);
      padding: 0 12px;
    }
    .icon-btn {
      width: 38px;
      height: 38px;
      min-height: 38px;
      padding: 0;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex: 0 0 auto;
    }
    .tab-btn.active, .pager button.active {
      background: var(--primary);
      color: var(--primary-foreground);
      border-color: var(--primary);
    }
    .tab-btn:hover, .plain-btn:hover, .icon-btn:hover, .pager button:hover { border-color: var(--primary); color: var(--primary); }
    .tab-btn.active:hover, .pager button.active:hover { color: var(--primary-foreground); }

    .panel {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px;
    }
    .panel-head {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      margin-bottom: 16px;
    }
    .panel-head h2 { margin: 0; font-size: 18px; font-weight: 650; }
    .muted { color: var(--muted-foreground); }
    .mono { font-variant-numeric: tabular-nums; }
    .list { display: flex; flex-direction: column; gap: 8px; }

    .job-row, .company-row, .company-job-row {
      width: 100%;
      display: flex;
      align-items: flex-start;
      gap: 12px;
      border: 1px solid var(--border);
      border-radius: var(--radius);
      background: var(--card);
      padding: 16px 20px;
      text-align: left;
      transition: border-color .18s ease, box-shadow .18s ease;
    }
    .job-row:hover, .company-row:hover, .company-job-row:hover {
      border-color: rgba(107, 33, 168, .3);
      box-shadow: 0 2px 10px rgba(0, 0, 0, .04);
    }
    .row-main { flex: 1 1 auto; min-width: 0; }
    .row-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
    .row-title {
      margin: 0;
      color: var(--foreground);
      font-size: 15px;
      font-weight: 650;
      line-height: 1.45;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .job-row:hover .row-title, .company-row:hover .row-title { color: var(--primary); }
    .row-meta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 12px;
      margin-top: 6px;
      color: var(--muted-foreground);
      font-size: 13px;
    }
    .meta-item { display: inline-flex; align-items: center; gap: 4px; min-width: 0; }
    .meta-button {
      border: 0;
      background: transparent;
      color: var(--muted-foreground);
      padding: 0;
    }
    .meta-button:hover { color: var(--primary); }
    .salary {
      flex: 0 0 auto;
      color: var(--primary);
      font-size: 14px;
      font-weight: 700;
      text-align: right;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }
    .logo, .logo-fallback {
      width: 32px;
      height: 32px;
      border-radius: 6px;
      flex: 0 0 auto;
      border: 1px solid var(--border);
      background: var(--muted);
      object-fit: contain;
    }
    .logo-md, .logo-md.logo-fallback { width: 44px; height: 44px; }
    .logo-lg, .logo-lg.logo-fallback { width: 56px; height: 56px; }
    .logo-fallback {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: #fff;
      font-size: 12px;
      font-weight: 700;
      line-height: 1;
      text-align: center;
    }
    .tag {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      padding: 0 8px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--secondary);
      color: var(--secondary-foreground);
      font-size: 12px;
      font-weight: 600;
      white-space: nowrap;
    }
    .success-text { color: var(--success); font-size: 12px; font-weight: 650; }
    .summary {
      display: -webkit-box;
      line-clamp: 2;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      margin: 8px 0 0;
      color: var(--muted-foreground);
      font-size: 13px;
    }
    .job-count { flex: 0 0 auto; color: var(--muted-foreground); font-size: 12px; font-variant-numeric: tabular-nums; }

    .pager-wrap {
      margin-top: 20px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .pager { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
    .pager button {
      width: 32px;
      height: 32px;
      min-height: 32px;
      padding: 0;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .pager .ellipsis {
      width: 32px;
      height: 32px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--muted-foreground);
    }

    .back-link {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: 0;
      background: transparent;
      color: var(--muted-foreground);
      padding: 0;
      margin-bottom: 24px;
      font-size: 14px;
    }
    .back-link:hover { color: var(--primary); }
    .detail-grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 264px;
      gap: 20px;
      align-items: start;
    }
    .detail-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 28px;
    }
    .side-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px;
    }
    .detail-head {
      border-bottom: 1px solid var(--border);
      padding-bottom: 20px;
      margin-bottom: 20px;
    }
    .detail-title { margin: 0; font-size: 20px; line-height: 1.35; font-weight: 750; }
    .detail-salary { margin-top: 8px; color: var(--primary); font-size: 18px; font-weight: 750; font-variant-numeric: tabular-nums; }
    .info-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin-top: 16px;
    }
    .info-tile {
      min-width: 0;
      border-radius: var(--radius);
      background: var(--muted);
      padding: 12px;
    }
    .info-label {
      display: flex;
      align-items: center;
      gap: 5px;
      margin-bottom: 4px;
      color: var(--muted-foreground);
      font-size: 12px;
    }
    .info-value {
      color: var(--foreground);
      font-size: 14px;
      font-weight: 600;
      overflow-wrap: anywhere;
    }
    .section-label {
      margin: 0 0 14px;
      color: var(--muted-foreground);
      font-size: 12px;
      font-weight: 750;
      letter-spacing: .08em;
    }
    .description { display: flex; flex-direction: column; gap: 8px; }
    .description p { margin: 0; color: rgba(33, 37, 41, .86); font-size: 14px; line-height: 1.85; }
    .description p.desc-heading { margin-top: 12px; color: var(--foreground); font-weight: 750; }
    .description p.desc-heading:first-child { margin-top: 0; }
    .external-link {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      margin-top: 24px;
      color: var(--primary);
      font-size: 14px;
      font-weight: 650;
      text-decoration: none;
    }
    .external-link:hover { text-decoration: underline; }
    .side-label {
      margin: 0 0 16px;
      color: var(--muted-foreground);
      font-size: 12px;
      font-weight: 750;
      letter-spacing: .08em;
    }
    .company-head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
    .company-name { font-size: 15px; line-height: 1.35; font-weight: 700; }
    .side-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 16px;
    }
    .side-tile {
      min-width: 0;
      background: var(--muted);
      border-radius: var(--radius);
      padding: 10px;
    }
    .side-tile span { display: block; color: var(--muted-foreground); font-size: 12px; }
    .side-tile strong { display: block; margin-top: 2px; color: var(--foreground); font-size: 13px; overflow-wrap: anywhere; }
    .company-note {
      margin: 0 0 16px;
      padding: 12px;
      border-radius: var(--radius);
      background: var(--muted);
      color: var(--muted-foreground);
      font-size: 13px;
    }
    .outline-btn {
      width: 100%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      min-height: 40px;
      border: 1px solid var(--primary);
      border-radius: var(--radius);
      background: var(--card);
      color: var(--primary);
      font-weight: 650;
    }
    .outline-btn:hover { background: var(--primary); color: var(--primary-foreground); }
    .company-detail-grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 248px;
      gap: 20px;
      align-items: start;
    }
    .company-profile { margin-bottom: 20px; }
    .company-profile-head {
      display: flex;
      align-items: center;
      gap: 16px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 20px;
      margin-bottom: 20px;
    }
    .company-profile h1 { margin: 0; font-size: 20px; }
    .company-meta-line {
      margin-top: 6px;
      color: var(--muted-foreground);
      font-size: 13px;
    }
    .company-profile-link {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      margin-top: 8px;
      color: var(--primary);
      font-size: 13px;
      font-weight: 650;
      text-decoration: none;
    }
    .company-profile-link:hover { text-decoration: underline; }
    .company-facts {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
    }
    .empty {
      padding: 42px 12px;
      text-align: center;
      color: var(--muted-foreground);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
      background: #fbfbfc;
    }

    .icon { width: 14px; height: 14px; stroke: currentColor; stroke-width: 2; fill: none; stroke-linecap: round; stroke-linejoin: round; flex: 0 0 auto; }
    .icon-sm { width: 12px; height: 12px; }

    @media (max-width: 860px) {
      .app-shell { padding: 16px; }
      .topbar, .toolbar, .panel-head { display: block; }
      .stats, .view-tabs { justify-content: flex-start; margin-top: 12px; }
      .search-row { flex-direction: column; align-items: stretch; }
      .radio-group { width: fit-content; }
      .job-row, .company-row, .company-job-row { padding: 14px; }
      .row-top { display: block; }
      .salary { margin-top: 8px; text-align: left; }
      .detail-grid, .company-detail-grid { grid-template-columns: 1fr; }
      .info-grid, .company-facts { grid-template-columns: 1fr; }
      .detail-card { padding: 20px; }
    }
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <img class="site-logo" src="logo.png" alt="酒坛宝宝 logo">
        <div>
          <h1>酒坛宝宝</h1>
          <p>自强不息 厚德载物</p>
        </div>
      </div>
      <div class="stats">
        <div class="stat"><strong id="jobTotal">0</strong><span>职位数</span></div>
        <div class="stat"><strong id="companyTotal">0</strong><span>公司数</span></div>
        <div class="stat"><strong id="searchTime">0 毫秒</strong><span>搜索耗时</span></div>
      </div>
    </header>

    <section class="toolbar">
      <div class="search-row">
        <input id="searchInput" class="search-input" maxlength="50" placeholder="搜索职位或公司，最多 50 个字">
        <div class="radio-group" aria-label="搜索范围">
          <label><input type="radio" name="searchMode" value="jobs" checked> 职位</label>
          <label><input type="radio" name="searchMode" value="companies"> 公司</label>
        </div>
        <button class="icon-btn" id="searchBtn" aria-label="搜索" title="搜索"></button>
        <button class="icon-btn" id="clearBtn" aria-label="清空" title="清空"></button>
      </div>
      <nav class="view-tabs" aria-label="视图切换">
        <button class="tab-btn active" id="jobsTab">职位列表</button>
        <button class="tab-btn" id="companiesTab">公司列表</button>
      </nav>
    </section>

    <main id="app"></main>
  </div>

  <script id="recruitment-data" type="application/json">__PAYLOAD__</script>
  <script>
    const PAGE_SIZE = 10;
    const payload = JSON.parse(document.getElementById("recruitment-data").textContent); 
    const jobs = payload.jobs || [];
    const companies = payload.companies || [];
    const companyById = new Map(companies.map((company) => [company.id, company]));
    const jobById = new Map(jobs.map((job) => [job.id, job]));

    const state = {
      view: "jobs",
      previousView: "jobs",
      page: 1,
      query: "",
      searchMode: "jobs",
      selectedJobId: null,
      selectedCompanyId: null,
      filteredJobs: jobs,
      filteredCompanies: companies,
      searchMs: 0
    };


    const app = document.getElementById("app");
    const searchInput = document.getElementById("searchInput");
    const searchBtn = document.getElementById("searchBtn");
    const clearBtn = document.getElementById("clearBtn");
    const jobsTab = document.getElementById("jobsTab");
    const companiesTab = document.getElementById("companiesTab");

    function esc(value) { 
      return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
      }[char]));
    }

    function isEmptyInfo(value) {
      return !value || ["未知", "未知ID", "行业未注明", "规模未注明", "融资未注明", "暂无公司介绍。"].includes(String(value).trim());
    }

    function icon(name, cls = "") {
      const c = `icon ${cls}`.trim();
      const icons = {
        building: `<svg class="${c}" viewBox="0 0 24 24"><path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18"/><path d="M6 12H4a2 2 0 0 0-2 2v8"/><path d="M18 9h2a2 2 0 0 1 2 2v11"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/></svg>`,
        map: `<svg class="${c}" viewBox="0 0 24 24"><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>`,
        calendar: `<svg class="${c}" viewBox="0 0 24 24"><path d="M8 2v4"/><path d="M16 2v4"/><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M3 10h18"/></svg>`,
        users: `<svg class="${c}" viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
        briefcase: `<svg class="${c}" viewBox="0 0 24 24"><path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect x="2" y="6" width="20" height="14" rx="2"/></svg>`,
        graduation: `<svg class="${c}" viewBox="0 0 24 24"><path d="m22 10-10-5-10 5 10 5 10-5Z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/><path d="M22 10v6"/></svg>`,
        chevronLeft: `<svg class="${c}" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg>`,
        chevronRight: `<svg class="${c}" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>`,
        external: `<svg class="${c}" viewBox="0 0 24 24"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>`,
        arrowRight: `<svg class="${c}" viewBox="0 0 24 24"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>`,
        search: `<svg class="${c}" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`,
        x: `<svg class="${c}" viewBox="0 0 24 24"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`
      };
      return icons[name] || "";
    }

    searchBtn.innerHTML = icon("search");
    clearBtn.innerHTML = icon("x");

    function initials(name) {
      return esc(String(name || "公司").slice(0, 2));
    }

    function hue(name) {
      const a = String(name || "公司").charCodeAt(0) || 0;
      const b = String(name || "公司").charCodeAt(1) || 0;
      return (a * 37 + b * 13) % 360;
    }

    function logo(name, url, size = "sm") {
      const className = size === "lg" ? "logo logo-lg" : size === "md" ? "logo logo-md" : "logo";
      const fallbackClass = size === "lg" ? "logo-fallback logo-lg" : size === "md" ? "logo-fallback logo-md" : "logo-fallback";
      const fallback = `<span class="${fallbackClass}" style="background:hsl(${hue(name)},42%,38%)">${initials(name)}</span>`;
      return url
        ? `<img class="${className}" src="${esc(url)}" alt="${esc(name)} logo" data-logo-name="${esc(name)}" data-logo-size="${esc(size)}">`
        : fallback;
    }

    document.addEventListener("error", (event) => {
      const target = event.target;
      if (!(target instanceof HTMLImageElement) || !target.classList.contains("logo")) return;
      const size = target.dataset.logoSize || "sm";
      const name = target.dataset.logoName || target.alt.replace(/\s*logo$/, "") || "公司";
      const fallbackClass = size === "lg" ? "logo-fallback logo-lg" : size === "md" ? "logo-fallback logo-md" : "logo-fallback";
      const replacement = document.createElement("span");
      replacement.className = fallbackClass;
      replacement.style.background = `hsl(${hue(name)},42%,38%)`;
      replacement.textContent = String(name).slice(0, 2);
      target.replaceWith(replacement);
    }, true);

    function tag(label) {
      return isEmptyInfo(label) ? "" : `<span class="tag">${esc(label)}</span>`;
    }

    function companyMetaLine(company) {
      return [company.industry, company.size, company.financing]
        .filter((item) => !isEmptyInfo(item))
        .map(esc)
        .join(" | ");
    }

    function metaItem(iconName, value, asButton = false, attrs = "") {
      if (!value || value === "—") return "";
      const content = `${icon(iconName, "icon-sm")}<span>${esc(value)}</span>`;
      return asButton
        ? `<button class="meta-item meta-button" ${attrs}>${content}</button>`
        : `<span class="meta-item">${content}</span>`;
    }

    function searchTextJob(job) {
      return [job.job_name, job.job_description, job.work_place, job.company_name].join(" ").toLowerCase();
    }

    function searchTextCompany(company) {
      return [company.name, company.industry, company.introduction].join(" ").toLowerCase();
    }

    function currentItems() {
      return state.view === "companies" ? state.filteredCompanies : state.filteredJobs;
    }


    function runSearch() {
      const started = performance.now();
      const query = searchInput.value.trim().slice(0, 50).toLowerCase();
      state.query = query;
      state.searchMode = document.querySelector("input[name='searchMode']:checked").value;
      state.filteredJobs = query ? jobs.filter((job) => searchTextJob(job).includes(query)) : jobs;
      state.filteredCompanies = query ? companies.filter((company) => searchTextCompany(company).includes(query)) : companies;
      state.searchMs = Math.max(0, performance.now() - started);
      state.view = state.searchMode;
      state.page = 1;
      state.selectedJobId = null;
      state.selectedCompanyId = null;
      updateTabs();
      render();
    }

    function clearSearch() {
      searchInput.value = "";
      state.query = "";
      state.filteredJobs = jobs;
      state.filteredCompanies = companies;
      state.searchMs = 0;
      state.page = 1;
      render();
    }

    function setView(view) {
      state.view = view;
      state.previousView = view;
      state.page = 1;
      state.selectedJobId = null;
      state.selectedCompanyId = null;
      document.querySelector(`input[name="searchMode"][value="${view}"]`).checked = true;
      updateTabs();
      render();
    }

    function updateTabs() {
      jobsTab.classList.toggle("active", state.view === "jobs" || (state.view === "jobDetail" && state.previousView === "jobs"));
      companiesTab.classList.toggle("active", state.view === "companies" || (state.view === "companyDetail" && state.previousView === "companies"));
    }

    function renderStats() {
      document.getElementById("jobTotal").textContent = jobs.length.toLocaleString();
      document.getElementById("companyTotal").textContent = companies.length.toLocaleString();
      document.getElementById("searchTime").textContent = `${state.searchMs.toFixed(1)} 毫秒`;
    }

    function pageItems(items) {
      const totalPages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
      state.page = Math.min(Math.max(1, state.page), totalPages);
      const start = (state.page - 1) * PAGE_SIZE;
      return {
        items: items.slice(start, start + PAGE_SIZE),
        first: items.length ? start + 1 : 0,
        last: Math.min(start + PAGE_SIZE, items.length),
        totalPages
      };
    }

    function pagination(itemsLength, totalPages) {
      const pages = [];
      if (totalPages <= 7) {
        for (let i = 1; i <= totalPages; i += 1) pages.push(i);
      } else {
        pages.push(1);
        if (state.page > 4) pages.push("…");
        for (let i = Math.max(2, state.page - 2); i <= Math.min(totalPages - 1, state.page + 2); i += 1) pages.push(i);
        if (state.page < totalPages - 3) pages.push("…");
        pages.push(totalPages);
      }
      const firstItem = itemsLength ? (state.page - 1) * PAGE_SIZE + 1 : 0;
      const lastItem = Math.min(state.page * PAGE_SIZE, itemsLength);
      return `
        <div class="pager-wrap">
          <span class="muted">显示 ${firstItem}-${lastItem}，共 ${itemsLength.toLocaleString()} 条</span>
          <div class="pager">
            <button aria-label="上一页" data-page="${Math.max(1, state.page - 1)}">${icon("chevronLeft")}</button>
            ${pages.map((page) => page === "…"
              ? `<span class="ellipsis">…</span>`
              : `<button class="${page === state.page ? "active" : ""}" data-page="${page}">${page}</button>`).join("")}
            <button aria-label="下一页" data-page="${Math.min(totalPages, state.page + 1)}">${icon("chevronRight")}</button>
          </div>
        </div>
      `;
    }

    function bindPagination() {
      document.querySelectorAll("[data-page]").forEach((button) => {
        button.addEventListener("click", () => {
          state.page = Number(button.dataset.page);
          window.scrollTo({ top: 0, behavior: "smooth" });
          render();
        });
      });
    }

    function openJob(jobId) {
      state.selectedJobId = Number(jobId);
      state.previousView = state.view === "companies" || state.view === "companyDetail" ? "companies" : "jobs";
      state.view = "jobDetail";
      window.scrollTo({ top: 0, behavior: "smooth" });
      render();
    }

    function openCompany(companyId) {
      state.selectedCompanyId = companyId;
      state.previousView = state.view === "jobs" || state.view === "jobDetail" ? "jobs" : "companies";
      state.view = "companyDetail";
      window.scrollTo({ top: 0, behavior: "smooth" });
      render();
    }

    function jobRow(job) {
      return `
        <div class="job-row" data-job-id="${job.id}">
          ${logo(job.company_name, job.company_logo, "sm")}
          <div class="row-main">
            <div class="row-top">
              <button class="meta-button row-title" data-job-open="${job.id}">${esc(job.job_name)}</button>
              <div class="salary">${esc(job.salary_range)}</div>
            </div>
            <div class="row-meta">
              ${metaItem("building", job.company_name, true, `data-company-open="${esc(job.company_id)}"`)}
              ${metaItem("map", job.work_place)}
              ${metaItem("calendar", job.duration)}
              ${job.degree_required !== "不限" ? tag(job.degree_required) : ""}
              ${job.offer_conversion ? `<span class="success-text">可转正</span>` : ""}
            </div>
          </div>
        </div>
      `;
    }

    function companyRow(company) {
      const details = [
        tag(company.industry),
        isEmptyInfo(company.size) ? "" : metaItem("users", company.size),
        isEmptyInfo(company.financing) ? "" : `<span class="muted">${esc(company.financing)}</span>`
      ].filter(Boolean).join("");

      return `
        <button class="company-row" data-company-id="${esc(company.id)}">
          ${logo(company.name, company.logo, "md")}
          <div class="row-main">
            <div class="row-top">
              <div class="row-title">${esc(company.name)}</div>
              <span class="job-count">${company.job_ids.length} 个职位</span>
            </div>
            <div class="row-meta">${details || `<span class="muted">暂无公司详情</span>`}</div>
            <p class="summary">${esc(company.introduction)}</p>
          </div>
        </button>
      `;
    }

    function renderJobs() {
      const page = pageItems(state.filteredJobs);
      app.innerHTML = `
        <section class="panel">
          <div class="panel-head">
            <h2>实习职位 <span class="muted">共 ${state.filteredJobs.length.toLocaleString()} 条</span></h2>
            <span class="muted mono">第 ${state.page} / ${page.totalPages} 页</span>
          </div>
          <div class="list">${page.items.length ? page.items.map(jobRow).join("") : `<div class="empty">没有匹配的职位。</div>`}</div>
          ${pagination(state.filteredJobs.length, page.totalPages)}
        </section>
      `;
      document.querySelectorAll("[data-job-open]").forEach((button) => button.addEventListener("click", () => openJob(button.dataset.jobOpen)));
      document.querySelectorAll("[data-job-id]").forEach((row) => row.addEventListener("dblclick", () => openJob(row.dataset.jobId)));
      document.querySelectorAll("[data-company-open]").forEach((button) => {
        button.addEventListener("click", (event) => {
          event.stopPropagation();
          openCompany(button.dataset.companyOpen);
        });
      });
      bindPagination();
    }

    function renderCompanies() {
      const page = pageItems(state.filteredCompanies);
      app.innerHTML = `
        <section class="panel">
          <div class="panel-head">
            <h2>公司列表 <span class="muted">共 ${state.filteredCompanies.length.toLocaleString()} 家</span></h2>
            <span class="muted mono">第 ${state.page} / ${page.totalPages} 页</span>
          </div>
          <div class="list">${page.items.length ? page.items.map(companyRow).join("") : `<div class="empty">没有匹配的公司。</div>`}</div>
          ${pagination(state.filteredCompanies.length, page.totalPages)}
        </section>
      `;
      document.querySelectorAll("[data-company-id]").forEach((row) => row.addEventListener("click", () => openCompany(row.dataset.companyId)));
      bindPagination();
    }

    function descriptionParagraphs(description) {
      return String(description || "暂无职位描述。")
        .split(/\n+/)
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const isHeading = /[:：]$/.test(line) || line.startsWith("【") || /^(岗位职责|任职要求|任职资格|工作时间|薪资待遇)/.test(line);
          return `<p class="${isHeading ? "desc-heading" : ""}">${esc(line)}</p>`;
        })
        .join("");
    }

    function jobCompanyPanel(company, job) {
      const safeCompany = company || {
        id: job.company_id,
        name: job.company_name,
        logo: job.company_logo,
        industry: job.company_industry,
        size: job.company_size,
        financing: job.financing_stage,
        introduction: job.company_introduction,
        job_ids: [job.id]
      };
      return `
        <aside class="side-card">
          <p class="side-label">招聘公司</p>
          <div class="company-head">
            ${logo(safeCompany.name, safeCompany.logo, "lg")}
            <div class="row-main">
              <div class="company-name">${esc(safeCompany.name)}</div>
              <div style="margin-top:6px;">${tag(safeCompany.industry)}</div>
            </div>
          </div>
          <div class="side-grid">
            ${isEmptyInfo(safeCompany.size) ? "" : `<div class="side-tile"><span>规模</span><strong>${esc(safeCompany.size)}</strong></div>`}
            ${isEmptyInfo(safeCompany.financing) ? "" : `<div class="side-tile"><span>融资</span><strong>${esc(safeCompany.financing)}</strong></div>`}
          </div>
          <p class="company-note">该公司在本平台共有 <strong>${safeCompany.job_ids.length}</strong> 个实习职位。</p>
          <button class="outline-btn" id="aboutCompanyBtn" data-company-id="${esc(safeCompany.id)}">查看公司主页 ${icon("arrowRight")}</button>
        </aside>
      `;
    }

    function renderJobDetail() {
      const job = jobById.get(state.selectedJobId);
      if (!job) {
        state.view = "jobs";
        render();
        return;
      }
      const company = companyById.get(job.company_id);
      app.innerHTML = `
        <button class="back-link" id="backBtn">${icon("chevronLeft")} 返回列表</button>
        <div class="detail-grid">
          <article class="detail-card">
            <div class="detail-head">
              <h1 class="detail-title">${esc(job.job_name)}</h1>
              <div class="detail-salary">${esc(job.salary_range)}</div>
              <div class="info-grid">
                <div class="info-tile"><div class="info-label">${icon("map", "icon-sm")}工作地点</div><div class="info-value">${esc(job.work_place)}</div></div>
                <div class="info-tile"><div class="info-label">${icon("graduation", "icon-sm")}学历要求</div><div class="info-value">${esc(job.degree_required)}</div></div>
                <div class="info-tile"><div class="info-label">${icon("calendar", "icon-sm")}实习时长</div><div class="info-value">${esc(job.duration)}</div></div>
                <div class="info-tile"><div class="info-label">${icon("briefcase", "icon-sm")}每周天数</div><div class="info-value">${esc(job.days_per_week)}</div></div>
                <div class="info-tile"><div class="info-label">${icon("users", "icon-sm")}发布时间</div><div class="info-value">${esc(job.publish_time)}</div></div>
              </div>
            </div>
            <section>
              <h2 class="section-label">职位描述</h2>
              <div class="description">${descriptionParagraphs(job.job_description)}</div>
            </section>
            <a class="external-link" href="${esc(job.origin_url)}" target="_blank" rel="noreferrer">查看原始招聘页面 ${icon("external", "icon-sm")}</a>
          </article>
          ${jobCompanyPanel(company, job)}
        </div>
      `;
      document.getElementById("backBtn").addEventListener("click", () => {
        state.view = state.previousView === "companies" ? "companies" : "jobs";
        render();
      });
      document.getElementById("aboutCompanyBtn").addEventListener("click", () => openCompany(document.getElementById("aboutCompanyBtn").dataset.companyId));
    }

    function companyJobRow(job) {
      return `
        <button class="company-job-row" data-job-id="${job.id}">
          <div class="row-main">
            <div class="row-top">
              <div class="row-title">${esc(job.job_name)}</div>
              <div class="salary">${esc(job.salary_range)}</div>
            </div>
            <div class="row-meta">
              ${metaItem("map", job.work_place)}
              ${metaItem("calendar", job.duration)}
              ${job.degree_required !== "不限" ? tag(job.degree_required) : ""}
            </div>
          </div>
        </button>
      `;
    }

    function renderCompanyDetail() {
      const company = companyById.get(state.selectedCompanyId);
      if (!company) {
        state.view = "companies";
        render();
        return;
      }
      const companyJobs = company.job_ids.map((id) => jobById.get(id)).filter(Boolean);
      const metaLine = companyMetaLine(company) || "公司信息未注明";
      app.innerHTML = `
        <button class="back-link" id="backBtn">${icon("chevronLeft")} 返回公司列表</button>
        <div>
          <article class="detail-card company-profile">
            <div class="company-profile-head">
              ${logo(company.name, company.logo, "lg")}
              <div>
                <h1>${esc(company.name)}</h1>
                <div class="company-meta-line">${metaLine}</div>
                ${company.url && company.url !== "#" ? `<a class="company-profile-link" href="${esc(company.url)}" target="_blank" rel="noreferrer">查看公司原始页面 ${icon("external", "icon-sm")}</a>` : ""}
              </div>
            </div>
            <h2 class="section-label">公司介绍</h2>
            <div class="description"><p>${esc(company.introduction)}</p></div>
          </article>
          <section class="panel">
            <div class="panel-head">
              <h2>在招职位 <span class="muted">共 ${companyJobs.length} 个</span></h2>
            </div>
            <div class="list">${companyJobs.length ? companyJobs.map(companyJobRow).join("") : `<div class="empty">该公司暂无职位。</div>`}</div>
          </section>
        </div>
      `;
      document.getElementById("backBtn").addEventListener("click", () => {
        state.view = "companies";
        render();
      });
      document.querySelectorAll("[data-job-id]").forEach((row) => row.addEventListener("click", () => openJob(row.dataset.jobId)));
    }

    function render() {
      renderStats();
      updateTabs();
      if (state.view === "jobs") renderJobs();
      if (state.view === "companies") renderCompanies();
      if (state.view === "jobDetail") renderJobDetail();
      if (state.view === "companyDetail") renderCompanyDetail();
    }

    searchBtn.addEventListener("click", runSearch);
    clearBtn.addEventListener("click", clearSearch);
    searchInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") runSearch();
    });
    jobsTab.addEventListener("click", () => setView("jobs"));
    companiesTab.addEventListener("click", () => setView("companies"));
    document.querySelectorAll("input[name='searchMode']").forEach((radio) => {
      radio.addEventListener("change", () => {
        if (state.query) runSearch();
      });
    });

    render();
  </script>
</body>
</html>
"""

    html = template.replace("__PAYLOAD__", payload)

    with open(output_html, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"已生成 {escape(output_html)}：{len(jobs)} 个职位，{len(companies)} 家公司，每页 10 条。")


if __name__ == "__main__":
    generate_recruitment_html()
