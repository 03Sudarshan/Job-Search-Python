import urllib.request
import urllib.parse
import json
import time
import sqlite3
from datetime import datetime

# 1. Initialize database to track jobs cleanly and handle duplicates
def init_db():
    conn = sqlite3.connect('job_pipeline.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS postings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            company TEXT,
            location TEXT,
            url TEXT UNIQUE,
            date_found TEXT
        )
    ''')
    conn.commit()
    return conn

# 2. Core API Scraper Engine
def fetch_filtered_jobs(query, location, conn, radius_km=40):
    print(f"🔍 Scanning: '{query}' around {location.strip()} (+{radius_km}km Radius)...")
    cursor = conn.cursor()
    
    # Adzuna API authentication keys
    APP_ID = "ad5e6206"
    APP_KEY = "5a625cc1d89849b6868ebbd430ac0633"
    
    encoded_query = urllib.parse.quote(query.strip())
    encoded_location = urllib.parse.quote(location.strip())
    
    url = (
        f"https://api.adzuna.com/v1/api/jobs/ca/search/1?"
        f"app_id={APP_ID}&app_key={APP_KEY}&results_per_page=50"
        f"&what={encoded_query}&where={encoded_location}&distance={radius_km}"
    )
    
    new_jobs_count = 0
    
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            results = data.get('results', [])
            
            omitted_keywords = ['senior', 'sr', 'lead', 'principal', 'staff', 'director', 'manager', 'head', 'architect', 'web3']
            today_str = datetime.now().strftime("%Y-%m-%d")
            
            for job in results:
                title = job.get('title', '').strip()
                clean_title = title.replace('<strong>', '').replace('</strong>', '')
                
                # Filter out senior management bloat
                if any(word in clean_title.lower() for word in omitted_keywords):
                    continue
                    
                company = job.get('company', {}).get('display_name', 'Not Listed')
                job_location = job.get('location', {}).get('display_name', 'GTA')
                job_url = job.get('redirect_url')
                
                # INSERT OR IGNORE automatically drops identical URLs at database level
                cursor.execute('''
                    INSERT OR IGNORE INTO postings (title, company, location, url, date_found)
                    VALUES (?, ?, ?, ?, ?)
                ''', (clean_title, company, job_location, job_url, today_str))
                
                if cursor.rowcount > 0:
                    new_jobs_count += 1
                    
            conn.commit()
            print(f"   📊 Added {new_jobs_count} new unique positions to pipeline table.")
            
    except Exception as e:
        print(f"   ❌ Network/Parsing Exception for '{query}' in '{location}': {e}")

# 3. Clean up duplicates and output both the Tally Table and Link Directory to file
def save_and_print_summary(conn):
    cursor = conn.cursor()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Force delete any cross-query duplicate entries, retaining the first one found
    cursor.execute('''
        DELETE FROM postings 
        WHERE id NOT IN (
            SELECT MIN(id) 
            FROM postings 
            GROUP BY url
        )
    ''')
    conn.commit()
    
    # Fetch grouped details for the clean text table (Normalizes Developer vs Engineer variants)
    cursor.execute('''
        SELECT 
            CASE 
                WHEN title LIKE '%Developer%' THEN 'Software Developer/Engineer'
                WHEN title LIKE '%Engineer%' THEN 'Software Developer/Engineer'
                ELSE title 
            END as normalized_title,
            location, 
            COUNT(*) as tally 
        FROM postings 
        GROUP BY normalized_title, location
        ORDER BY tally DESC, normalized_title ASC
    ''')
    summary_rows = cursor.fetchall()
    
    # Fetch clean links for accessible navigation mapping
    cursor.execute('SELECT title, company, location, url FROM postings ORDER BY id ASC')
    all_postings = cursor.fetchall()
    grand_total = len(all_postings)
    
    # Prepare data for text file writing
    lines = []
    lines.append("\n" + "="*95)
    lines.append(f"📋 CONSOLIDATED PIPELINE SUMMARY - Generated: {current_time}")
    lines.append("="*95)
    lines.append(f"{'JOB TITLE (DEDUPLICATED)':<50} | {'LOCATION BOUNDS':<30} | {'TALLY':<5}")
    lines.append("-"*95)
    
    for row in summary_rows:
        title, loc, tally = row
        display_title = title if len(title) <= 48 else title[:45] + "..."
        display_loc = loc if len(loc) <= 28 else loc[:25] + "..."
        lines.append(f"{display_title:<50} | {display_loc:<30} | {tally:<5}")
        
    lines.append("-"*95)
    lines.append(f"🚀 GRAND TOTAL UNIQUE ACTIVE OPPORTUNITIES ACCESSIBLE: {grand_total}")
    lines.append("="*95 + "\n")
    
    lines.append("🔗 ACCESSIBLE APPLICATION DIRECTORY INDEX")
    lines.append("="*95)
    
    for index, job_info in enumerate(all_postings, 1):
        j_title, j_comp, j_loc, j_url = job_info
        lines.append(f"[{index}] {j_title}")
        lines.append(f"    🏢 Company:  {j_comp}")
        lines.append(f"    📍 Location: {j_loc}")
        lines.append(f"    🔗 Direct Link: {j_url}")
        lines.append("    " + "-" * 80)
    
    lines.append("="*95 + "\n")
    
    # Render mini-tally directly into terminal screen
    print("\n" + "="*95)
    print(f"📋 LIVE RUNMETRICS SUMMARY TABLE - Saved: {current_time}")
    print("="*95)
    for row in summary_rows[:15]:  
        print(f"{row[0][:48]:<50} | {row[1][:28]:<30} | {row[2]:<5}")
    print(f"...\n[+] Total True Unique Opportunities Stored in File: {grand_total}")
    print("==================================================================================")
    
    # Save the aggregated summary package directly into job_report.txt
    with open("job_report.txt", "a", encoding="utf-8") as report_file:
        for line in lines:
            report_file.write(line + "\n")
            
    print("💾 Full metrics and deduplicated links appended to: job_report.txt")

# 4. Main Entry Execution Flow 
if __name__ == "__main__":
    db_conn = init_db()
    
    print("==================================================================================")
    print("🚀 Custom Job Board Pipeline Setup")
    print("==================================================================================")
    
    query_input = input("👉 Enter job title queries (separated by commas): ")
    location_input = input("👉 Enter target cities/locations (separated by commas): ")
    
    target_queries = [q.strip() for q in query_input.split(",") if q.strip()]
    target_locations = [l.strip() for l in location_input.split(",") if l.strip()]
    
    if not target_queries or not target_locations:
        print("❌ Error: Minimum input parameters missed.")
        db_conn.close()
        exit()
        
    print("\n==================================================================================")
    print(f"🔄 Launching Sweeper across Grid matrix...")
    print("==================================================================================")
    
    for query in target_queries:
        for location in target_locations:
            fetch_filtered_jobs(query, location, db_conn)
            time.sleep(1.5)
            
    save_and_print_summary(db_conn)
    db_conn.close()