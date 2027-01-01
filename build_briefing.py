import os
import re
import json
import wave
import time
from datetime import datetime
import yfinance as yf
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

MODELS_TEXT = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]

LAB_MODULES = [
    ("Equities & Options", "Valuation, Greeks (Delta/Gamma/Vega/Theta), volatility skew, vanna/charm, and hedging/monetization strategies (collars, call overwriting, put spreads) on concentrated family office holdings."),
    ("Fixed Income & Credit", "Sovereign and corporate bonds, modified duration & convexity, credit spreads (IG/HY), subordinated debt (AT1/CoCos, triggers, extension risk) and hybrid capital."),
    ("Yield Curves & IR Derivatives", "US vs EU yield curve trades (steepeners/flatteners, butterflies), Interest Rate Swaps (IRS), Basis Swaps, Cross-Currency Swaps (XCCY), and Swaptions (payer/receiver, vol surface)."),
    ("Advanced FX & Liquidity", "G10 spot/forwards, FX swaps & CIP basis, NDFs, vanilla and exotic FX options (barriers, risk reversals, strangles), and hedging multi-currency family office portfolios."),
    ("Structured Products (OTC)", "Bespoke EMTNs, autocallables (barrier levels, worst-of, memory coupons), reverse convertibles, capital-protected notes, and issuer credit risk / pricing decomposition."),
    ("Portfolio Construction & Risk", "Multi-asset sizing, VaR / Expected Shortfall, drawdown control, correlation regimes (stock-bond correlation), tail-risk hedging, and after-tax / liquidity budgeting for a Single Family Office."),
    ("Cross-Asset Synthesis & Macro Trades", "Connecting central bank policy (Fed/ECB), inflation regimes, curve pricing, credit spreads and equity vol into asymmetric cross-asset expressions with strict capital preservation.")
]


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
        "USD/JPY": "USDJPY=X",
        "BTC": "BTC-USD",
        "MAERSK": "MAERSK-B.CO",
        "HLAG": "HLAG.DE",
        "ZIM": "ZIM",
        "BOAT ETF": "BOAT",
        "DSV": "DSV.CO",
        "KUEHNE": "KNIN.SW",
        "FEDEX": "FDX",
        "ICTSI": "ICT.PS",
        "BRENT": "BZ=F"
    }
    markets = []
    for label, symbol in tickers.items():
        try:
            hist = yf.Ticker(symbol).history(period="10d")
            if len(hist) >= 2:
                decimals = 4 if label == "EUR/USD" else 2
                closes = [round(float(x), decimals) for x in hist["Close"].tail(7).tolist()]
                last, prev = closes[-1], closes[-2]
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


def call_gemini_json(prompt, use_search=False, temperature=0.25):
    client = genai.Client(api_key=GEMINI_API_KEY)
    last_err = None
    search_modes = [True, False] if use_search else [False]

    for search_flag in search_modes:
        for model_name in MODELS_TEXT:
            attempts = 2 if (model_name == MODELS_TEXT[0] and not search_flag) else 1
            for attempt in range(1, attempts + 1):
                try:
                    cfg_args = {"temperature": temperature}
                    if search_flag:
                        cfg_args["tools"] = [{"google_search": {}}]
                    else:
                        cfg_args["response_mime_type"] = "application/json"
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(**cfg_args)
                    )
                    raw = resp.text.strip()
                    raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.IGNORECASE)
                    raw = re.sub(r"^```\s*|\s*```$", "", raw)
                    return json.loads(raw)
                except Exception as e:
                    last_err = e
                    print(f"[{model_name} | search={search_flag}] Attempt {attempt}/{attempts} failed: {e}")
                    if "429" in str(e) and search_flag:
                        break
                    if attempt < attempts:
                        time.sleep(20)
    raise last_err


def generate_macro_and_ideas(markets):
    today_str = datetime.now().strftime("%b %d, %Y")
    prompt = f"""
    You are a Senior Multi-Asset Portfolio Manager / Trader at a premier Single Family Office (MeritInvest style: liquid multi-asset investing, capital preservation, asymmetric risk/reward, no benchmark constraint, strong drawdown sensitivity, no commodities or energy).
    Current date: {today_str}.
    Use Google Search for the latest 24h liquid market developments (Fed/ECB, inflation, growth, US/EU yield curves, G10 FX, equities, credit).

    LIVE MARKET DATA:
    {json.dumps(markets, ensure_ascii=False)}

    Return ONLY valid JSON (no markdown fences) matching this exact schema:
    {{
      "date": "{today_str}",
      "market_regime": "2-4 word regime tag (e.g., Steepening & Selective Risk)",
      "catalysts": [
        "Key catalyst 1 with timing/context",
        "Key catalyst 2",
        "Key catalyst 3"
      ],
      "macro_takeaway": "4-5 sentence sharp synthesis of the last 24h in liquid markets (Fed/ECB, curves, credit, equities, G10 FX) focused on capital preservation and liquidity.",
      "audio_script": "Smooth 90-second Bloomberg-style spoken briefing in English summarizing the market regime, key moves, and the 2 trade ideas below.",
      "market_analyses": {{
        "US 10Y": "2-sentence trader takeaway on US 10Y dynamics and duration/valuation impact.",
        "S&P 500": "2-sentence trader takeaway on S&P 500 positioning and vol.",
        "EuroStoxx 50": "2-sentence trader takeaway on European equities.",
        "DAX": "2-sentence trader takeaway on DAX and industrial/export beta.",
        "EUR/USD": "2-sentence trader takeaway on EUR/USD rate differentials and carry.",
        "VIX": "2-sentence trader takeaway on implied vs realized vol and hedging cost.",
        "BTC": "2-sentence trader takeaway on BTC liquidity correlation."
      }},
      "yield_curve": {{
        "maturities": ["3M", "2Y", "5Y", "10Y", "30Y"],
        "us_rates": [4.30, 4.15, 4.18, 4.28, 4.48],
        "de_rates": [2.75, 2.15, 2.22, 2.40, 2.62],
        "commentary": "3-sentence read on US vs Bund curve slope, carry/roll-down, and duration risk."
      }},
      "trade_ideas": [
        {{
          "asset_class": "Equities / Options",
          "direction": "LONG | SHORT | RELATIVE VALUE | VOL",
          "title": "Actionable equity or equity-options trade idea",
          "structure": "Exact liquid expression (e.g., 3M Call Spread, Collar, Pair Trade)",
          "entry": "Entry level / trigger",
          "target": "Target level",
          "stop": "Invalidation / stop-loss level",
          "risk_reward": "e.g., 1 : 2.8",
          "thesis": "3 sentences covering fundamental/macro catalyst and asymmetry.",
          "drawdown_risk": "1-2 sentences on max loss, vol/decay, and risk management.",
          "pitch_60s": "Concise 60-second oral pitch structured as: Thesis -> Expression -> Carry/Convexity -> Invalidation (ready to deliver in an interview with a CIO)."
        }},
        {{
          "asset_class": "Fixed Income / Rates / Credit",
          "direction": "LONG | SHORT | STEEPENER | FLATTENER | SPREAD",
          "title": "Actionable sovereign, credit, AT1, IRS or swaption trade idea",
          "structure": "Exact liquid expression (e.g., 2s10s USD steepener via IRS, Senior/AT1, receiver swaption)",
          "entry": "Entry level / bps",
          "target": "Target level / bps",
          "stop": "Invalidation / stop-loss",
          "risk_reward": "e.g., 1 : 2.5",
          "thesis": "3 sentences covering macro/curve/spread logic, carry and convexity.",
          "drawdown_risk": "1-2 sentences on DV01, jump-to-default or curve risk.",
          "pitch_60s": "Concise 60-second oral pitch structured as: Thesis -> Expression -> Carry/Convexity -> Invalidation."
        }}
      ]
    }}
    Note: Populate us_rates using real market data for 3M, 5Y, 10Y, 30Y and coherently estimate 2Y US and German Bund de_rates based on current search data.
    """
    return call_gemini_json(prompt, use_search=True, temperature=0.25)


def generate_lab_and_quiz():
    day_idx = datetime.now().timetuple().tm_yday % len(LAB_MODULES)
    theme_title, theme_scope = LAB_MODULES[day_idx]
    today_str = datetime.now().strftime("%b %d, %Y")

    prompt = f"""
    You are a Head of Trading & Structuring coaching a Senior Trader candidate for a top-tier Single Family Office (MeritInvest / Saadé family holding).
    Strictly liquid markets & OTC derivatives (NO commodities, NO energy).
    Today's revision module: "{theme_title}"
    Scope: {theme_scope}

    Return ONLY valid JSON matching this exact schema:
    {{
      "date": "{today_str}",
      "theme": "{theme_title}",
      "headline": "Sharp technical title for today's module",
      "executive_summary": "3-4 sentence high-level takeaway tailored to a Family Office mandate.",
      "key_mechanisms": [
        {{
          "title": "Mechanism / Formula 1",
          "detail": "Clear 3-4 sentence technical explanation including valuation intuition or Greeks."
        }},
        {{
          "title": "Mechanism / Formula 2",
          "detail": "Clear 3-4 sentence technical explanation including valuation intuition or Greeks."
        }},
        {{
          "title": "Mechanism / Formula 3",
          "detail": "Clear 3-4 sentence technical explanation including valuation intuition or Greeks."
        }}
      ],
      "practical_case": {{
        "title": "Concrete Family Office allocation or structuring case",
        "scenario": "Realistic numerical scenario (portfolio constraint, risk, tax/liquidity context).",
        "solution": "Step-by-step structuring, pricing intuition, hedging, and P&L profile."
      }},
      "trap_questions": [
        {{
          "question": "Tough technical interview question 1",
          "answer": "Precise, institutional answer (3-4 sentences) highlighting the exact trap."
        }},
        {{
          "question": "Tough technical interview question 2",
          "answer": "Precise, institutional answer (3-4 sentences) highlighting the exact trap."
        }},
        {{
          "question": "Tough technical interview question 3",
          "answer": "Precise, institutional answer (3-4 sentences) highlighting the exact trap."
        }}
      ],
      "flashcards": [
        {{"id": "{theme_title[:3].lower()}-1", "front": "Concise technical term or question 1", "back": "Crisp 1-2 sentence interview-ready answer."}},
        {{"id": "{theme_title[:3].lower()}-2", "front": "Concise technical term or question 2", "back": "Crisp 1-2 sentence interview-ready answer."}},
        {{"id": "{theme_title[:3].lower()}-3", "front": "Concise technical term or question 3", "back": "Crisp 1-2 sentence interview-ready answer."}},
        {{"id": "{theme_title[:3].lower()}-4", "front": "Concise technical term or question 4", "back": "Crisp 1-2 sentence interview-ready answer."}},
        {{"id": "{theme_title[:3].lower()}-5", "front": "Concise technical term or question 5", "back": "Crisp 1-2 sentence interview-ready answer."}},
        {{"id": "{theme_title[:3].lower()}-6", "front": "Concise technical term or question 6", "back": "Crisp 1-2 sentence interview-ready answer."}}
      ],
      "mcqs": [
        {{
          "question": "Multiple choice technical question 1",
          "options": ["Option A", "Option B", "Option C", "Option D"],
          "correct_index": 0,
          "explanation": "Concise 2-sentence technical explanation."
        }},
        {{
          "question": "Multiple choice technical question 2",
          "options": ["Option A", "Option B", "Option C", "Option D"],
          "correct_index": 1,
          "explanation": "Concise 2-sentence technical explanation."
        }},
        {{
          "question": "Multiple choice technical question 3",
          "options": ["Option A", "Option B", "Option C", "Option D"],
          "correct_index": 2,
          "explanation": "Concise 2-sentence technical explanation."
        }},
        {{
          "question": "Multiple choice technical question 4",
          "options": ["Option A", "Option B", "Option C", "Option D"],
          "correct_index": 3,
          "explanation": "Concise 2-sentence technical explanation."
        }}
      ]
    }}
    """
    return call_gemini_json(prompt, use_search=False, temperature=0.3)


def update_history(lab_module, filename="history.json", max_items=14):
    history = []
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []
    history = [h for h in history if h.get("date") != lab_module.get("date")]
    history.insert(0, lab_module)
    history = history[:max_items]
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    return history


def generate_audio_file(script_text, filename="briefing.wav", voice_name="Charon"):
    client = genai.Client(api_key=GEMINI_API_KEY)
    for model_name in ["gemini-3.8-flash", "gemini-3-flash-preview", "gemini-2.5-flash-preview-tts"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=f"Read this institutional trading desk morning briefing naturally and crisply:\n\n{script_text}",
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
        print("briefing.wav generated via edge-tts fallback.")
    except Exception as e:
        print(f"Fallback audio failed: {e}")


if __name__ == "__main__":
    markets_data = fetch_market_data()
    briefing = generate_macro_and_ideas(markets_data)
    lab = generate_lab_and_quiz()

    analyses = briefing.get("market_analyses", {})
    for m in markets_data:
        m["analysis"] = analyses.get(m["label"], "Tracked on rates expectations, vol, and global liquidity.")
    briefing["markets"] = markets_data
    briefing["lab"] = lab

    history = update_history(lab)
    briefing["lab_history"] = [
        {"date": h.get("date"), "theme": h.get("theme"), "headline": h.get("headline")}
        for h in history
    ]

    with open("briefing.json", "w", encoding="utf-8") as f:
        json.dump(briefing, f, ensure_ascii=False, indent=2)
    print("briefing.json generated.")

    audio_text = briefing.get("audio_script", "")
    if audio_text:
        generate_audio_file(audio_text, voice_name="Charon")
