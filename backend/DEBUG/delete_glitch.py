from sqlalchemy import text
from database import SessionLocal

def sniper_glitch():
    db = SessionLocal()
    print("\n" + "="*60)
    print("🎯 RECHERCHE DE LA MAIN 'GLITCH' (MAX PROFIT)")
    print("="*60)

    # 1. On cherche simplement la main avec le plus gros profit
    # C'est forcément elle qui casse le graphique
    sql = text("SELECT id, profit, date_played, game_type FROM hands ORDER BY profit DESC LIMIT 1")
    glitch = db.execute(sql).fetchone()

    if not glitch:
        print("✅ Aucune main trouvée dans la base.")
        return

    hand_id = glitch[0]
    profit = glitch[1]
    date = glitch[2]
    game = glitch[3]

    print(f"🚨 COUPABLE TROUVÉ :")
    print(f"   🆔 ID Main   : {hand_id}")
    print(f"   💰 Profit    : {profit} €")
    print(f"   📅 Date      : {date}")
    print(f"   🃏 Jeu       : {game}")
    
    print("-" * 60)

    if profit < 1000:
        print("⚠️ ATTENTION : Le plus gros profit est inférieur à 1000€.")
        print("   Ce n'est peut-être pas un glitch. Voulez-vous vraiment continuer ?")
    else:
        print("🔥 C'est clairement le bug des 112M€.")

    # 2. Confirmation
    confirm = input(f"\n🗑️ SUPPRIMER la main {hand_id} ? (y/n) : ")
    
    if confirm.lower() == 'y':
        print("   -> Suppression Hand...")
        db.execute(text(f"DELETE FROM hands WHERE id = '{hand_id}'"))
        
        print("   -> Suppression Players associés...")
        db.execute(text(f"DELETE FROM players WHERE hand_id = '{hand_id}'"))
        
        print("   -> Suppression Actions associées...")
        db.execute(text(f"DELETE FROM actions WHERE hand_id = '{hand_id}'"))
        
        db.commit()
        print("\n✅ MAIN SUPPRIMÉE AVEC SUCCÈS.")
        print("🔄 Actualisez votre Dashboard, le graphique devrait être réparé.")
    else:
        print("\n❌ Opération annulée. La main est toujours là.")

    db.close()

if __name__ == "__main__":
    sniper_glitch()