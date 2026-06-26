import sqlite3

def update_db():
    conn = sqlite3.connect('yancommerce.db')
    cursor = conn.cursor()
    
    # Zid l-colonnes li khasine
    try:
        cursor.execute("ALTER TABLE articles ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
        cursor.execute("ALTER TABLE articles ADD COLUMN source_scan TEXT DEFAULT 'manual'")
        cursor.execute("ALTER TABLE articles ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
        print("✅ Colonnes ajoutées avec succès !")
    except sqlite3.OperationalError:
        print("⚠️ Les colonnes existent déjà ou erreur de structure.")

    # Selah les valeurs NULL bach ML ma-y-tbloquache
    cursor.execute("UPDATE articles SET marge_percent = 0 WHERE marge_percent IS NULL")
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    update_db()