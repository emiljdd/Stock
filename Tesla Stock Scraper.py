

import time
import re
from datetime import datetime
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

def check_tesla_selenium():
    url = "https://finance.yahoo.com/quote/TSLA/press-releases/"
    q4_2024_deliveries = 495570 
    
    buzzwords = {
        "Robotaxi": 0, "Optimus": 0, "FSD": 0, "AI": 0, "Cybercab": 0
    }

    # 1. Setup Chrome Options (Headless = runs in background)
    chrome_options = Options()
    # chrome_options.add_argument("--headless")  # Comment this out if you want to see the browser pop up
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    print(f"[{datetime.now().strftime('%H:%M:%S')}] Launching Browser to Audit Tesla IR...")

    try:
        # 2. Initialize the Browser (automatically downloads correct driver)
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
        
        # 3. Load the Page
        driver.get(url)
        # Give it 5 seconds to render JavaScript
        time.sleep(5) 
        
        # 4. Extract the HTML
        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')
        
        # Close the browser now that we have the data
        driver.quit()

        # ---------------------------------------------------------
        # LOGIC: Find the specific report link
        # ---------------------------------------------------------
        links = soup.find_all('a', href=True)
        target_link = None
        
        for link in links:
            text = link.get_text().lower()
            if "production" in text and "deliveries" in text and "2025" in text:
                target_link = link['href']
                break
        
        if not target_link:
            print("❌ No Q4 2025 Delivery Report found yet.")
            return

        if not target_link.startswith("http"):
            target_link = "https://finance.yahoo.com/quote/TSLA/press-releases/" + target_link
            
        print(f"✅ Report Found! Analyzing: {target_link}")
        
        # ---------------------------------------------------------
        # LOGIC: Fetch the Report Page (Restarting Browser for 2nd Link)
        # ---------------------------------------------------------
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
        driver.get(target_link)
        time.sleep(3)
        report_html = driver.page_source
        driver.quit()
        
        report_soup = BeautifulSoup(report_html, 'html.parser')
        page_text = report_soup.get_text()

        # ---------------------------------------------------------
        # PART A: QUANTITATIVE AUDIT
        # ---------------------------------------------------------
        match = re.search(r'delivered\s+(?:approximately|over)?\s+([\d,]+)\s+vehicles', page_text, re.IGNORECASE)
        
        print("\n" + "="*40)
        print("PART A: FINANCIAL PERFORMANCE")
        print("="*40)
        
        deliveries_found = False
        if match:
            deliveries_found = True
            current_deliveries = int(match.group(1).replace(',', ''))
            variance = current_deliveries - q4_2024_deliveries
            pct_change = (variance / q4_2024_deliveries) * 100
            
            print(f"🚗 Q4 2025 Deliveries: {current_deliveries:,}")
            print(f"📉 Q4 2024 Baseline:   {q4_2024_deliveries:,}")
            print(f"📊 YoY Variance:       {variance:+,} ({pct_change:+.2f}%)")
            
            if pct_change < 0:
                print("⚠️  STATUS: NEGATIVE GROWTH")
            else:
                print("🚀 STATUS: POSITIVE GROWTH")
        else:
            print("⚠️  Could not parse specific delivery number.")

        # ---------------------------------------------------------
        # PART B: NARRATIVE AUDIT
        # ---------------------------------------------------------
        print("\n" + "="*40)
        print("PART B: NARRATIVE & BUZZWORD CHECK")
        print("="*40)
        
        total_buzzwords = 0
        lower_text = page_text.lower()
        
        for word in buzzwords:
            count = lower_text.count(word.lower())
            buzzwords[word] = count
            total_buzzwords += count
            if count > 0:
                print(f"• Mentioned '{word}': {count} times")
        
        if total_buzzwords == 0:
            print("• No future-tech buzzwords found.")
        else:
            print(f"• Total Buzzword Count: {total_buzzwords}")

    except Exception as e:
        print(f"Error: {e}")
        # Ensure driver closes even if error occurs
        try:
            driver.quit()
        except:
            pass

if __name__ == "__main__":
    check_tesla_selenium()