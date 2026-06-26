# -*- coding: utf-8 -*-
"""
YanCommerce BI - Scanner de Factures (Version corrigée avec gestion du chemin Tesseract)
Extraction OCR / PDF, parsing intelligent, sauvegarde en base avec les champs :
- reference, designation_fr, designation_ar
- prix_achat_ttc, prix_vente_ttc, marge_percent, stock_actuel
- fournisseur (détecté automatiquement ou forcé), date_scan (horodatage)
"""

import os
import re
import sqlite3
import logging
from datetime import datetime
from pathlib import Path

# -----------------------------------------------------------------------------
# Configuration de Tesseract OCR (recherche automatique du chemin)
# -----------------------------------------------------------------------------
try:
    import pytesseract
    from PIL import Image
    TESSERACT_OK = True
    
    # Chercher automatiquement le chemin de tesseract.exe sur Windows
    # Chemins possibles (par ordre de priorité)
    possible_paths = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        r'C:\Tesseract-OCR\tesseract.exe',
    ]
    
    # Variable d'environnement personnalisable
    env_path = os.environ.get('TESSERACT_PATH', '')
    if env_path and os.path.exists(env_path):
        pytesseract.pytesseract.tesseract_cmd = env_path
        print(f"[SCANNER] Tesseract chargé depuis variable d'environnement : {env_path}")
    else:
        for path in possible_paths:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                print(f"[SCANNER] Tesseract trouvé : {path}")
                break
        else:
            print("[SCANNER] ATTENTION : Tesseract non trouvé dans les chemins par défaut.")
            print("[SCANNER] Veuillez installer Tesseract ou définir la variable d'environnement TESSERACT_PATH.")
            print("[SCANNER] Téléchargement : https://github.com/UB-Mannheim/tesseract/wiki")
            TESSERACT_OK = False
            
except ImportError:
    TESSERACT_OK = False
    print("[WARN] pytesseract ou Pillow non installé – OCR image désactivé")

# -----------------------------------------------------------------------------
# PDF extraction
# -----------------------------------------------------------------------------
try:
    import pdfplumber
    PDF_OK = True
except ImportError:
    PDF_OK = False
    print("[WARN] pdfplumber non installé – extraction PDF désactivée")

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------
UPLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'yancommerce.db')

# Regex pour les prix (décimales avec virgule ou point)
PRICE_RE = re.compile(r'\b(\d{1,6}[.,]\d{2})\b')
# Regex pour les références produit (ex: ART001, REF-123, BLANCO-UHU)
REF_RE = re.compile(r'\b([A-Z]{2,}[-_]?[A-Z0-9]{2,})\b', re.IGNORECASE)
# Mots à ignorer dans les lignes (en-têtes, totaux, etc.)
SKIP_WORDS = {
    'facture', 'invoice', 'total', 'tva', 'date', 'tel', 'email',
    'siret', 'ice', 'rc', 'rib', 'page', 'merci', 'devis',
    'sous-total', 'ht', 'ttc', 'remise', 'livraison', 'avoir',
    'montant', 'solde', 'reglement', 'client', 'adresse'
}

logging.basicConfig(level=logging.INFO, format='[SCANNER] %(levelname)s - %(message)s')
log = logging.getLogger('scanner')


# -----------------------------------------------------------------------------
# Extraction du texte depuis un fichier (PDF ou image)
# -----------------------------------------------------------------------------
def extract_text_from_file(filepath):
    """Retourne le texte extrait du fichier (PDF ou image)."""
    ext = Path(filepath).suffix.lower()
    log.info("Extraction depuis : %s (extension %s)", filepath, ext)

    # PDF
    if ext == '.pdf':
        if not PDF_OK:
            log.error("pdfplumber manquant – impossible de lire le PDF")
            return ""
        try:
            with pdfplumber.open(filepath) as pdf:
                pages_text = []
                for i, page in enumerate(pdf.pages, 1):
                    txt = page.extract_text()
                    if txt:
                        pages_text.append(txt)
                        log.info("  Page %d : %d caractères", i, len(txt))
                full_text = "\n".join(pages_text)
                log.info("PDF extrait : %d caractères", len(full_text))
                return full_text
        except Exception as e:
            log.error("Erreur lecture PDF : %s", e)
            return ""

    # Images (PNG, JPG, JPEG, WEBP, BMP)
    elif ext in ('.png', '.jpg', '.jpeg', '.webp', '.bmp'):
        if not TESSERACT_OK:
            log.error("Tesseract non configuré – OCR impossible")
            log.error("Veuillez installer Tesseract ou définir la variable TESSERACT_PATH")
            return ""
        try:
            # Vérifier que le chemin est bien défini (au cas où)
            if not hasattr(pytesseract.pytesseract, 'tesseract_cmd') or not os.path.exists(pytesseract.pytesseract.tesseract_cmd):
                log.error("Tesseract introuvable. Chemins vérifiés :")
                for p in possible_paths + [env_path] if env_path else []:
                    log.error(f"  {p} -> {'OK' if os.path.exists(p) else 'non trouvé'}")
                return ""
                
            img = Image.open(filepath)
            # Convertir en RGB si nécessaire
            if img.mode not in ('RGB', 'L'):
                img = img.convert('RGB')
            # Redimensionner si trop petite pour améliorer l'OCR
            w, h = img.size
            if w < 1000:
                scale = 1000 / w
                new_size = (int(w * scale), int(h * scale))
                img = img.resize(new_size, Image.Resampling.LANCZOS)
                log.info("Image redimensionnée : %d x %d", new_size[0], new_size[1])
            # Utiliser les langues français et anglais
            config = '--oem 3 --psm 6'
            text = pytesseract.image_to_string(img, lang='fra+eng', config=config)
            log.info("OCR terminé : %d caractères", len(text))
            return text
        except Exception as e:
            log.error("Erreur OCR : %s", e)
            return ""

    else:
        log.warning("Extension non supportée : %s", ext)
        return ""


# -----------------------------------------------------------------------------
# Analyse du texte pour extraire les articles ET le fournisseur
# -----------------------------------------------------------------------------
def parse_invoice_text(text):
    """
    Extrait la liste des articles et le nom du fournisseur.
    Retourne (articles, fournisseur)
    """
    if not text or len(text.strip()) < 10:
        log.warning("Texte trop court ou vide")
        return [], "Inconnu"

    # --- 1. Détection du fournisseur ---
    fournisseur = "Inconnu"
    # Patterns possibles : "Fournisseur : X", "Vendeur : X", "Supplier: X"
    patterns_fournisseur = [
        r'Fournisseur\s*:\s*([^\n]+)',
        r'Vendeur\s*:\s*([^\n]+)',
        r'Supplier\s*:\s*([^\n]+)',
        r'Client\s*:\s*([^\n]+)'
    ]
    for pat in patterns_fournisseur:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            fournisseur = match.group(1).strip()
            # Nettoyer : enlever les caractères parasites
            fournisseur = re.sub(r'[^\w\s\-]', '', fournisseur)
            if len(fournisseur) > 50:
                fournisseur = fournisseur[:50]
            log.info("Fournisseur détecté : %s", fournisseur)
            break

    # --- 2. Parsing des lignes pour extraire les articles ---
    lines = text.split('\n')
    results = []
    seen_refs = set()
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    for line_idx, line in enumerate(lines, 1):
        line = line.strip()
        if len(line) < 5:
            continue
        # Ignorer les lignes contenant des mots interdits
        if any(w in line.lower() for w in SKIP_WORDS):
            continue

        # Trouver les prix dans la ligne
        price_matches = PRICE_RE.findall(line)
        if not price_matches:
            continue

        # Convertir les prix en float
        prices = []
        for p in price_matches:
            try:
                prices.append(float(p.replace(',', '.')))
            except ValueError:
                pass
        if not prices:
            continue

        # --- Extraire la référence ---
        ref_match = REF_RE.search(line)
        if ref_match:
            reference = ref_match.group(1).upper()
        else:
            reference = f"IMP{len(results)+1:03d}"
        # Éviter les doublons de référence sur la même facture
        if reference in seen_refs:
            reference = f"{reference}_{len(results)+1}"
        seen_refs.add(reference)

        # --- Extraire la désignation (nom du produit) ---
        # On enlève la référence et les prix
        clean_line = line
        if ref_match:
            clean_line = clean_line.replace(ref_match.group(1), '', 1)
        clean_line = PRICE_RE.sub('', clean_line)
        # Supprimer les caractères spéciaux répétés
        clean_line = re.sub(r'[|_\-.]{2,}', ' ', clean_line)
        # Réduire les espaces multiples
        clean_line = re.sub(r'\s+', ' ', clean_line).strip()
        designation = clean_line if len(clean_line) >= 3 else f"Article {reference}"
        designation = designation[:80]  # Limiter la longueur

        # --- Déterminer prix achat et prix vente ---
        if len(prices) == 1:
            prix_vente = prices[0]
            prix_achat = round(prix_vente * 0.75, 2)
        elif len(prices) == 2:
            prix_achat = min(prices)
            prix_vente = max(prices)
        elif len(prices) >= 4:
            prix_achat = prices[1] if prices[1] < prices[2] else prices[2]
            prix_vente = prices[-1]
        else:
            prix_achat = prices[0]
            prix_vente = prices[-1]

        # --- Quantité (stock) ---
        stock = 1
        potential_qty = re.findall(r'\b(\d{1,4})\b', PRICE_RE.sub('', line))
        for q in potential_qty:
            val = int(q)
            if 1 <= val <= 500:
                stock = val
                break

        marge = round((prix_vente - prix_achat) / prix_achat * 100, 2) if prix_achat > 0 else 0.0

        article = {
            'reference': reference,
            'designation_fr': designation,
            'designation_ar': '',
            'prix_achat_ttc': prix_achat,
            'prix_vente_ttc': prix_vente,
            'marge_percent': marge,
            'stock_actuel': stock,
            'fournisseur': fournisseur,
            'date_scan': now_str
        }
        results.append(article)
        log.info("Article extrait : [%s] %s | achat=%.2f vente=%.2f stock=%d fournisseur=%s",
                 reference, designation[:30], prix_achat, prix_vente, stock, fournisseur)

    log.info("Parsing terminé : %d article(s) extrait(s)", len(results))
    return results, fournisseur


# -----------------------------------------------------------------------------
# Sauvegarde des articles en base de données
# -----------------------------------------------------------------------------
def save_articles_to_db(articles, db_path=None, mode='upsert'):
    """
    Insère ou met à jour les articles dans la table 'articles'.
    Colonnes : reference, designation_fr, designation_ar,
    prix_achat_ttc, prix_vente_ttc, marge_percent, stock_actuel,
    fournisseur, date_scan.
    """
    if not db_path:
        db_path = DB_PATH

    stats = {'inserted': 0, 'updated': 0, 'skipped': 0, 'errors': []}
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    for art in articles:
        ref = str(art.get('reference', '')).strip()
        if not ref:
            stats['errors'].append("Référence manquante")
            continue

        try:
            existing = cursor.execute(
                "SELECT id FROM articles WHERE reference = ?", (ref,)
            ).fetchone()

            if existing and mode == 'skip':
                stats['skipped'] += 1
                log.info("SKIP : %s", ref)
                continue

            elif existing and mode == 'upsert':
                cursor.execute("""
                    UPDATE articles SET
                        designation_fr = ?,
                        designation_ar = ?,
                        prix_achat_ttc = ?,
                        prix_vente_ttc = ?,
                        marge_percent = ?,
                        stock_actuel = stock_actuel + ?,
                        fournisseur = ?,
                        date_scan = ?
                    WHERE reference = ?
                """, (
                    art.get('designation_fr', ''),
                    art.get('designation_ar', ''),
                    float(art.get('prix_achat_ttc', 0)),
                    float(art.get('prix_vente_ttc', 0)),
                    float(art.get('marge_percent', 0)),
                    int(art.get('stock_actuel', 0)),
                    art.get('fournisseur', 'Inconnu'),
                    art.get('date_scan', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
                    ref
                ))
                stats['updated'] += 1
                log.info("UPDATED : %s", ref)

            else:
                cursor.execute("""
                    INSERT INTO articles
                    (reference, designation_fr, designation_ar,
                     prix_achat_ttc, prix_vente_ttc,
                     marge_percent, stock_actuel,
                     fournisseur, date_scan)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    ref,
                    art.get('designation_fr', ''),
                    art.get('designation_ar', ''),
                    float(art.get('prix_achat_ttc', 0)),
                    float(art.get('prix_vente_ttc', 0)),
                    float(art.get('marge_percent', 0)),
                    int(art.get('stock_actuel', 0)),
                    art.get('fournisseur', 'Inconnu'),
                    art.get('date_scan', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
                ))
                stats['inserted'] += 1
                log.info("INSERTED : %s", ref)

        except Exception as e:
            stats['errors'].append(f"{ref} : {str(e)}")
            log.error("Erreur DB : %s", e)

    conn.commit()
    conn.close()
    log.info("Sauvegarde terminée : %s", stats)
    return stats


# -----------------------------------------------------------------------------
# Pipeline principal (MODIFIÉ pour accepter fournisseur_override)
# -----------------------------------------------------------------------------
def process_invoice_file(filepath, api_key=None, mode='upsert', fournisseur_override=None):
    """
    Traite un fichier (PDF ou image) : extraction texte, parsing, sauvegarde.
    Si fournisseur_override est fourni et non vide, il remplace le fournisseur détecté.
    Retourne un dict avec les résultats.
    """
    result = {
        'filename': os.path.basename(filepath),
        'method': 'OCR / PDF',
        'articles': [],
        'db_stats': {'inserted': 0, 'updated': 0, 'skipped': 0, 'errors': []},
        'fournisseur': 'Inconnu',
        'error': None
    }

    try:
        text = extract_text_from_file(filepath)
        if not text or len(text.strip()) < 10:
            result['error'] = "Aucun texte extrait (fichier illisible ou trop petit)"
            return result

        articles, fournisseur = parse_invoice_text(text)

        # Si un fournisseur a été fourni manuellement (depuis le front-end), on l'applique
        if fournisseur_override and fournisseur_override != 'Inconnu':
            for art in articles:
                art['fournisseur'] = fournisseur_override
            fournisseur = fournisseur_override
            log.info("Fournisseur remplacé par : %s", fournisseur)

        result['articles'] = articles
        result['fournisseur'] = fournisseur

        if articles:
            result['db_stats'] = save_articles_to_db(articles, mode=mode)
        else:
            result['error'] = "Aucun article trouvé dans le texte extrait"

    except Exception as e:
        log.exception("Erreur dans process_invoice_file")
        result['error'] = str(e)

    return result


# -----------------------------------------------------------------------------
# IA Vision (placeholder)
# -----------------------------------------------------------------------------
def analyze_invoice_with_ai(image_b64, mime_type, api_key):
    """À implémenter si vous utilisez Claude Vision ou autre API."""
    return []


# -----------------------------------------------------------------------------
# Test unitaire
# -----------------------------------------------------------------------------
if __name__ == '__main__':
    sample_text = """
    Fournisseur : ElectroPlus SARL
    REF-001  Meuleuse Bosch GWS 750    1    89.90    129.90
    IMP002   Perforateur SDS+          2    145.00    199.00
    """
    arts, fourn = parse_invoice_text(sample_text)
    print(f"Fournisseur détecté : {fourn}")
    for a in arts:
        print(a)
    stats = save_articles_to_db(arts, mode='upsert')
    print("Sauvegarde :", stats)