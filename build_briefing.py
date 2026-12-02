import os
import wave
import time
import re
import json
import imaplib
import email
from html import unescape
from email.header import decode_header
from datetime import datetime, timedelta
import yfinance as yf
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GMAIL_USER = os.environ["GMAIL_USER"]
GMAIL_APP_PASSWORD = os.environ["GMAIL_APP_PASSWORD"]
GMAIL_LABEL = "veille-finance"


def clean_html(raw_html):
    text = re.sub(r"<(script|style).*?>.*?</\1>", "", raw_html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_market_data():
    tickers = {
        "US 10Y": "^TNX",
        "US 5Y": "^FVX",
        "US 30Y": "^TYX",
        "US 3M": "^IRX",
        "S&P 500": "^GSPC",
        "EuroStoxx 50": "^STOXX50E",
        "DAX": "^GDAXI",
        "VIX": "^VIX",
        "EUR/USD": "EURUSD=X",
        "BTC": "BTC-USD"
    }
    markets = []
    for label, symbol in tickers.items():
        try:
            hist = yf.Ticker(symbol).history(period="10d")
            if len(hist) >= 2:
                closes = [round(float(x), 4 if label == "EUR/USD" else 2) for x in hist["Close"].tail(7).tolist()]
                last = closes[-1]
                prev = closes[-2]
                chg = ((last - prev) / prev) * 100
                markets.append({
                    "label": label,
                    "price": last,
                    "change_pct": round(chg, 2),
                    "history_7d": closes
                })
        except Exception:
            continue
    return markets


def fetch_recent_newsletters():
    mail = imaplib.IMAP4_SSL("imap.gmail.com")
    mail.login(GMAIL_USER, GMAIL_APP_PASSWORD)
    status, _ = mail.select(f'"{GMAIL_LABEL}"')
    if status != "OK":
        mail.logout()
        return []

    since_date = (datetime.now() - timedelta(days=4)).strftime("%d-%b-%Y")
    _, msg_nums = mail.search(None, f'(SINCE "{since_date}")')

    newsletters = []
    for num in msg_nums[0].split()[-15:]:
        _, msg_data = mail.fetch(num, "(RFC822)")
        msg = email.message_from_bytes(msg_data[0][1])

        raw_subj, enc = decode_header(msg.get("Subject", "Untitled"))[0]
        if isinstance(raw_subj, bytes):
            subject = raw_subj.decode(enc or "utf-8", errors="ignore")
        else:
            subject = raw_subj
        sender = msg.get("From", "Unknown")

        plain_body, html_body = "", ""
        if msg.is_multipart():
            for part in msg.walk():
                ctype = part.get_content_type()
                if ctype == "text/plain" and not plain_body:
                    plain_body = part.get_payload(decode=True).decode(errors="ignore")
                elif ctype == "text/html" and not html_body:
                    html_body = part.get_payload(decode=True).decode(errors="ignore")
        else:
            payload = msg.get_payload(decode=True).decode(errors="ignore")
            if msg.get_content_type() == "text/html":
                html_body = payload
            else:
                plain_body = payload

        content = plain_body.strip() if plain_body.strip() else clean_html(html_body)
        newsletters.append({
            "sender": sender,
            "subject": subject,
            "content": content[:5000]
        })

    mail.logout()
    return newsletters


def generate_briefing(markets, newsletters):
    client = genai.Client(api_key=GEMINI_API_KEY)
    today_str = datetime.now().strftime("%b %d, %Y")

    prompt = f"""
    You are an Executive Director in Investment Banking (M&A / Private Equity) and former Rates/FX strategist.
    Write a sharp, institutional morning briefing in English for a senior profile (former FX/Rates trader, currently Country Manager E-commerce Germany, preparing a move into Growth/PE funds or Corporate M&A).

    REAL MARKET DATA:
    {json.dumps(markets, ensure_ascii=False)}

    RECEIVED NEWSLETTERS (label veille-finance):
    {json.dumps(newsletters, ensure_ascii=False)}

    Return a strict JSON object matching this exact schema:
    {{
      "date": "{today_str}",
      "market_analyses": {{
        "US 10Y": "2-sentence micro-analysis of US 10Y yield dynamics and valuation impact.",
        "DAX": "2-sentence micro-analysis of German equities.",
        "S&P 500": "2-sentence micro-analysis of S&P 500.",
        "EuroStoxx 50": "2-sentence micro-analysis of European equities.",
        "EUR/USD": "2-sentence micro-analysis of EUR/USD and rate differential.",
        "BTC": "2-sentence micro-analysis of crypto liquidity / macro correlation."
      }},
      "yield_curve": {{
        "maturities": ["3M", "2Y", "5Y", "10Y", "30Y"],
        "us_rates": [4.30, 4.15, 4.18, 4.28, 4.48],
        "de_rates": [2.75, 2.15, 2.22, 2.40, 2.62],
        "commentary": "3-sentence analysis of US vs German Bund curve slope and LBO/High Yield financing cost."
      }},
      "daily": {{
        "audio_script": "Smooth 90-second spoken script in English summarizing rates, key deals and daily interview concepts.",
        "macro_takeaway": "3-4 sentence analysis of rate/index moves and impact on LBO debt cost and multiples.",
        "top_2_picks": [
          {{
            "source": "Clean newsletter name",
            "headline": "Punchy headline",
            "region": "Europe | North_America | Asia | MENA",
            "why_it_matters": "Concrete 2-3 sentence impact (multiples, structuring, e-commerce/retail, debt)."
          }}
        ]
      }},
      "weekly": {{
        "audio_script": "Smooth 90-second weekly spoken script summarizing underlying weekly trends in rates and M&A.",
        "macro_takeaway": "Weekly synthesis of sector rotations, central bank signals (Fed/ECB) and issuance windows.",
        "top_2_picks": [
          {{
            "source": "Weekly Theme",
            "headline": "Structural theme of the week in PE / M&A",
            "region": "Europe",
            "why_it_matters": "Key takeaways for valuations and fundraising."
          }}
        ]
      }},
      "radar_deals": [
        {{
          "target": "Target company",
          "acquirer": "Fund or acquirer",
          "deal_type": "PE | Growth | M&A",
          "region": "Europe | North_America | Asia | MENA",
          "metric": "Amount or estimated multiple (e.g., €450M / ~11x EBITDA)",
          "thesis": "Investment thesis or strategic rationale in 2 sentences."
        }}
      ],
      "all_newsletters_digest": [
        {{
          "source": "Sender",
          "subject": "Email subject",
          "region": "Europe | North_America | Asia | MENA",
          "mini_summary": "Ultra-clear summary in 2 sentences max."
        }}
      ],
      "interview_concepts": {{
        "market_finance": {{
          "title": "Sharp capital markets concept (rates, derivatives, credit, FX, vol)",
          "definition": "Crisp 1-sentence interview-ready definition.",
          "mechanics": "Concise technical explanation (3-4 sentences) of how it works and why it matters.",
          "interview_trap": "Common pitfall or nuance candidates miss."
        }},
        "ma_pe": {{
          "title": "Key M&A / Private Equity / LBO / Valuation concept",
          "definition": "Crisp 1-sentence interview-ready definition.",
          "mechanics": "Concise technical explanation (3-4 sentences) of its impact on a deal or LBO model.",
          "interview_trap": "Classic interview trap on this topic."
        }}
      }}
    }}

    Notes: Use the real US rates (3M, 5Y, 10Y, 30Y) from REAL MARKET DATA to populate us_rates (and coherently estimate 2Y US and German Bund de_rates). Extract 3 to 5 concrete deals from the newsletters (or very recent major deals if few newsletters) for radar_deals.
    """

    models_to_try = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3-flash-preview"]
    response = None
    last_error = None

    for model_name in models_to_try:
        max_attempts = 3 if model_name == "gemini-3.8-flash" else 1

        for attempt in range(1, max_attempts + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.25
                    )
                )
                break
            except Exception as e:
                last_error = e
                print(f"[{model_name}] Attempt {attempt}/{max_attempts} failed: {e}")
                if attempt < max_attempts:
                    print("Retrying in 2 minutes...")
                    time.sleep(120)

        if response is not None:
            break

    if response is None:
        raise last_error

    data = json.loads(response.text)
    analyses = data.get("market_analyses", {})
    for m in markets:
        m["analysis"] = analyses.get(m["label"], "Tracked intraday on rates expectations and global liquidity flows.")
    data["markets"] = markets
    return data

def generate_audio_file(script_text, filename="briefing.wav", voice_name="Charon"):
    client = genai.Client(api_key=GEMINI_API_KEY)
    for model_name in ["gemini-3.8-flash", "gemini-3-flash-preview", "gemini-2.5-flash-preview-tts"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=f"Read this financial morning briefing naturally like a Bloomberg anchor:\n\n{script_text}",
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                        )
                    )
                )
            )
            audio_bytes = response.candidates[0].content.parts[0].inline_data.data
            with wave.open(filename, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(audio_bytes)
            print(f"briefing.wav generated via {model_name}.")
            return
        except Exception as e:
            print(f"Gemini audio failed on {model_name}: {e}")

    try:
        import asyncio
        import edge_tts
        asyncio.run(edge_tts.Communicate(script_text, "en-US-AndrewNeural").save(filename))
        print("briefing.wav generated via neural fallback.")
    except Exception as e:
        print(f"Fallback audio failed: {e}")


if __name__ == "__main__":
    markets_data = fetch_market_data()
    mails_data = fetch_recent_newsletters()
    briefing = generate_briefing(markets_data, mails_data)
    with open("briefing.json", "w", encoding="utf-8") as f:
        json.dump(briefing, f, ensure_ascii=False, indent=2)
    print("briefing.json generated.")

    audio_text = briefing.get("daily", {}).get("audio_script", "")
    if audio_text:
        generate_audio_file(audio_text, voice_name="Charon")
        
