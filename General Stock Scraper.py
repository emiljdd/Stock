# -*- coding: utf-8 -*-
"""
Created on Tue Dec 23 10:52:12 2025

@author: ejdiguilio
"""

import cloudscraper
import pandas as pd
from bs4 import BeautifulSoup

def scrape_stock_data():
    # 1. User Input: Dynamic Ticker Selection
    ticker = input("Enter Stock Ticker (e.g., TSLA, AAPL, NVDA): ").upper()
    
    print(f"\n🔎 Auditing data for: {ticker}...")
    
    # 2. Target URL (FinViz Standardized Layout)
    url = f"https://finviz.com/quote.ashx?t={ticker}&p=d"
    
    # 3. Initialize Scraper
    scraper = cloudscraper.create_scraper()
    
    try:
        response = scraper.get(url)
        if response.status_code == 404:
            print("❌ Error: Ticker not found. Please check the symbol.")
            return

        soup = BeautifulSoup(response.text, 'html.parser')

        # 4. Locate the specific "Snapshot" Data Table
        # FinViz stores all key metrics in a table with class 'snapshot-table2'
        table = soup.find('table', class_='snapshot-table2')
        
        if not table:
            print("❌ Error: Could not find data table. The ticker might be delisted or ETF.")
            return

        # 5. Parse the Table
        # The table is arranged in rows where cells are: [Label] [Value] [Label] [Value] ...
        data = {}
        rows = table.find_all('tr')
        
        for row in rows:
            cols = row.find_all('td')
            # Loop through columns in steps of 2 (Label -> Value)
            for i in range(0, len(cols), 2):
                key = cols[i].text.strip()
                value = cols[i+1].text.strip()
                data[key] = value

        # 6. Convert to Pandas for "Audit View"
        # We create a clean DataFrame to display the metrics
        df = pd.DataFrame(list(data.items()), columns=['Metric', 'Value'])
        
        # -------------------------------------------------------
        # DISPLAY: The Executive Summary
        # -------------------------------------------------------
        print("\n" + "="*40)
        print(f"📊 EXECUTIVE SUMMARY: {ticker}")
        print("="*40)
        
        # Define Key Audit Metrics to highlight specifically
        key_audit_metrics = ['Price', 'P/E', 'P/B', 'Market Cap', 'Dividend %', 'ROI', 'Debt/Eq']
        
        for metric in key_audit_metrics:
            if metric in data:
                print(f"{metric:<15} : {data[metric]}")
        
        print("-" * 40)
        
        # Option to save detailed data
        save_q = input("\n💾 Would you like to save the full dataset to CSV? (y/n): ")
        if save_q.lower() == 'y':
            filename = f"{ticker}_audit_data.csv"
            df.to_csv(filename, index=False)
            print(f"✅ Data saved to {filename}")
        else:
            print("✅ Analysis complete.")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    scrape_stock_data()