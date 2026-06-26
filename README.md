# ⚡ YanCommerce BI Assistant — Documentation PFE

## Description

Assistant BI intelligent et trilingue (Darija 🇲🇦 / Arabe 🕌 / Français 🇫🇷 / Anglais 🇬🇧) pour l'ERP YanCommerce.  
Analyse en temps réel les données de la table `articles` via une architecture multi-agents sans LLM externe requis.

---

## 🏗️ Architecture Modulaire

```
yancommerce_bi/
├── app.py                 ← Backend Flask principal (multi-agents)
├── ml_predictor.py        ← Module ML prédiction rupture de stock
├── report_generator.py    ← Générateur de rapports PDF
├── requirements.txt       ← Dépendances Python
├── yancommerce.db         ← Base de données SQLite (à copier ici)
└── templates/
    ├── index.html         ← Interface Chat BI trilingue
    └── dashboard.html     ← Dashboard BI interactif (Chart.js)
```

---

## 🤖 Architecture Multi-Agents

Le moteur de décision est décomposé en **5 agents spécialisés** :

| Agent | Rôle |
|-------|------|
| **Agent 1 — Détecteur de Langue** | Identifie Darija / Arabe / Français / Anglais via regex patterns |
| **Agent 2 — Extracteur d'Entités (NER)** | Extrait produits, montants, mots-clés BI peu importe la langue |
| **Agent 3 — Générateur SQL** | Mappe l'intention → requête SQL déterministe (pas d'hallucination) |
| **Agent 4 — Conseiller Intelligent** | Génère des conseils métier basés sur les résultats (alertes, recommandations) |
| **Agent 5 — Formateur Trilingue** | Formate la réponse dans la langue détectée |

---

## 🚀 Installation & Démarrage

### 1. Prérequis
```bash
Python 3.9+
```

### 2. Installation
```bash
cd yancommerce_bi
pip install -r requirements.txt
```

### 3. Copier la base de données
```bash
cp chemin/vers/yancommerce.db .
```

### 4. Lancer le serveur
```bash
python app.py
```

### 5. Accès
- **Chat BI :** http://localhost:5000
- **Dashboard :** http://localhost:5000/dashboard

---

## 📡 API Endpoints

| Endpoint | Méthode | Description |
|----------|---------|-------------|
| `GET  /` | GET | Interface chat trilingue |
| `GET  /dashboard` | GET | Dashboard BI |
| `POST /ask` | POST | Requête en langage naturel |
| `GET  /api/dashboard-data` | GET | Données agrégées pour charts |
| `GET  /api/predict-stock` | GET | Prédictions ML rupture |
| `POST /api/export-pdf` | POST | Génération rapport PDF |
| `GET  /api/articles` | GET | Liste complète articles |

### Exemple `/ask`
```json
POST /ask
{
  "question": "شحال من article كاينين فالكاتالوغ؟",
  "language": "auto"
}

Response:
{
  "answer": "3",
  "language": "darija",
  "intent": "count",
  "sql_used": "SELECT COUNT(*) as total_articles FROM articles"
}
```

---

## 🎤 Commande Vocale

La commande vocale utilise l'API **Web Speech Recognition** (intégrée Chrome/Edge) :
- **Darija** → `ar-MA` (arabe marocain)
- **Arabe classique** → `ar-SA`
- **Français** → `fr-FR`
- **Anglais** → `en-US`

> ⚠️ Nécessite Chrome ou Edge. Pas de dépendance externe.

---

## 🔮 Module ML — Prédiction Rupture de Stock

Le module `ml_predictor.py` utilise un **scoring multi-critères** :

```
Risk Score = (stock_score × 0.5) + (marge_score × 0.3) + (prix_score × 0.2)
```

| Critère | Poids | Logique |
|---------|-------|---------|
| Stock actuel | 50% | Plus le stock est bas → risque élevé |
| Marge bénéficiaire | 30% | Article rentable = impact fort si rupture |
| Prix de vente | 20% | Article cher = perte revenue importante |

**Niveaux d'urgence :**
- 🔴 **CRITIQUE** : stock < 20 ou risk_score ≥ 75
- 🟠 **ATTENTION** : stock < 50 ou risk_score ≥ 50
- 🟡 **SURVEILLANCE** : stock < 100
- 🟢 **OK** : stock suffisant

---

## 📊 Dashboard BI — Graphiques

| Graphique | Type | Données |
|-----------|------|---------|
| Top Marges | Bar chart | Marge % par article |
| Répartition Stock | Doughnut | Stock actuel par article |
| Prix Achat vs Vente | Grouped bar | Comparaison prix TTC |
| Scores Risque ML | Radar | Risk score 0-100 |

---

## 📄 Export PDF

Nécessite `reportlab` :
```bash
pip install reportlab
```

Le rapport inclut :
- En-tête YanCommerce avec date et question
- Tableau des résultats avec style professionnel
- Pied de page automatique

---

## 💡 Exemples de Questions

### Darija 🇲🇦
```
شحال من article كاينين فالكاتالوغ؟
أنا بغيت نعرف فين المخزون خفيف
عطيني قائمة ديال كل المنتجات بثمنهم
```

### Arabe 🕌
```
ما هي المنتجات الأكثر ربحية؟
كم عدد المقالات في المخزون؟
```

### Français 🇫🇷
```
Quels produits ont les meilleures marges ?
Montre-moi une analyse globale du stock
Quels articles ont un stock faible ?
```

### Anglais 🇬🇧
```
Show me the stock analysis overview
Which products have the best margins?
```

---

## 🛠️ Extension Future

Pour connecter un LLM (Ollama/Anthropic) en complément du moteur déterministe :
1. Ajouter la dépendance dans `requirements.txt`
2. Créer un `Agent 6 — LLM Fallback` dans `app.py`
3. Le LLM ne prend le relais que si les agents 1-5 ne trouvent pas d'intention

---

*PFE — YanCommerce BI Assistant — Architecture Multi-Agents Trilingue*
