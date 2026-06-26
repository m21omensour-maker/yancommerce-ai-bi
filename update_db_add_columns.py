import sqlite3

def update_db():
    conn = sqlite3.connect('yancommerce.db')
    cursor = conn.cursor()
    try:
        cursor.execute("ALTER TABLE articles ADD COLUMN fournisseur TEXT DEFAULT ''")
        print("✅ Colonne 'fournisseur' ajoutée")
    except sqlite3.OperationalError as e:
        print("⚠️", e)
    try:
        cursor.execute("ALTER TABLE articles ADD COLUMN date_scan TEXT DEFAULT ''")
        print("✅ Colonne 'date_scan' ajoutée")
    except sqlite3.OperationalError as e:
        print("⚠️", e)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    update_db()