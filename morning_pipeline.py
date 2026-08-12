"""
Kedar Morning Job Pipeline - runs daily at 9am
Scrapes LinkedIn, filters with Claude, pushes to Notion
Notion DB: 8ddf3af6-dbde-4e71-8548-1292060bd211
"""

import os
import json
import time
from datetime import datetime
from apify_client import ApifyClient
import anthropic
from notion_client import Client as NotionClient

APIFY_API_TOKEN = os.environ["APIFY_API_TOKEN"]
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
NOTION_TOKEN = os.environ["NOTION_TOKEN"]
NOTION_DB_ID = "8ddf3af6-dbde-4e71-8548-1292060bd211"

apify = ApifyClient(APIFY_API_TOKEN)
claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
notion = NotionClient(auth=NOTION_TOKEN)

BASE_RESUME = """
KEDARNATH PANDIRI
San Antonio, TX | kedarnath30@gmail.com | linkedin.com/in/kedarnathpandiri | F-1 OPT (STEM-eligible)

EDUCATION
M.S. Information Technology Management — Webster University, GPA 3.53 (2024)
B.E. Mechanical Engineering — Vel Tech University, Chennai (2022)
Certifications: DP-900 (Azure Data Fundamentals) | PL-300 in progress | SnowPro in progress

PROJECTS
AnalyticDashAI (Live: dashai-app.streamlit.app | github.com/kedarnath30/mcp-data-server)
- AI-powered SaaS platform using Claude API, FastAPI, Next.js, Supabase, Stripe — enables non-technical users to query business data in plain English across 40+ visualization types
- Implemented 40+ chart types, PDF/PPT export, save/load sessions, data quality validation, and role-based templates
- Supports multi-sheet Excel, natural language querying via Claude API, and automated chart recommendations
- Target market: B2B SMBs replacing manual BI workflows; competing with Polymer Search and Vizly.ai

Bittu — Voice AI Assistant (github.com/kedarnath30/bittu)
- Built React Native iOS app with OpenAI Whisper STT, Claude API reasoning, ElevenLabs TTS, and "Hey Bittu" wake word
- Implemented persistent memory, Siri-style dark UI, and real-time voice conversation loop
- Built toward Apple WWDC Swift Student Challenge submission

AWS Startup Health Check — AI tool scanning AWS accounts for security risks, cost waste, and operational gaps; 9 automated checks, Claude-generated plain-English remediation report

Notion Job Tracker MCP Server — Production MCP server exposing Notion database as Claude-callable tools, tested live against 77 real records

Morning Job Intelligence Pipeline — Automated daily pipeline using GitHub Actions, Apify, Claude API to scrape and filter job leads into Notion

EXPERIENCE
QA Engineer Intern — Cognizant, Chennai (Feb 2022 – Jul 2022)
- Wrote and executed Selenium-based automated test scripts for a travel booking web application
- Validated UI workflows, form inputs, and booking flows across multiple browsers
- Participated in daily standups, bug triage, and sprint review cycles in an Agile team

SKILLS
Languages & Tools: Python, SQL, JavaScript (React Native)
BI & Data: Power BI, Streamlit, Snowflake, AWS Redshift, Azure Data Factory
AI/ML: Claude API, OpenAI Whisper, ElevenLabs, Anthropic SDK
Testing: Selenium, manual QA, test case design
Cloud: Azure (DP-900), AWS basics
Other: Notion, GitHub Actions, Apify, REST APIs
"""

SEARCH_URLS = [
    "https://www.linkedin.com/jobs/search/?keywords=AI+Implementation+Specialist&location=United+States&f_TPR=r86400&f_JT=F",
    "https://www.linkedin.com/jobs/search/?keywords=AI+Transformation+Specialist&location=United+States&f_TPR=r86400&f_JT=F",
    "https://www.linkedin.com/jobs/search/?keywords=Implementation+Specialist&location=United+States&f_TPR=r86400&f_JT=F",
    "https://www.linkedin.com/jobs/search/?keywords=Solutions+Engineer+AI&location=United+States&f_TPR=r86400&f_JT=F",
    "https://www.linkedin.com/jobs/search/?keywords=Business+Systems+Analyst+AI&location=United+States&f_TPR=r86400&f_JT=F",
]

FILTER_PROMPT = """
You are a strict job filter for Kedarnath Pandiri, F-1 OPT student
(STEM-eligible, deadline Sep 16 2026).
Profile: M.S. IT Management Webster University GPA 3.53, QA Intern
Cognizant 6mo, built AnalyticDashAI (Claude API SaaS), Notion MCP Server,
AWS Startup Health Check, Morning Job Pipeline (GitHub Actions + Claude API).
Skills: Python FastAPI SQL Tableau Excel Claude API AWS GitHub Actions Selenium.
Target roles: AI Implementation, Solutions Engineer, BSA, Implementation
Specialist, AI Transformation.
Min $65k/yr. Needs H-1B sponsorship. Under 2 yrs exp preferred.

H1B SPONSORSHIP RULES (be strict):
- Confirmed = JD explicitly says "will sponsor" OR "visa sponsorship available"
  OR company is a known IT services firm that ALWAYS sponsors
  (Infosys, TCS, Cognizant, Wipro, HCL, Deloitte, Accenture, IBM, Capgemini)
- No = JD says "no sponsorship", "must be authorized", "citizens/GC only",
  "no visa support", "ITAR", "US citizen required"
- Check = everything else including large companies like Salesforce, Oracle,
  SAP etc — these sponsor sometimes but not always

VERDICT RULES (be strict):
- APPLY = Confirmed H1B + Strong/Good fit + salary ok or not listed
- CONSIDER = Check H1B + Good fit + salary ok or not listed
- SKIP = No H1B sponsorship OR salary explicitly below $65k OR requires 3+
  years exp OR staffing agency/C2C/W2 only contract OR ITAR required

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
"""

TAILOR_PROMPT = """
You are a resume and cover letter writer for Kedarnath Pandiri (Kedar).
Given his base resume and a job description, produce two things:

1. TAILORED RESUME BULLETS: Rewrite his experience/project bullets to mirror the JD's language and keywords.
   Keep it honest — only use what's in the base resume. Do not invent experience.
   Format: 4-6 bullets per section (Projects + Experience), each starting with a strong action verb.
   Weave in keywords from the JD naturally.

2. COVER LETTER: 3 tight paragraphs.
   Para 1: Why this role + company excites Kedar (reference specific JD details).
   Para 2: 2-3 concrete proof points from his resume that match the role requirements.
   Para 3: Brief close — enthusiasm, OPT/STEM status mention, call to action.
   Tone: Confident, direct, no fluff. First person. No "I am writing to apply" opener.

Return ONLY valid JSON, no other text:
{
  "tailored_bullets": "full tailored resume experience section as plain text with newlines",
  "cover_letter": "full cover letter as plain text with newlines"
}
"""

FIT_MAP = {
    "Strong": "\U0001f525 Strong",
    "Good": "\u2705 Good",
    "Stretch": "\u26a0\ufe0f Stretch",
}
H1B_MAP = {
    "Confirmed": "\u2705 Confirmed",
    "Check": "\u26a0\ufe0f Check",
    "No": "\u274c No",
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
            system=FILTER_PROMPT,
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


def generate_resume_and_cover(job):
    jd = (
        f"Job Title: {job.get('title','')}\n"
        f"Company: {job.get('companyName','')}\n"
        f"Location: {job.get('location','')}\n"
        f"Description:\n{job.get('descriptionText','')[:4000]}"
    )
    prompt = f"BASE RESUME:\n{BASE_RESUME}\n\nJOB DESCRIPTION:\n{jd}"
    try:
        resp = claude.messages.create(
            model="claude-sonnet-4-6", max_tokens=2000,
            system=TAILOR_PROMPT,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = resp.content[0].text.strip()
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"): raw = raw[4:]
        return json.loads(raw.strip())
    except Exception as e:
        print(f"  Tailor error: {e}")
        return None


def make_text_blocks(text, chunk_size=1950):
    """Split long text into Notion rich_text blocks (2000 char limit each)."""
    blocks = []
    for i in range(0, len(text), chunk_size):
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{"type": "text", "text": {"content": text[i:i+chunk_size]}}]
            }
        })
    return blocks


def push_to_notion(job, result, tailored=None):
    url = job.get("link", "")
    today = datetime.now().strftime("%Y-%m-%d")
    notes = f"{result.get('verdict_reason','')}\n\nOutreach:\n{result.get('outreach_draft','')}"
    if result.get("notes"): notes += f"\n\nFlags: {result['notes']}"

    fit = FIT_MAP.get(result.get("fit_score", "Stretch"), "\u26a0\ufe0f Stretch")
    h1b = H1B_MAP.get(result.get("h1b_sponsor", "Check"), "\u26a0\ufe0f Check")

    # Create the page
    page = notion.pages.create(
        parent={"database_id": NOTION_DB_ID},
        properties={
            "Role":        {"title": [{"text": {"content": job.get("title", "")}}]},
            "Company":     {"rich_text": [{"text": {"content": job.get("companyName", "")}}]},
            "Location":    {"rich_text": [{"text": {"content": job.get("location", "")}}]},
            "Apply Link":  {"url": url if url else None},
            "Fit Score":   {"select": {"name": fit}},
            "H1B Sponsor": {"select": {"name": h1b}},
            "Salary Range":{"rich_text": [{"text": {"content": result.get("salary_range", "Not Listed")}}]},
            "Status":      {"select": {"name": "Apply Today"}},
            "Notes":       {"rich_text": [{"text": {"content": notes[:2000]}}]},
            "Date Added":  {"date": {"start": today}},
        }
    )

    # Append tailored resume + cover letter as page body blocks
    if tailored:
        page_id = page["id"]
        children = []

        # --- TAILORED RESUME SECTION ---
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": "\U0001f4c4 Tailored Resume Bullets"}}]}
        })
        bullets_text = tailored.get("tailored_bullets", "")
        for line in bullets_text.split("\n"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("- ") or line.startswith("• "):
                children.append({
                    "object": "block", "type": "bulleted_list_item",
                    "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}
                })
            else:
                children.append({
                    "object": "block", "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": line}}]}
                })

        # --- COVER LETTER SECTION ---
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": "\u2709\ufe0f Cover Letter"}}]}
        })
        cover_text = tailored.get("cover_letter", "")
        children += make_text_blocks(cover_text)

        # Notion blocks API limit: 100 blocks per call
        for i in range(0, len(children), 95):
            notion.blocks.children.append(block_id=page_id, children=children[i:i+95])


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

        v = result.get("verdict", "SKIP")
        print(f"  -> {v} | {result.get('fit_score')} | H1B:{result.get('h1b_sponsor')}")

        if v in ("APPLY", "CONSIDER"):
            if v == "CONSIDER":
                result["verdict_reason"] = f"[CONSIDER] {result['verdict_reason']}"

            print("  Generating tailored resume + cover letter...")
            tailored = generate_resume_and_cover(job)

            push_to_notion(job, result, tailored)
            if v == "APPLY":
                ac += 1
                print("  Added to Notion with resume + cover letter")
            else:
                cc += 1
                print("  Added to Notion (CONSIDER) with resume + cover letter")
        else:
            sc += 1

        time.sleep(0.8)

    print(f"\nDone: APPLY={ac} CONSIDER={cc} SKIP={sc}")
    print("Notion: https://app.notion.com/p/8ddf3af6dbde4e7185481292060bd211")


if __name__ == "__main__":
    run_pipeline()
