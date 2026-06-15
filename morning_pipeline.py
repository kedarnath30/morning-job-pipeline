"""
Kedar Morning Job Pipeline - runs daily at 9am
Scrapes LinkedIn, filters with Claude, phushes to Notion
Notion DB: 8ddf3af6-dbde-4e71-8548-1292060bd211
"""

import os
import json
import time
from datetime import datetime
from apify_client import ApifyClient
import anthropic
from notion_client import Client as NotionClient

APIFY_API_TOKEN   = os.environ["APIFY_API_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
NOTION_TOKEN      = os.environ["NOTION_TOKEN"]
NOTION_DB_ID      = "8ddf3af6-dbde-4e71-8548-1292060bd211"

apify  = ApifyClient(APIFY_API_TOKEN)
claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
notion = NotionClient(auth=NOTION_TOKEN)

SEARCH_URLS = [
    "https://www.linkedin.com/jobs/search/?keywords=Implementation+Specialist&location=United+States&f_TPR=r86400&f_JT=F&position=1&pageNum=0",
    "https://www.linkedin.com/jobs/search/?keywords=Solutions+Engineer&location=United+States&f_TPR=r86400&f_JT=F&position=1&pageNum=0",
    "https://www.linkedin.com/jobs/search/?keywords=Technical+Implementation+Consultant&location=United+States&f_TPR=r86400&f_JT=F&position=1&pageNum=0",
    "https://www.linkedin.com/jobs/search/?keywords=Business+Systems+Analyst&location=United+States&f_TPR=r86400&f_JT=F&position=1&pageNum=0",
    "https://www.linkedin.com/jobs/search/?keywords=Junior+Data+Analyst&location=United+States&f_TPR=r86400&f_JT=F&position=1&pageNum=0",
]

SYSTEM_PROMPT = """
You are a job filter for Kedarnath Pandiri, F-1 OPT student (STEM-eligible).
Profile: M.S. IT Management Webster University GPA 3.53, QA Intern Cognizant 6mo,
built AnalyticDashAI (Streamlit+Claude API live at dashai-app.streamlit.app),
built Bittu (React Native iOS AI). Skills: Python SQL Power BI Streamlit Azure
Snowflake Claude API Selenium. Target: Implementation Specialist, Solutions Engineer,
BSA, Junior Data Analyst. Min $65k/yr or $30/hr W2. Needs H-1B sponsorship. Under 2 yrs exp.

Return ONLY valid JSON, no other text:
{
  "verdict": "APPLY or CONSIDER or SKIP",
  "fit_score": "Strong or Good or Stretch",
  "h1b_sponsor": "Confirmed or Check or No",
  "salary_range": "salary string or Not Listed",
  "verdict_reason": "one sentence",
  "outreach_draft": "2-3 sentence LinkedIn DM as Kedar first person direct",
  "notes": "any flags or empty string"
}
Confirmed=explicit sponsor or known large H1B company (SAP Oracle Salesforce Workday ServiceNow Epic Honeywell Medtronic Abbott Siemens GE etc).
No=explicitly states no sponsorship. Check=unclear.
APPLY=all checks pass. CONSIDER=2/3 pass. SKIP=no sponsor or salary too low or needs 3+ yrs.
"""

# Notion select option labels must match exactly
FIT_MAP = {
    "Strong":  "\U0001f525 Strong",
    "Good":    "\u2705 Good",
    "Stretch": "\u26a0\ufe0f Stretch",
}
H1B_MAP = {
    "Confirmed": "\u2705 Confirmed",
    "Check":     "\u26a0\ufe0f Check",
    "No":        "\u274c No",
}


def scrape_jobs():
    print("Scraping LinkedIn jobs posted in last 24 hours...")
    run = apify.actor("curious_coder/linkedin-jobs-scraper").call(run_input={
        "urls": SEARCH_URLS, "count": 50, "scrapeCompany": False,
    })
    dataset_id = run.default_dataset_id
    jobs = list(apify.dataset(dataset_id).iterate_items())
    print(f"Scraped {len(jobs)} jobs")
    return jobs


def filter_job(job):
    jt = (
        f"Company: {job.get('companyName','')}\n"
        f"Title: {job.get('title','')}\n"
        f"Location: {job.get('location','')}\n"
        f"Posted: {job.get('postedAt','')}\n"
        f"URL: {job.get('link','')}\n"
        f"Salary: {job.get('salary','Not listed')}\n"
        f"Seniority: {job.get('seniorityLevel','')}\n"
        f"Industries: {job.get('industries','')}\n\n"
        f"Description:\n{job.get('descriptionText','')[:3000]}"
    )
    try:
        resp = claude.messages.create(
            model="claude-sonnet-4-6", max_tokens=800,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": jt}]
        )
        raw = resp.content[0].text.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"): raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        print(f"  Filter error: {e}")
        return None


def push_to_notion(job, result):
    url   = job.get("link", "")
    today = datetime.now().strftime("%Y-%m-%d")
    notes = f"{result.get('verdict_reason','')}\n\nOutreach:\n{result.get('outreach_draft','')}"
    if result.get("notes"): notes += f"\n\nFlags: {result['notes']}"

    fit  = FIT_MAP.get(result.get("fit_score","Stretch"), "\u26a0\ufe0f Stretch")
    h1b  = H1B_MAP.get(result.get("h1b_sponsor","Check"), "\u26a0\ufe0f Check")

    notion.pages.create(
        parent={"database_id": NOTION_DB_ID},
        properties={
            "Role":         {"title": [{"text": {"content": job.get("title","")}}]},
            "Company":      {"rich_text": [{"text": {"content": job.get("companyName","")}}]},
            "Location":     {"rich_text": [{"text": {"content": job.get("location","")}}]},
            "Apply Link":   {"url": url if url else None},
            "Fit Score":    {"select": {"name": fit}},
            "H1B Sponsor":  {"select": {"name": h1b}},
            "Salary Range": {"rich_text": [{"text": {"content": result.get("salary_range","Not Listed")}}]},
            "Status":       {"select": {"name": "Apply Today"}},
            "Notes":        {"rich_text": [{"text": {"content": notes[:2000]}}]},
            "Date Added":   {"date": {"start": today}},
        }
    )


def run_pipeline():
    print(f"Morning Job Pipeline - {datetime.now().strftime('%B %d %Y %I:%M %p CT')}")
    print("=" * 60)
    jobs = scrape_jobs()
    ac = cc = sc = 0

    for i, job in enumerate(jobs):
        print(f"[{i+1}/{len(jobs)}] {job.get('title')} @ {job.get('companyName')}")
        result = filter_job(job)
        if not result:
            print("  Error, skipping"); continue

        v = result.get("verdict","SKIP")
        print(f"  -> {v} | {result.get('fit_score')} | H1B:{result.get('h1b_sponsor')}")

        if v == "APPLY":
            push_to_notion(job, result); ac += 1
            print("  Added to Notion")
        elif v == "CONSIDER":
            result["verdict_reason"] = f"[CONSIDER] {result['verdict_reason']}"
            push_to_notion(job, result); cc += 1
            print("  Added to Notion (review first)")
        else:
            sc += 1
        time.sleep(0.8)

    print(f"\nDone: APPLY={ac} CONSIDER={cc} SKIP={sc}")
    print("Notion: https://app.notion.com/p/8ddf3af6dbde4e7185481292060bd211")


if __name__ == "__main__":
    run_pipeline()
