import sqlite3
import os

def reset_database():
    db_path = 'yancommerce.db'
    
    # Ila kant la base kayna, n-msloha bach n-bdaw nqi
    if os.path.exists(db_path):
        os.remove(db_path)
        print("🗑️ Ancienne base supprimée.")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Création de la table avec TOUTES les colonnes nécessaires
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
            stock_actuel INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            source_scan TEXT DEFAULT 'manual'
        )
    """)
    
    # Zid un article de test bach n-choufo wach kolchi khdam
    cursor.execute("""
        INSERT INTO articles (reference, designation_fr, stock_actuel, marge_percent, prix_vente_ttc)
        VALUES ('TEST-001', 'Article Test', 10, 20.0, 100.0)
    """)

    conn.commit()
    conn.close()
    print("✅ Base de données créée avec succès avec toutes les colonnes !")

if __name__ == "__main__":
    reset_database()