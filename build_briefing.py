import os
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

        raw_subj, enc = decode_header(msg.get("Subject", "Sans titre"))[0]
        if isinstance(raw_subj, bytes):
            subject = raw_subj.decode(enc or "utf-8", errors="ignore")
        else:
            subject = raw_subj
        sender = msg.get("From", "Inconnu")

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
    today_str = datetime.now().strftime("%d/%m/%Y")

    prompt = f"""
    Tu es un directeur exécutif en Banque d'Affaires (M&A / Private Equity) et ancien stratège Taux/FX.
    Rédige le briefing complet en français pour un profil senior (ex-trader FX/Taux, Country Manager E-commerce Allemagne, préparant un retour en fonds Growth/PE ou Corporate M&A).

    DONNÉES DE MARCHÉ RÉELLES :
    {json.dumps(markets, ensure_ascii=False)}

    NEWSLETTERS REÇUES (libellé veille-finance) :
    {json.dumps(newsletters, ensure_ascii=False)}

    Génère un JSON strict respectant exactement ce schéma :
    {{
      "date": "{today_str}",
      "market_analyses": {{
        "US 10Y": "Micro-analyse en 2 phrases de la dynamique du 10 ans US et impact valorisation.",
        "DAX": "Micro-analyse en 2 phrases du marché actions allemand.",
        "S&P 500": "Micro-analyse en 2 phrases du S&P 500.",
        "EuroStoxx 50": "Micro-analyse en 2 phrases de l'indice européen.",
        "EUR/USD": "Micro-analyse en 2 phrases de la paire EUR/USD et différentiel de taux.",
        "BTC": "Micro-analyse en 2 phrases de la liquidité crypto / corrélation macro."
      }},
      "yield_curve": {{
        "maturities": ["3M", "2Y", "5Y", "10Y", "30Y"],
        "us_rates": [4.30, 4.15, 4.18, 4.28, 4.48],
        "de_rates": [2.75, 2.15, 2.22, 2.40, 2.62],
        "commentary": "Analyse de 3 phrases sur la pente des courbes US et Allemagne (Bund) et le coût du financement LBO/High Yield en Europe."
      }},
      "daily": {{
        "audio_script": "Script oral fluide de 90 secondes en français résumant les taux, les deals clés et les concepts du jour.",
        "macro_takeaway": "Analyse de 3-4 phrases sur les mouvements de taux/indices et leur impact sur le coût de la dette LBO et les multiples.",
        "top_2_picks": [
          {{
            "source": "Nom propre de la newsletter",
            "headline": "Titre percutant de l'info retenue",
            "region": "Europe | North_America | Asia | MENA",
            "why_it_matters": "Impact concret en 2-3 phrases (multiples, structuration, e-commerce/retail, dette)."
          }}
        ]
      }},
      "weekly": {{
        "audio_script": "Script oral hebdomadaire de 90 secondes synthétisant la tendance de fond de la semaine sur les taux et le M&A.",
        "macro_takeaway": "Synthèse hebdomadaire des grandes rotations sectorielles, annonces banques centrales (Fed/BCE) et fenêtres d'émission.",
        "top_2_picks": [
          {{
            "source": "Tendance Hebdo",
            "headline": "Thème structurel de la semaine en PE / M&A",
            "region": "Europe",
            "why_it_matters": "Ce qu'il faut retenir pour la valorisation et les levées de fonds."
          }}
        ]
      }},
      "radar_deals": [
        {{
          "target": "Nom de la cible / société",
          "acquirer": "Fonds ou acquéreur",
          "deal_type": "PE | Growth | M&A",
          "region": "Europe | North_America | Asia | MENA",
          "metric": "Montant ou multiple estimé (ex: 450M€ / ~11x EBITDA)",
          "thesis": "Thèse d'investissement ou logique stratégique en 2 phrases."
        }}
      ],
      "all_newsletters_digest": [
        {{
          "source": "Expéditeur",
          "subject": "Sujet du mail",
          "region": "Europe | North_America | Asia | MENA",
          "mini_summary": "Résumé ultra-clair en 2 phrases maximum."
        }}
      ],
      "interview_concepts": {{
        "market_finance": {{
          "title": "Nom d'un concept pointu de finance de marché (taux, dérivés, crédit, FX, vol)",
          "definition": "Définition limpide en 1 phrase prête à dire en entretien.",
          "mechanics": "Explication technique concise (3-4 phrases) de son fonctionnement et de son utilité.",
          "interview_trap": "Le piège ou la nuance que les candidats ratent souvent."
        }},
        "ma_pe": {{
          "title": "Nom d'un concept clé M&A / Private Equity / LBO / Valorisation",
          "definition": "Définition limpide en 1 phrase prête à dire en entretien.",
          "mechanics": "Explication technique concise (3-4 phrases) de son impact sur un deal ou un modèle LBO.",
          "interview_trap": "Le piège classique en entretien sur ce sujet."
        }}
      }}
    }}
    Note : Utilise les vrais taux US (3M, 5Y, 10Y, 30Y) fournis dans DONNÉES DE MARCHÉ pour remplir us_rates (et estime le 2Y US de manière cohérente ainsi que la courbe Bund de_rates selon les données/newsletters). Extrais 3 à 5 deals concrets mentionnés dans les newsletters (ou deals majeurs très récents si peu de newsletters) pour radar_deals.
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
                print(f"[{model_name}] Tentative {attempt}/{max_attempts} échouée : {e}")
                if attempt < max_attempts:
                    print("Nouvelle tentative dans 2 minutes...")
                    time.sleep(120)

        if response is not None:
            break

    if response is None:
        raise last_error

    data = json.loads(response.text)
    analyses = data.get("market_analyses", {})
    for m in markets:
        m["analysis"] = analyses.get(m["label"], "Mouvement suivi en séance selon les anticipations de taux et la liquidité globale.")
    data["markets"] = markets
    return data


if __name__ == "__main__":
    markets_data = fetch_market_data()
    mails_data = fetch_recent_newsletters()
    briefing = generate_briefing(markets_data, mails_data)
    with open("briefing.json", "w", encoding="utf-8") as f:
        json.dump(briefing, f, ensure_ascii=False, indent=2)
    print("briefing.json généré.")
