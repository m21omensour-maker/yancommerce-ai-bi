import sqlite3

def setup_real_database():
    conn = sqlite3.connect('yancommerce.db')
    cursor = conn.cursor()

    cursor.execute("DROP TABLE IF EXISTS articles")
    cursor.execute("""
        CREATE TABLE articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference TEXT UNIQUE,
            designation_fr TEXT,
            designation_ar TEXT,
            prix_achat_ht REAL,
            prix_achat_ttc REAL,
            prix_vente_ht REAL,
            prix_vente_ttc REAL,
            marge_percent REAL,
            stock_actuel INTEGER
        )
    """)

    # قائمة سلع واقعية (Droguerie / Matériaux de construction)
    data = [
        ("Ciment Noir CPJ45", "إسمنت أسود", 55.00, 20, 10),
        ("Ciment Blanc", "إسمنت أبيض", 120.00, 20, 15),
        ("Fer de 8 (6m)", "حديد 8", 45.00, 20, 12),
        ("Fer de 10 (6m)", "حديد 10", 68.00, 20, 12),
        ("Brique 8 trous", "ياجور 8 ثقوب", 1.80, 20, 25),
        ("Brique 12 trous", "ياجور 12 ثقب", 2.50, 20, 22),
        ("Peinture Vinyle 10kg", "صباغة فينيل", 180.00, 20, 30),
        ("Peinture Satinée", "صباغة ساتيني", 450.00, 20, 35),
        ("Robinet de douche", "روبيني دوش", 150.00, 20, 40),
        ("Tuyau PVC 110 (4m)", "قادوس 110", 85.00, 20, 18),
        ("Câble 1.5mm (100m)", "خيط كهرباء 1.5", 220.00, 20, 15),
        ("Câble 2.5mm (100m)", "خيط كهرباء 2.5", 340.00, 20, 15),
        ("Pelle de chantier", "بالا", 65.00, 20, 25),
        ("Brouette Pro", "برويطة", 320.00, 20, 20),
        ("Colle Carrelage 25kg", "لصاق الكارلاج", 75.00, 20, 15),
        ("Blanco UHU", "مصحح", 12.00, 20, 45)
    ]

    for i, item in enumerate(data):
        name_fr, name_ar, p_achat_ht, tva, marge = item
        
        # حسابات منطقية
        p_achat_ttc = round(p_achat_ht * (1 + tva/100), 2)
        p_vente_ttc = round(p_achat_ttc * (1 + marge/100), 2)
        p_vente_ht = round(p_vente_ttc / (1 + tva/100), 2)
        ref = f"ART-{2026:02d}-{i+1:03d}"
        stock = 5 if i % 3 == 0 else 50 # تنويع الستوك باش يبانو التنبيهات (Stock Faible)

        cursor.execute("""
            INSERT INTO articles (reference, designation_fr, designation_ar, 
            prix_achat_ht, prix_achat_ttc, prix_vente_ht, prix_vente_ttc, 
            marge_percent, stock_actuel)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (ref, name_fr, name_ar, p_achat_ht, p_achat_ttc, p_vente_ht, p_vente_ttc, marge, stock))

    conn.commit()
    conn.close()
    print(f"✅ Base de données mise à jour avec {len(data)} articles réels.")

if __name__ == "__main__":
    setup_real_database()