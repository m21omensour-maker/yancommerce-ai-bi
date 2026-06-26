import sqlite3
import math

class StockPredictor:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.STOCK_CRITIQUE = 20
        self.STOCK_FAIBLE   = 50
        self.STOCK_OK       = 100

    def _load(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            # Query fih l-colonnes li f-la base jdida
            return [dict(row) for row in conn.execute("SELECT id, reference, designation_fr, designation_ar, prix_vente_ttc, marge_percent, stock_actuel FROM articles").fetchall()]
        finally:
            conn.close()

    def _risk(self, a):
        # HMIYA: Ila kanet chi haja None, n-rdiha 0
        stock = a.get('stock_actuel') or 0
        marge = a.get('marge_percent') or 0
        prix  = a.get('prix_vente_ttc') or 0

        s = max(0, 100 - min(stock, 100))
        m = min(marge / 80 * 100, 100)
        p = min(prix / 200 * 100, 100)
        return round(s*.5 + m*.3 + p*.2, 2)

    def _urgency(self, stock, risk):
        if stock <= 20 or risk >= 75: return {"level":"critique","color":"#ef4444","emoji":"🔴","fr":"CRITIQUE — Commander immédiatement","ar":"حرج — اطلب فوراً","darija":"ضروري جدا — أمر الشراء دابا!"}
        if stock <= 50 or risk >= 50: return {"level":"attention","color":"#f97316","emoji":"🟠","fr":"ATTENTION — Planifier un réapprovisionnement","ar":"تنبيه","darija":"انتباه — خطط باش تعمر المخزون"}
        if stock <= 100: return {"level":"surveillance","color":"#eab308","emoji":"🟡","fr":"SURVEILLANCE — À surveiller","ar":"مراقبة","darija":"راقب — المخزون مشى"}
        return {"level":"ok","color":"#22c55e","emoji":"🟢","fr":"OK — Stock suffisant","ar":"جيد","darija":"مزيان — المخزون كافي"}

    def predict_reorder_needs(self):
        articles_list = []
        for a in self._load():
            # HMIYA: S-lah mouchkil l-qessma 3la None
            marge_val = a.get('marge_percent') if a.get('marge_percent') is not None else 10
            stock_val = a.get('stock_actuel') if a.get('stock_actuel') is not None else 0
            
            risk = self._risk(a)
            urgency = self._urgency(stock_val, risk)
            
            # Calcul daily_sales b-hmiya
            daily = max(0.5, marge_val / 20)
            
            articles_list.append({
                **a,
                'risk_score': risk,
                'days_remaining': min(math.ceil(stock_val / daily), 365),
                'recommended_order': round(daily * 30 * 3),
                'urgency': urgency
            })
            
        order = {'critique': 0, 'attention': 1, 'surveillance': 2, 'ok': 3}
        articles_list.sort(key=lambda x: (order.get(x['urgency']['level'], 4), x['stock_actuel'] or 0))
        return articles_list

# ── Test ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    predictor = StockPredictor("yancommerce.db")
    for r in predictor.predict_reorder_needs():
        print(f"{r['urgency']['emoji']} {r['reference']} - Stock: {r['stock_actuel']}")