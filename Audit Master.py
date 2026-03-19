# -*- coding: utf-8 -*-
"""
Created on Tue Dec 23 10:58:12 2025

@author: ejdiguilio
"""

import cloudscraper
import pandas as pd
from bs4 import BeautifulSoup
import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
import statistics

# ---------------------------------------------------------
# SETUP: Initialize the NLP Engine
# ---------------------------------------------------------
def setup_nlp():
    try:
        nltk.data.find('vader_lexicon')
    except LookupError:
        print("⏳ Initializing Sentiment Engine (One-time download)...")
        nltk.download('vader_lexicon', quiet=True)
    return SentimentIntensityAnalyzer()

# ---------------------------------------------------------
# CORE: The Audit Function
# ---------------------------------------------------------
def run_audit():
    # 1. Dynamic User Input
    ticker = input("Enter Stock Ticker (e.g., TSLA, NVDA, AAPL): ").upper()
    print(f"\n🔎 Initiating Audit Protocol for: {ticker}...")
    
    # 2. Scrape FinViz (Standardized Data Source)
    url = f"https://finviz.com/quote.ashx?t={ticker}&p=d"
    scraper = cloudscraper.create_scraper()
    
    try:
        response = scraper.get(url)
        if response.status_code == 404:
            print("❌ Error: Ticker not found.")
            return

        soup = BeautifulSoup(response.text, 'html.parser')
        
        # -------------------------------------------------------
        # PART A: FINANCIAL HEALTH CHECK
        # -------------------------------------------------------
        data_table = soup.find('table', class_='snapshot-table2')
        financial_data = {}
        
        if data_table:
            rows = data_table.find_all('tr')
            for row in rows:
                cols = row.find_all('td')
                for i in range(0, len(cols), 2):
                    financial_data[cols[i].text.strip()] = cols[i+1].text.strip()
        else:
            print("⚠️ Warning: Financial table not found (ETF or Delisted?)")

        # -------------------------------------------------------
        # PART B: REPUTATION & SENTIMENT SCAN
        # -------------------------------------------------------
        news_table = soup.find('table', id='news-table')
        headlines = []
        
        if news_table:
            # FinViz news rows are <tr>. The date is only in the first row of the day.
            rows = news_table.find_all('tr')
            
            # Limit to last 15 headlines for relevance
            for row in rows[:15]: 
                # The headline text is always in the <a> tag
                link = row.find('a')
                if link:
                    headlines.append(link.text)
        
        # -------------------------------------------------------
        # PART C: CALCULATE RISK SCORES
        # -------------------------------------------------------
        analyzer = setup_nlp()
        sentiment_scores = []
        
        print("\n" + "="*50)
        print(f"📊 AUDIT REPORT: {ticker}")
        print("="*50)

        # 1. Financial Snapshot
        print(f"🔹 FINANCIAL METRICS:")
        metrics_to_show = ['P/E', 'Forward P/E', 'PEG', 'Debt/Eq', 'ROI', 'Short Float']
        
        for m in metrics_to_show:
            val = financial_data.get(m, 'N/A')
            print(f"   • {m:<12} : {val}")

        # 2. Sentiment Analysis
        print(f"\n🔹 REPUTATIONAL SENTIMENT (Last 15 Headlines):")
        
        for hl in headlines:
            # Score: -1.0 (Very Negative) to +1.0 (Very Positive)
            score = analyzer.polarity_scores(hl)['compound']
            sentiment_scores.append(score)
            
            # Print only significant outliers (Very Good or Very Bad news)
            if score < -0.3:
                print(f"   🚩 NEGATIVE: \"{hl[:60]}...\" (Score: {score})")
            elif score > 0.3:
                print(f"   ✅ POSITIVE: \"{hl[:60]}...\" (Score: {score})")

        # 3. The Final Verdict
        avg_sentiment = statistics.mean(sentiment_scores) if sentiment_scores else 0
        
        print("-" * 50)
        print(f"📝 AUDIT CONCLUSION:")
        
        # Logic to determine the 'Audit Opinion'
        if avg_sentiment > 0.15:
            sentiment_status = "Positive (Bullish)"
        elif avg_sentiment < -0.15:
            sentiment_status = "Negative (Bearish)"
        else:
            sentiment_status = "Neutral / Mixed"
            
        print(f"   • Sentiment Signal : {sentiment_status} (Avg Score: {avg_sentiment:.2f})")
        
        # Contextual warning based on P/E vs Sentiment
        pe_ratio = financial_data.get('P/E', '0')
        if pe_ratio != '-':
            try:
                pe_val = float(pe_ratio)
                if pe_val > 50 and avg_sentiment < 0:
                    print("   ⚠️ RISK ALERT: High Valuation (P/E > 50) + Negative Sentiment.")
                    print("      Interpretation: High risk of correction.")
            except:
                pass

        print("-" * 50)

    except Exception as e:
        print(f"System Error: {e}")

if __name__ == "__main__":
    run_audit()