# -*- coding: utf-8 -*-
"""
YanCommerce BI Assistant - YanAgent (Version avec mapping sémantique & conseils)
Fonctionnalités :
  - YanAgent : mode SQL (recherche intelligente de produits) ou mode Conseil (Darija)
  - Chatbot trilingue classique (fallback)
  - Analyse prédictive, scanner, dashboard, prédictions ML, historique session
"""

from flask import Flask, render_template, request, jsonify, send_file, session
from flask_cors import CORS
import sqlite3
import re
import os
import json
import base64
from datetime import datetime
from pathlib import Path

from ml_predictor import StockPredictor
from report_generator import generate_pdf_report, generate_excel_report
from invoice_scanner import process_invoice_file, save_articles_to_db, analyze_invoice_with_ai

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'yancommerce-secret-key-2025')
CORS(app)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yancommerce.db")
UPLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
ALLOWED_EXT = {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp'}
os.makedirs(UPLOADS_DIR, exist_ok=True)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

# =============================================================================
# BASE DE DONNÉES
# =============================================================================
def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def execute_query(sql, params=()):
    conn = get_db_connection()
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()

# =============================================================================
# DÉTECTION DE LANGUE
# =============================================================================
def detect_language(text):
    text_lower = text.lower()
    if re.search(r'[\u0600-\u06FF]', text):
        if any(w in text_lower for w in ['شحال', 'واش', 'كيفاش', 'بغيت', 'فين']):
            return 'darija'
        return 'arabic'
    french_words = ['le', 'la', 'les', 'des', 'un', 'une', 'du', 'de', 'et', 'ou',
                    'quel', 'combien', 'produit', 'article', 'stock', 'prix', 'marge',
                    'sur', 'pour', 'avec', 'sans', 'dans', 'par', 'plus', 'moins']
    french_score = sum(1 for w in french_words if re.search(r'\b' + w + r'\b', text_lower))
    if french_score > 0:
        return 'french'
    english_words = ['the', 'this', 'that', 'these', 'those', 'show', 'me', 'give',
                     'list', 'price', 'stock', 'margin', 'profit', 'low', 'high',
                     'what', 'which', 'where', 'how', 'many', 'much', 'best', 'top']
    if any(w in text_lower for w in english_words):
        return 'english'
    return 'french'

# =============================================================================
# YANAGENT : mapping sémantique et génération SQL
# =============================================================================
def yanagent_generate_sql(user_question):
    """
    Traduit une question libre en requête SQL sur la table 'articles'
    avec mapping sémantique pour les produits marocains.
    Retourne (sql, type) ou (None, None) si la question n'est pas du type produit/stock.
    """
    q = user_question.lower()
    # Détection des intentions de conseil ou salutation
    conseil_keywords = ['salam', 'ahlan', 'bonjour', 'hello', 'نصائح', 'نصيحة', 'conseil', 'conseils',
                        'كيفاش نسير', 'كيفاش ندير', 'stratégie', 'advice', 'what should i do']
    if any(k in q for k in conseil_keywords):
        return None, 'conseil'  # sera traité en mode conseil

    # Détection des produits / stock
    # Map des synonymes vers les termes réels dans la base
    mapping = {
        'ciment': ['سيمة', 'sima', 'cima', 'ciment', 'اسمنت', 'smant', 'sment'],
        'peinture': ['صباغة', 'sba8a', 'sbaxa', 'peinture', 'pinture', 'دهان', 'dahane'],
        'fer': ['حديد', 'hdid', 'fer', 'hadid', '7did'],
        'tuyau': ['قوادس', 'tiyowat', 'pvc', 'tuyau', 'qawadas', 'tuyo'],
        'stock_faible': ['مخزون خفيف', 'stock faible', 'rupture', 'sl3a t9ada', 'نفاد', 'شحيح']
    }
    
    # Vérifier si la question concerne le stock faible
    if any(k in q for k in mapping['stock_faible']):
        return "SELECT designation_fr as designation, stock_actuel as stock, fournisseur FROM articles WHERE stock_actuel < 50 ORDER BY stock_actuel ASC", 'sql_stock_faible'
    
    # Détection d'un produit spécifique
    for produit, mots in mapping.items():
        if produit == 'stock_faible':
            continue
        for mot in mots:
            if mot in q:
                # Générer requête LIKE sur designation_fr
                term = produit.capitalize()
                return f"SELECT designation_fr as designation, stock_actuel as stock, fournisseur FROM articles WHERE designation_fr LIKE '%{term}%'", 'sql_produit'
    
    # Si la question mentionne "stock", "prix", "fournisseur" mais sans produit spécifique
    if any(k in q for k in ['stock', 'مخزون', 'inventaire', 'prix', 'fournisseur', 'supplier']):
        # Requête générique : tous les produits
        return "SELECT designation_fr as designation, stock_actuel as stock, fournisseur FROM articles ORDER BY designation_fr LIMIT 20", 'sql_liste'
    
    # Aucune correspondance -> laisser le traitement classique
    return None, None

def yanagent_conseil_darija():
    """Retourne 3 conseils pratiques en darija marocaine."""
    return """📌 **نصائح للتسيير المخزون**:\n
1. **الدارة ديال المنتجات**: دير دائما "FIFO" (اللي دخل أول يخرج أول) باش ما تفسدش المنتجات القديمة.\n
2. **مخزون الأمان**: حافض على 20% زيادة فاش كاتطلب، باش ما يطرا لكش نقص فجائي.\n
3. **الإحصاء الدوري**: كل شهر دير جرد (inventaire) و قارن مع النظام، راك غادي تلقى الأخطاء بسرعة.\n
💡 **نصيحة إضافية**: راقب المنتجات اللي فيها أعلى هامش ربح و خليها دايما فالمخزون."""

# =============================================================================
# ANCIENNES FONCTIONS (intentions classiques) - gardées pour fallback
# =============================================================================
def clean_code_extraction(question):
    patterns = [
        r'(?:infos?\s+sur\s+)?([A-Z]{2,}[-_]?[A-Z0-9]{2,})',
        r'(?:donne\s+moi\s+)?([A-Z]{2,}[-_]?[A-Z0-9]{2,})',
        r'\b([A-Z]{2,5}[-_]?[A-Z0-9]{2,6})\b',
    ]
    for pat in patterns:
        match = re.search(pat, question, re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return None

def extract_entities(question):
    q = question.lower()
    entities = {
        "intent": None,
        "search_term": None,
        "fournisseur": None,
        "date": None,
        "limit": 10
    }
    # 1. Predictive advice
    if any(k in q for k in ['conseil', 'conseils', 'que dois-je acheter', 'que faut-il acheter',
                            'prédiction', 'prédictions', 'tendance', 'analyse de stock',
                            'recommande', 'stratégie', 'advice', 'what should i buy', 'predict',
                            'forecast', 'trend', 'توقعات', 'نصيحة', 'تنبؤ']):
        entities["intent"] = "predictive_advice"
        return entities
    # 2. Global analysis
    if any(k in q for k in ['analyse', 'global', 'statistiques', 'rapport', 'résumé', 'bilan',
                            'analysis', 'global', 'statistics', 'report', 'overview', 'summary',
                            'تحليل', 'إحصاءات']):
        entities["intent"] = "analysis"
        return entities
    # 3. Top margins
    if (any(k in q for k in ['marge', 'marges', 'rentable', 'profit', 'benefice']) or
        any(k in q for k in ['best margin', 'best margins', 'top margin', 'top margins',
                             'most profitable', 'high margin', 'high margins']) or
        ('margin' in q and ('best' in q or 'top' in q or 'high' in q))):
        limit_match = re.search(r'\b(\d+)\b', q)
        entities["intent"] = "top_margin"
        entities["limit"] = int(limit_match.group(1)) if limit_match else 10
        return entities
    # 4. Product list / prices
    if any(k in q for k in ['liste', 'prix', 'tarif', 'catalogue', 'tous les produits',
                            'list', 'price', 'prices', 'catalog', 'products', 'items', 'all products',
                            'قائمة', 'ثمن', 'اسعار', 'منتجات']):
        entities["intent"] = "product_list"
        return entities
    # 5. Low stock
    if any(k in q for k in ['stock faible', 'rupture', 'critique', 'alerte',
                            'low stock', 'critical stock', 'alert', 'stockout', 'out of stock',
                            'faible', 'bas', 'manque', 'مخزون', 'نفاد', 'شحيح']):
        entities["intent"] = "low_stock"
        return entities
    # 6. Recent products
    if any(k in q for k in ['dernier', 'derniers', 'récent', 'récents', 'nouveau', 'nouveaux',
                            'last', 'recent', 'new', 'latest', 'أحدث', 'جديد', 'الجديدة']):
        limit_match = re.search(r'(\d+)\s*(derniers|récents|last|أحدث)', q)
        entities["intent"] = "recent_products"
        entities["limit"] = int(limit_match.group(1)) if limit_match else 10
        return entities
    # 7. Supplier
    fourn_patterns = [
        r'(?:fournisseur|supplier|مزود)\s*[:]?\s*([\w\s\-]+)',
        r'livr[ée]s? par\s+([\w\s\-]+)',
        r'produits? de\s+([\w\s\-]+)',
        r'supplied by\s+([\w\s\-]+)',
        r'from supplier\s+([\w\s\-]+)'
    ]
    for pat in fourn_patterns:
        match = re.search(pat, q, re.IGNORECASE)
        if match:
            entities["intent"] = "by_fournisseur"
            entities["fournisseur"] = match.group(1).strip()
            return entities
    # 8. Date
    date_match = re.search(r'(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})', question)
    if date_match:
        entities["intent"] = "by_date"
        entities["date"] = date_match.group(1)
        return entities
    # 9. Product code
    code = clean_code_extraction(question)
    if code:
        entities["intent"] = "product_detail"
        entities["search_term"] = code
        return entities
    # 10. Product name (strict)
    stopwords = {
        'le','la','les','des','un','une','du','de','et','ou','pour','avec',
        'quoi','combien','quel','quels','quelle','montre','donne','affiche',
        'شحال','واش','كيفاش','بغيت','عندي','فين','أين',
        'stock', 'prix', 'marge', 'show', 'me', 'give', 'please', 'can', 'you',
        'all', 'the', 'this', 'that', 'these', 'those', 'my', 'your', 'our',
        'best', 'top', 'high', 'low', 'most', 'more', 'very', 'such', 'then',
        'with', 'without', 'from', 'for', 'what', 'which', 'where', 'how'
    }
    words = re.findall(r'\b[a-zA-Z\u0600-\u06FF]{4,}\b', q)
    for w in words:
        if w.lower() not in stopwords:
            entities["intent"] = "product_detail"
            entities["search_term"] = w
            return entities
    entities["intent"] = "product_list"
    return entities

def generate_sql(intent, entities):
    if intent == "analysis":
        return """
            SELECT
                COUNT(*) as total_articles,
                COALESCE(SUM(stock_actuel), 0) as stock_total,
                COALESCE(ROUND(AVG(marge_percent), 2), 0) as marge_moyenne,
                COALESCE(ROUND(AVG(prix_vente_ttc), 2), 0) as prix_moyen,
                COALESCE(ROUND(SUM(stock_actuel * prix_vente_ttc), 2), 0) as valeur_stock
            FROM articles
        """
    if intent == "predictive_advice":
        return """
            SELECT reference, designation_fr,
                   stock_actuel,
                   prix_achat_ttc, prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent,
                   COALESCE(fournisseur, '') as fournisseur
            FROM articles
            ORDER BY designation_fr
        """
    if intent == "top_margin":
        limit = entities.get("limit", 10)
        return f"""
            SELECT reference, designation_fr,
                   stock_actuel,
                   prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent
            FROM articles
            ORDER BY marge_percent DESC
            LIMIT {limit}
        """
    if intent == "product_list":
        return """
            SELECT reference, designation_fr, prix_vente_ttc
            FROM articles
            ORDER BY designation_fr
            LIMIT 50
        """
    if intent == "low_stock":
        return """
            SELECT reference, designation_fr, stock_actuel,
                   COALESCE(fournisseur, '') as fournisseur
            FROM articles
            WHERE stock_actuel < 50
            ORDER BY stock_actuel ASC
        """
    if intent == "recent_products":
        limit = entities.get("limit", 10)
        return f"""
            SELECT reference, designation_fr, stock_actuel,
                   prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent,
                   COALESCE(fournisseur, '') as fournisseur,
                   COALESCE(date_scan, '') as date_scan
            FROM articles
            WHERE date_scan IS NOT NULL AND date_scan != ''
            ORDER BY date_scan DESC
            LIMIT {limit}
        """
    if intent == "by_fournisseur":
        four = entities.get("fournisseur", "").replace("'", "''")
        return f"""
            SELECT reference, designation_fr, stock_actuel,
                   prix_achat_ttc, prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent,
                   COALESCE(fournisseur, '') as fournisseur,
                   COALESCE(date_scan, '') as date_scan
            FROM articles
            WHERE fournisseur LIKE '%{four}%'
            ORDER BY designation_fr
        """
    if intent == "by_date":
        date = entities.get("date", "").replace('/', '-')
        return f"""
            SELECT reference, designation_fr, stock_actuel,
                   prix_achat_ttc, prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent,
                   COALESCE(fournisseur, '') as fournisseur,
                   COALESCE(date_scan, '') as date_scan
            FROM articles
            WHERE date_scan LIKE '%{date}%'
            ORDER BY date_scan DESC
        """
    if intent == "product_detail":
        term = entities.get("search_term", "").replace("'", "''")
        return f"""
            SELECT reference, designation_fr, designation_ar,
                   stock_actuel,
                   prix_achat_ttc, prix_vente_ttc,
                   COALESCE(marge_percent, 0) as marge_percent,
                   COALESCE(fournisseur, '') as fournisseur,
                   COALESCE(date_scan, '') as date_scan
            FROM articles
            WHERE reference LIKE '%{term}%'
               OR designation_fr LIKE '%{term}%'
               OR designation_ar LIKE '%{term}%'
            ORDER BY id
        """
    return """
        SELECT reference, designation_fr, prix_vente_ttc
        FROM articles
        ORDER BY designation_fr
        LIMIT 50
    """

def format_response(results, intent, lang):
    if not results:
        msgs = {
            'darija': "ما لقيت والو.",
            'arabic': "لا توجد نتائج.",
            'french': "Aucun résultat trouvé.",
            'english': "No results found."
        }
        if intent == "recent_products":
            msgs['french'] = "Aucun produit récent."
            msgs['english'] = "No recent products."
            msgs['darija'] = "ما كاين ولا منتوج جديد."
        if intent == "by_fournisseur":
            msgs['french'] = "Aucun article pour ce fournisseur."
            msgs['english'] = "No items for this supplier."
        if intent == "low_stock":
            msgs['french'] = "✅ Aucun stock faible."
            msgs['english'] = "✅ No low stock."
            msgs['darija'] = "✅ كلشي مزيان."
        return msgs.get(lang, msgs['french'])
    if intent == "analysis":
        r = results[0]
        return (f"📊 **Analyse globale du stock**\n"
                f"- Nombre d'articles : {r['total_articles']}\n"
                f"- Stock total : {r['stock_total']} unités\n"
                f"- Marge moyenne : {r['marge_moyenne']}%\n"
                f"- Prix moyen vente TTC : {r['prix_moyen']} DH\n"
                f"- Valeur totale du stock : {r['valeur_stock']} DH")
    if intent == "top_margin":
        lines = ["📈 **Top produits par marge :**\n"]
        for i, r in enumerate(results, 1):
            alert = " ⚠️" if r.get('stock_actuel', 0) < 50 else ""
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']}\n"
                         f"   Marge : **{r['marge_percent']:.1f}%** | Vente : **{r['prix_vente_ttc']:.2f} DH** | Stock : {r['stock_actuel']}{alert}")
        return "\n".join(lines)
    if intent == "product_list":
        lines = ["🗂️ **Liste des articles :**\n"]
        for i, r in enumerate(results[:30], 1):
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']} | Prix : **{r['prix_vente_ttc']:.2f} DH**")
        return "\n".join(lines)
    if intent == "low_stock":
        lines = ["⚠️ **Articles avec stock faible (< 50) :**\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']} | Stock : **{r['stock_actuel']}** | Fourn. : {r.get('fournisseur','-')}")
        return "\n".join(lines)
    if intent == "recent_products":
        lines = ["📦 **Derniers produits scannés :**\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']} | Prix : **{r['prix_vente_ttc']:.2f} DH** | Date : {r.get('date_scan','-')}")
        return "\n".join(lines)
    if intent in ("by_fournisseur", "by_date"):
        label = "Fournisseur" if intent == "by_fournisseur" else "Date"
        lines = [f"📋 **Résultats par {label.lower()} :**\n"]
        for i, r in enumerate(results[:20], 1):
            val = r.get('fournisseur', '-') if intent == "by_fournisseur" else r.get('date_scan', '-')
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']} | Stock : {r['stock_actuel']} | {label} : {val}")
        return "\n".join(lines)
    if intent == "product_detail" and len(results) == 1:
        p = results[0]
        alert = "\n⚠️ **Alerte : stock faible !**" if p.get('stock_actuel', 0) < 50 else ""
        return (f"🔍 **Détail produit** [{p['reference']}]\n"
                f"- Désignation : {p['designation_fr']}\n"
                f"- Stock actuel : **{p['stock_actuel']}** unités\n"
                f"- Prix achat TTC : **{p['prix_achat_ttc']:.2f} DH**\n"
                f"- Prix vente TTC : **{p['prix_vente_ttc']:.2f} DH**\n"
                f"- Marge : **{p['marge_percent']:.1f}%**\n"
                f"- Fournisseur : **{p.get('fournisseur', '-')}**\n"
                f"- Date scan : {p.get('date_scan', '-')}{alert}")
    if intent == "product_detail":
        lines = [f"🔎 **{len(results)} résultat(s) trouvé(s) :**\n"]
        for i, r in enumerate(results[:15], 1):
            alert = " ⚠️" if r.get('stock_actuel', 0) < 50 else ""
            lines.append(f"{i}. **{r['reference']}** — {r['designation_fr']} | Stock : {r['stock_actuel']} | Vente : {r['prix_vente_ttc']:.2f} DH{alert}")
        return "\n".join(lines)
    lines = [f"{i}. {r.get('reference','')} - {r.get('designation_fr','')}" for i, r in enumerate(results[:20], 1)]
    return "\n".join(lines)

def build_system_prompt():
    return """You are an expert inventory management assistant for YanCommerce.

Database: 'articles' table with columns:
reference, designation_fr, stock_actuel, prix_achat_ttc, prix_vente_ttc, marge_percent, fournisseur, date_scan.

CAPABILITIES:
- Answer questions about products, margins, stock, suppliers.
- Provide predictive analysis and strategic advice (if user asks for 'advice', 'what should I buy', 'predict', 'stock analysis').

RULES:
1. **Predictive analysis**: Use business rules (imminent stockout if margin>20% and stock<10; overstock if stock>50 and margin<15%; opportunity if margin>50% and stock between 10-50). Format response with 🚨, 💰, 📉.
2. **Specific product**: Reference or product name → full details.
3. **Top margins**: Order by margin descending.
4. **List / prices**: Simple listing.
5. **Low stock**: Filter stock < 50.
6. **Recent products**: Order by date_scan descending.
7. **Supplier/Date**: LIKE filter.
8. **Global analysis**: Only if keywords like 'analysis', 'global', 'statistics', 'report'.

IMPORTANT: Answer in the user's language (French, Darija, Arabic, English). Never invent data.
"""

def call_claude_api(system_prompt, user_message, conversation_history=None):
    import urllib.request
    import urllib.error
    if not ANTHROPIC_API_KEY:
        return None, "Missing API key"
    messages = []
    if conversation_history:
        messages.extend(conversation_history)
    messages.append({"role": "user", "content": user_message})
    body = {
        "model": "claude-3-5-sonnet-20241022",
        "max_tokens": 1024,
        "system": system_prompt,
        "messages": messages
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode('utf-8'),
        headers={
            "Content-Type": "application/json",
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01"
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
            return data['content'][0]['text'], None
    except Exception as e:
        return None, str(e)

def analyze_predictive_advice(results, lang):
    urgent = []
    profit_opt = []
    destock = []
    for r in results:
        ref = r.get('reference', '?')
        name = r.get('designation_fr', '')
        stock = r.get('stock_actuel', 0)
        marge = r.get('marge_percent', 0)
        fournisseur = r.get('fournisseur', 'Inconnu')
        prix_achat = r.get('prix_achat_ttc', 0)
        prix_vente = r.get('prix_vente_ttc', 0)
        if marge > 20 and stock < 10:
            urgent.append({'ref': ref, 'name': name, 'stock': stock, 'marge': marge,
                           'fournisseur': fournisseur, 'prix_achat': prix_achat, 'prix_vente': prix_vente})
        elif stock > 50 and marge < 15:
            destock.append({'ref': ref, 'name': name, 'stock': stock, 'marge': marge,
                            'fournisseur': fournisseur, 'prix_achat': prix_achat, 'prix_vente': prix_vente})
        elif marge > 50 and 10 <= stock <= 50:
            profit_opt.append({'ref': ref, 'name': name, 'stock': stock, 'marge': marge,
                               'fournisseur': fournisseur, 'prix_achat': prix_achat, 'prix_vente': prix_vente})
    lines = []
    if lang == 'french':
        title = "📊 **Analyse Prédictive & Recommandations**\n"
    elif lang == 'darija':
        title = "📊 **تحليل تنبؤي وتوصيات**\n"
    elif lang == 'arabic':
        title = "📊 **التحليل التنبؤي والتوصيات**\n"
    else:
        title = "📊 **Predictive Analysis & Recommendations**\n"
    lines.append(title)
    if urgent:
        lines.append("🚨 **ACTIONS URGENTES - Réapprovisionnement immédiat**\n")
        for item in urgent:
            lines.append(f"• **{item['ref']}** — {item['name']}")
            lines.append(f"  Stock : {item['stock']} | Marge : {item['marge']:.1f}% | Fournisseur : {item['fournisseur']}")
            lines.append("  => Commander en urgence (risque de rupture sur produit rentable)\n")
    else:
        lines.append("✅ **Aucune rupture imminente détectée**\n")
    if profit_opt:
        lines.append("💰 **OPPORTUNITÉS PROFIT - Mettre en avant**\n")
        for item in profit_opt:
            lines.append(f"• **{item['ref']}** — {item['name']}")
            lines.append(f"  Stock : {item['stock']} | Marge exceptionnelle : {item['marge']:.1f}% | Fournisseur : {item['fournisseur']}")
            lines.append("  => Action : Campagne marketing, mise en rayon prioritaire\n")
    else:
        lines.append("ℹ️ **Aucune opportunité à forte marge détectée**\n")
    if destock:
        lines.append("📉 **SURSTOCK - Actions de déstockage recommandées**\n")
        for item in destock:
            lines.append(f"• **{item['ref']}** — {item['name']}")
            lines.append(f"  Stock : {item['stock']} | Marge faible : {item['marge']:.1f}% | Fournisseur : {item['fournisseur']}")
            lines.append("  => Promotion, lots, remise pour libérer de l'espace\n")
    else:
        lines.append("✅ **Aucun surstock problématique détecté**\n")
    advice_end = {
        'french': "\n💡 **Conseil stratégique** : Priorisez les réapprovisionnements des produits à forte marge et faibles stocks. Utilisez les promotions pour les produits en surstock.",
        'darija': "\n💡 **نصيحة استراتيجية** : ركز على إعادة تخزين المنتجات ذات هامش الربح العالي والمخزون المنخفض. استخدم العروض للمنتجات ذات المخزون الزائد.",
        'arabic': "\n💡 **نصيحة استراتيجية** : ركز على إعادة تخزين المنتجات ذات هامش الربح العالي والمخزون المنخفض. استخدم العروض للمنتجات ذات المخزون الزائد.",
        'english': "\n💡 **Strategic advice**: Prioritize restocking high-margin low-stock products. Use promotions for overstock items."
    }
    lines.append(advice_end.get(lang, advice_end['english']))
    return "\n".join(lines)

# =============================================================================
# ROUTES PRINCIPALES
# =============================================================================
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/scanner')
def scanner():
    return render_template('scanner.html')

@app.route('/get_history', methods=['GET'])
def get_history():
    history = session.get('chat_history', [])
    return jsonify({"history": history})

def save_to_history(role, content, language=None):
    if 'chat_history' not in session:
        session['chat_history'] = []
    message = {
        "role": role,
        "content": content,
        "timestamp": datetime.now().isoformat()
    }
    if language:
        message["language"] = language
    session['chat_history'].append(message)
    if len(session['chat_history']) > 100:
        session['chat_history'] = session['chat_history'][-100:]
    session.modified = True

# =============================================================================
# CHATBOT AVEC YANAGENT (priorité)
# =============================================================================
@app.route('/ask', methods=['POST'])
def ask():
    data = request.get_json()
    user_question = data.get('question', '').strip()
    preferred_lang = data.get('language', 'auto')
    frontend_history = data.get('history', [])
    if not user_question:
        return jsonify({"answer": "Veuillez poser une question."})
    save_to_history("user", user_question)
    lang = preferred_lang if preferred_lang != 'auto' else detect_language(user_question)
    answer = None
    intent = None
    mode = None
    sql_query = None

    # ---- 1. YANAGENT : priorité absolue ----
    yan_sql, yan_type = yanagent_generate_sql(user_question)
    if yan_type == 'conseil':
        answer = yanagent_conseil_darija()
        intent = "conseil_darija"
        mode = "yanagent"
    elif yan_sql is not None:
        try:
            results = execute_query(yan_sql)
            if results:
                # Formatage simple en tableau pour l'affichage
                lines = ["📋 **Résultats de votre recherche :**\n"]
                for i, r in enumerate(results, 1):
                    designation = r.get('designation', r.get('designation_fr', 'Produit'))
                    stock = r.get('stock', r.get('stock_actuel', 0))
                    four = r.get('fournisseur', 'Inconnu')
                    lines.append(f"{i}. **{designation}** — Stock : {stock} unités — Fournisseur : {four}")
                answer = "\n".join(lines)
            else:
                answer = "❌ Aucun produit trouvé correspondant à votre recherche."
            intent = "yanagent_sql"
            mode = "yanagent"
        except Exception as e:
            answer = f"Erreur lors de la recherche : {e}"
            intent = "error"
            mode = "error"

    # ---- 2. Si YanAgent n'a pas traité, on utilise l'ancienne logique ----
    if answer is None:
        entities = extract_entities(user_question)
        if entities['intent'] == 'predictive_advice':
            sql_query = generate_sql('predictive_advice', entities)
            try:
                results = execute_query(sql_query)
                answer = analyze_predictive_advice(results, lang)
                intent = "predictive_advice"
                mode = "sql_predictive"
            except Exception as e:
                answer = f"Erreur lors de l'analyse prédictive : {e}"
                intent = "error"
                mode = "error"
        else:
            if ANTHROPIC_API_KEY:
                system_prompt = build_system_prompt()
                combined_history = frontend_history if frontend_history else []
                response, error = call_claude_api(system_prompt, user_question, combined_history)
                if response:
                    answer = response
                    intent = "ai_response"
                    mode = "ai"
            if answer is None:
                sql_query = generate_sql(entities['intent'], entities)
                try:
                    results = execute_query(sql_query)
                except Exception as e:
                    answer = f"Erreur SQL : {e}"
                    intent = "error"
                    mode = "error"
                else:
                    answer = format_response(results, entities['intent'], lang)
                    intent = entities['intent']
                    mode = "sql"

    save_to_history("assistant", answer, lang)
    return jsonify({
        "answer": answer,
        "language": lang,
        "intent": intent,
        "mode": mode,
        "sql_used": sql_query
    })

# =============================================================================
# ROUTES DASHBOARD & DONNÉES (inchangées)
# =============================================================================
@app.route('/api/dashboard-data')
def dashboard_data():
    conn = get_db_connection()
    try:
        kpis = dict(conn.execute("""
            SELECT COUNT(*) as total_articles,
                   COALESCE(SUM(stock_actuel),0) as total_stock,
                   COALESCE(ROUND(AVG(marge_percent),2),0) as marge_moyenne,
                   COALESCE(ROUND(SUM(stock_actuel*prix_vente_ttc),2),0) as valeur_stock
            FROM articles
        """).fetchone())
        top_marges = [dict(r) for r in conn.execute("""
            SELECT designation_fr, marge_percent
            FROM articles ORDER BY marge_percent DESC LIMIT 5
        """).fetchall()]
        stock_data = [dict(r) for r in conn.execute("""
            SELECT designation_fr, stock_actuel
            FROM articles ORDER BY stock_actuel DESC
        """).fetchall()]
        prix_compare = [dict(r) for r in conn.execute("""
            SELECT designation_fr, prix_achat_ttc, prix_vente_ttc
            FROM articles
        """).fetchall()]
        alertes = [dict(r) for r in conn.execute("""
            SELECT reference, designation_fr, stock_actuel
            FROM articles WHERE stock_actuel < 50 ORDER BY stock_actuel
        """).fetchall()]
        return jsonify({
            "kpis": kpis,
            "top_marges": top_marges,
            "stock_data": stock_data,
            "prix_compare": prix_compare,
            "alertes": alertes
        })
    finally:
        conn.close()

@app.route('/api/predict-stock')
def predict_stock():
    return jsonify({"predictions": StockPredictor(DB_PATH).predict_reorder_needs()})

@app.route('/api/articles')
def get_articles():
    return jsonify(execute_query("SELECT * FROM articles ORDER BY id"))

@app.route('/api/articles/<int:art_id>', methods=['DELETE'])
def delete_article(art_id):
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM articles WHERE id = ?", (art_id,))
        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

# =============================================================================
# ROUTES EXPORT (inchangées)
# =============================================================================
@app.route('/api/export-pdf', methods=['POST'])
def export_pdf():
    data = request.get_json()
    question = data.get("question", "Rapport YanCommerce BI")
    results = data.get("results", [])
    language = data.get("language", "french")
    if not results:
        results = execute_query("SELECT reference, designation_fr, stock_actuel, prix_vente_ttc FROM articles")
    pdf_path = generate_pdf_report(question, results, language)
    return send_file(pdf_path, as_attachment=True,
                     download_name=f"rapport_yc_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
                     mimetype='application/pdf')

@app.route('/api/export-excel', methods=['POST'])
def export_excel():
    data = request.get_json()
    question = data.get("question", "Rapport YanCommerce BI")
    results = data.get("results", [])
    language = data.get("language", "french")
    if not results:
        results = execute_query("SELECT * FROM articles ORDER BY id")
    try:
        excel_path = generate_excel_report(question, results, language)
        return send_file(excel_path, as_attachment=True,
                         download_name=f"rapport_yc_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                         mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    except ImportError:
        return jsonify({"error": "openpyxl non installé"}), 500

# =============================================================================
# ROUTES SCANNER (inchangées)
# =============================================================================
@app.route('/api/scan-invoice', methods=['POST'])
def scan_invoice():
    if 'file' not in request.files:
        return jsonify({'error': 'Aucun fichier reçu'}), 400
    file = request.files['file']
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        return jsonify({'error': f'Format non supporté : {ext}'}), 400
    mode = request.form.get('mode', 'upsert')
    fournisseur = request.form.get('fournisseur', 'Inconnu').strip()
    if not fournisseur:
        fournisseur = 'Inconnu'
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    temp_path = os.path.join(UPLOADS_DIR, f"facture_{ts}{ext}")
    file.save(temp_path)
    result = process_invoice_file(temp_path, api_key=ANTHROPIC_API_KEY, mode=mode, fournisseur_override=fournisseur)
    try:
        os.remove(temp_path)
    except:
        pass
    return jsonify(result)

@app.route('/api/scan-invoice-b64', methods=['POST'])
def scan_invoice_b64():
    data = request.get_json()
    b64 = data.get('image', '')
    mode = data.get('mode', 'upsert')
    if not b64:
        return jsonify({'error': 'Image manquante'}), 400
    if ',' in b64:
        header, img_data = b64.split(',', 1)
        mime = header.split(':')[1].split(';')[0]
    else:
        img_data = b64
        mime = 'image/jpeg'
    if ANTHROPIC_API_KEY:
        articles = analyze_invoice_with_ai(img_data, mime, ANTHROPIC_API_KEY)
        for art in articles:
            if 'date_scan' not in art:
                art['date_scan'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            if 'fournisseur' not in art:
                art['fournisseur'] = 'Inconnu'
        stats = save_articles_to_db(articles, mode=mode) if articles else {'inserted':0,'updated':0,'skipped':0,'errors':[]}
        return jsonify({'method': 'Vision IA', 'articles': articles, 'db_stats': stats})
    ext_map = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}
    ext = ext_map.get(mime, '.jpg')
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    temp_path = os.path.join(UPLOADS_DIR, f"scan_{ts}{ext}")
    with open(temp_path, 'wb') as f:
        f.write(base64.b64decode(img_data))
    result = process_invoice_file(temp_path, mode=mode)
    try:
        os.remove(temp_path)
    except:
        pass
    return jsonify(result)

@app.route('/api/manual-article', methods=['POST'])
def manual_article():
    data = request.get_json()
    articles = data.get('articles', [])
    mode = data.get('mode', 'upsert')
    if not articles:
        return jsonify({'error': 'Aucun article fourni'}), 400
    for art in articles:
        if 'date_scan' not in art:
            art['date_scan'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if 'fournisseur' not in art:
            art['fournisseur'] = 'Manuel'
    stats = save_articles_to_db(articles, mode=mode)
    return jsonify({
        'stats': stats,
        'message': f"{stats['inserted']} ajouté(s), {stats['updated']} mis à jour, {stats['skipped']} ignoré(s)."
    })

if __name__ == '__main__':
    mode = "IA (Claude)" if ANTHROPIC_API_KEY else "SQL déterministe"
    print("=" * 50)
    print("YanCommerce BI Assistant - YanAgent activé")
    print(f"  Mode général : {mode}")
    print("  YanAgent : recherche sémantique (ciment, peinture, fer, tuyau) + conseils en darija")
    print("  Accès : http://localhost:5000")
    print("  Dashboard : http://localhost:5000/dashboard")
    print("  Scanner   : http://localhost:5000/scanner")
    print("=" * 50)
    app.run(debug=True, port=5000)