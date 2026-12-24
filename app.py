from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
import os
from flask import send_from_directory
app = Flask(__name__)
app.secret_key = "cyberteam-groupe4-secret"
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory('static/uploads', filename)

DB = "preinscriptions.db"

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

# Créer la table si elle n'existe pas
def init_db():
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS preinscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT,
        prenoms TEXT,
        telephone TEXT,
        email TEXT,
        date_naissance TEXT,
        nationalite TEXT,
        diplome TEXT,
        annee TEXT,
        etablissement TEXT,
        filiere TEXT,
        niveau TEXT,
        statut TEXT DEFAULT 'En attente',
        paiement TEXT DEFAULT 'Non payé',
                photo_identite TEXT,
        photo_bac TEXT,
        carte_identite TEXT,
        autre_document TEXT
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS reinscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telephone TEXT,
        nom TEXT,
        prenoms TEXT,
        filiere TEXT,
        niveau_actuel TEXT,
        niveau_suivant TEXT,
        paiement TEXT DEFAULT 'Non payé',
        statut TEXT DEFAULT 'En attente',
        date TEXT DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.execute('''CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telephone TEXT,
        message TEXT,
        lu INTEGER DEFAULT 0,
        date TEXT DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

init_db()
def notifier(telephone, message):
    conn = get_db()
    conn.execute("INSERT INTO notifications (telephone, message) VALUES (?, ?)",
                 (telephone, message))
    conn.commit()
    conn.close()

# 1. PAGE D'ACCUEIL
@app.route('/')
def accueil():
    return render_template('accueil.html')

# 2. PAGE FORMULAIRE
@app.route('/formulaire', methods=['GET', 'POST'])
def formulaire():
    if request.method == 'POST':
        nom = request.form['nom']
        prenoms = request.form['prenoms']
        telephone = request.form['telephone']
        email = request.form['email']
        date_naissance = request.form.get('date_naissance', '')
        nationalite = request.form.get('nationalite', '')
        diplome = request.form['diplome']
        annee = request.form['annee']
        etablissement = request.form.get('etablissement', '')
        filiere = request.form['filiere']
        niveau = request.form['niveau']
        # --- Documents ---
        os.makedirs('static/uploads', exist_ok=True)
        fichiers = {}
        for champ in ['photo_identite', 'photo_bac', 'carte_identite', 'autre_document']:
            f = request.files.get(champ)
            if f and f.filename != '':
                nom_fichier = secure_filename(f.filename)
                f.save(os.path.join('static/uploads', nom_fichier))
                fichiers[champ] = nom_fichier
            else:
                fichiers[champ] = ''

        conn = get_db()
        conn.execute("INSERT INTO preinscriptions (nom, prenoms, telephone, email, date_naissance, nationalite, diplome, annee, etablissement, filiere, niveau) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (nom, prenoms, telephone, email, date_naissance, nationalite, diplome, annee, etablissement, filiere, niveau))
        conn.commit()
        conn.execute('UPDATE preinscriptions SET photo_identite=?, photo_bac=?, carte_identite=?, autre_document=? WHERE telephone=?', (fichiers['photo_identite'], fichiers['photo_bac'], fichiers['carte_identite'], fichiers['autre_document'], telephone))
        conn.commit()
        conn.close()
        # On garde le téléphone en session pour afficher la confirmation
        session['telephone'] = telephone
        return redirect(url_for('confirmation'))
    return render_template('formulaire.html')

# 3. PAGE CONFIRMATION
@app.route('/confirmation')
def confirmation():
    telephone = session.get('telephone', '')
    conn = get_db()
    etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1", (telephone,)).fetchone()
    conn.close()
    return render_template('confirmation.html', etudiant=etudiant)

# 4. PAGE SUIVI DOSSIER
@app.route('/suivi', methods=['GET', 'POST'])
def suivi():
    etudiant = None
    if request.method == 'POST':
        telephone = request.form['telephone']
        conn = get_db()
        etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1", (telephone,)).fetchone()
        conn.close()
    return render_template('suivi.html', etudiant=etudiant)

# 5. PAGE PAIEMENT
@app.route('/paiement', methods=['GET', 'POST'])
def paiement():
    message = None
    etudiant = None
    if request.method == 'POST':
        moyen = request.form.get('moyen_paiement', 'Wave')
        montant = request.form.get('montant_paye', '')
        numero = request.form.get('numero_paiement', '').strip()
        conn = get_db()
        etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? OR email=?", (numero, numero)).fetchone()
        if etudiant and etudiant['paiement'] not in ('Payé', 'Confirmé'):
            conn.execute("UPDATE preinscriptions SET paiement=? WHERE id=?", (f"En attente - {moyen} {montant}F - Num: {numero}", etudiant['id']))
            conn.commit()
            message = "Paiement enregistré ! L'admin va le valider."
            etudiant = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (etudiant['id'],)).fetchone()
        elif etudiant:
            message = "Votre paiement est déjà confirmé."
        else:
            message = "Aucun dossier trouvé avec ce numéro : " + numero
        conn.close()
    return render_template('paiement.html', message=message, etudiant=etudiant)
# 5B. VERIFIER PAIEMENT
@app.route('/verifier-paiement', methods=['GET', 'POST'])
def verifier_paiement():
    message = None
    if request.method == 'POST':
        telephone = request.form.get('telephone', '').strip()
        code = request.form.get('code', '').strip()
        conn = get_db()
        row = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC", (telephone,)).fetchone()
        conn.close()
        if not row:
            message = "Aucun dossier trouvé avec ce numéro."
        else:
            d = dict(row)
            nom = d.get('nom') or ''
            prenom = d.get('prenom') or ''
            paiement_val = d.get('paiement') or ''
            if not paiement_val:
                message = f"Dossier trouvé pour {nom} {prenom}, mais aucun paiement déclaré."
            else:
                message = f"Paiement trouvé pour {nom} {prenom} : {paiement_val} - En attente de validation par l'admin."
    return render_template('verifier-paiement.html', message=message)
# 5C. DEPOSER RECU
import os
@app.route('/deposer-recu', methods=['GET', 'POST'])
def deposer_recu():
    message = None
    if request.method == 'POST':
        telephone = request.form.get('telephone', '').strip()
        fichier = request.files.get('recu')
        conn = get_db()
        row = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC", (telephone,)).fetchone()
        if not row:
            message = "Aucun dossier trouvé avec ce numéro."
        elif not fichier or fichier.filename == '':
            message = "Choisis une photo de reçu."
        else:
            os.makedirs('static/recus', exist_ok=True)
            nom_fichier = f"{telephone}_{fichier.filename}"
            chemin = os.path.join('static/recus', nom_fichier)
            fichier.save(chemin)
            try:
                conn.execute("ALTER TABLE preinscriptions ADD COLUMN recu TEXT")
                conn.commit()
            except:
                pass
            conn.execute("UPDATE preinscriptions SET recu=? WHERE id=?", (nom_fichier, row['id']))
            conn.commit()
            message = f"Reçu envoyé pour {dict(row).get('nom','')} {dict(row).get('prenom','')} ! L'admin va vérifier."
        conn.close()
    return render_template('deposer-recu.html', message=message)
# 6. LOGIN ADMIN
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        motdepasse = request.form['motdepasse']
        if motdepasse == "admin123":
            session['admin'] = True
            return redirect(url_for('liste'))
        else:
            return render_template('login.html', erreur="Mot de passe incorrect")
    return render_template('login.html')

# 7. LISTE ADMIN
@app.route('/liste')
def liste():
    if not session.get('admin'):
        return redirect(url_for('login'))
    q = request.args.get('q', '')
    statut = request.args.get('statut', '')
    conn = get_db()
    sql = "SELECT * FROM preinscriptions WHERE 1=1"
    params = []
    if q:
        sql += " AND (nom LIKE ? OR telephone LIKE ? OR filiere LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    if statut:
        sql += " AND statut = ?"
        params.append(statut)
    sql += " ORDER BY id DESC"
    etudiants = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template('liste.html', etudiants=etudiants, q=q, statut=statut)
# 8. VALIDER / REFUSER / PAYE

@app.route('/valider/<int:id>')
def valider(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    e = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (id,)).fetchone()
    if e and e['statut'] == 'Validé':
        conn.execute("UPDATE preinscriptions SET statut='En attente' WHERE id=?", (id,))
        message = "La validation de votre dossier a été annulée. Votre dossier est de nouveau en attente de traitement."
    else:
        conn.execute("UPDATE preinscriptions SET statut='Validé' WHERE id=?", (id,))
        message = "Votre dossier a été validé. Vous pouvez déclarer votre paiement."
    conn.commit(); conn.close()
    if e:
        notifier(e['telephone'], message)
    return redirect(url_for('liste'))

@app.route('/update_paiement/<int:id>')
def update_paiement(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    e = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (id,)).fetchone()
    if e and e['paiement'] == 'Payé':
        conn.execute("UPDATE preinscriptions SET paiement='Non payé' WHERE id=?", (id,))
        message = "La confirmation de votre paiement a été annulée. Veuillez contacter l'administration."
    else:
        conn.execute("UPDATE preinscriptions SET paiement='Payé' WHERE id=?", (id,))
        message = "Votre paiement a été confirmé. Votre inscription est finalisée."
    conn.commit(); conn.close()
    if e:
        notifier(e['telephone'], message)
    return redirect(url_for('liste'))

@app.route('/refuser/<int:id>')
def refuser(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    e = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (id,)).fetchone()
    conn.execute("UPDATE preinscriptions SET statut='Refusé' WHERE id=?", (id,))
    conn.commit(); conn.close()
    if e:
        notifier(e['telephone'], "Votre dossier a été refusé. Contactez l'administration.")
    return redirect(url_for('liste'))

@app.route('/payer/<int:id>')
def payer(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    e = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (id,)).fetchone()
    conn.execute("UPDATE preinscriptions SET paiement='Payé' WHERE id=?", (id,))
    conn.commit(); conn.close()
    if e:
        notifier(e['telephone'], "Votre paiement a été confirmé par l'administration.")
    return redirect(url_for('liste'))

@app.route('/supprimer/<int:id>')
def supprimer(id):
    if not session.get('admin'):
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute("DELETE FROM preinscriptions WHERE id=?", (id,))
    conn.commit(); conn.close()
    return redirect(url_for('liste'))


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

@app.route('/resultat', methods=['GET', 'POST'])
def resultat():
    etudiant = None
    message = None
    if request.method == 'POST':
        numero = request.form.get('numero')
        conn = get_db()
        etudiant = conn.execute("SELECT * FROM preinscriptions WHERE id=?", (numero,)).fetchone()
        conn.close()
        if not etudiant:
            message = "Aucun dossier trouvé avec ce numéro."
    return render_template('resultat.html', etudiant=etudiant, message=message)

@app.route('/reinscription', methods=['GET', 'POST'])
def reinscription():
    etudiant = None
    erreur = None
    if request.method == 'POST':
        tel = request.form.get('telephone', '').strip()
        conn = get_db()
        etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1", (tel,)).fetchone()
        conn.close()
        if not etudiant:
            erreur = "Aucun dossier trouvé avec ce numéro. Vérifie ton numéro."
    return render_template('reinscription.html', etudiant=etudiant, erreur=erreur)

@app.route('/reinscription/confirmer', methods=['POST'])
def reinscription_confirmer():
    tel = request.form.get('telephone')
    niveau_suivant = request.form.get('niveau_suivant')
    niveau_actuel = request.form.get('niveau_actuel')
    conn = get_db()
    e = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1", (tel,)).fetchone()
    if e:
        conn.execute("INSERT INTO reinscriptions (telephone, nom, prenoms, filiere, niveau_actuel, niveau_suivant) VALUES (?, ?, ?, ?, ?, ?)", (e['telephone'], e['nom'], e['prenoms'], e['filiere'], niveau_actuel, niveau_suivant))
        conn.commit()
    conn.close()
    return redirect('/reinscription?ok=1')

@app.route('/admin/reinscriptions')
def admin_reinscriptions():
    if not session.get('admin'):
        return redirect('/login')
    conn = get_db()
    rows = conn.execute("SELECT * FROM reinscriptions ORDER BY id DESC").fetchall()
    conn.close()
    return render_template('admin_reinscriptions.html', rows=rows)
# ESPACE ETUDIANT
@app.route('/espace-etudiant', methods=['GET', 'POST'])
def espace_etudiant():
    erreur = None
    if request.method == 'POST':
        telephone = request.form.get('telephone', '').strip()
        conn = get_db()
        e = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1",
                         (telephone,)).fetchone()
        conn.close()
        if not e:
            erreur = "Aucun dossier trouvé avec ce numéro. Faites d'abord votre préinscription."
        else:
            session['telephone_etudiant'] = telephone
            return redirect(url_for('mon_espace'))
    return render_template('espace_etudiant.html', erreur=erreur)

@app.route('/mon-espace')
def mon_espace():
    telephone = session.get('telephone_etudiant')
    if not telephone:
        return redirect(url_for('espace_etudiant'))
    conn = get_db()
    etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1",
                            (telephone,)).fetchone()
    notifications = conn.execute("SELECT * FROM notifications WHERE telephone=? ORDER BY id DESC",
                                 (telephone,)).fetchall()
    nb_non_lues = conn.execute("SELECT COUNT(*) FROM notifications WHERE telephone=? AND lu=0", (telephone,)).fetchone()[0]
    conn.execute("UPDATE notifications SET lu=1 WHERE telephone=?", (telephone,))
    conn.commit(); conn.close()
    return render_template('mon_espace.html', etudiant=etudiant, notifications=notifications, nb_non_lues=nb_non_lues)

@app.route('/deconnexion-etudiant')
def deconnexion_etudiant():
    session.pop('telephone_etudiant', None)
    return redirect('/')

@app.route('/mes-informations')
def mes_informations():
    telephone = session.get('telephone_etudiant')
    if not telephone:
        return redirect(url_for('espace_etudiant'))
    conn = get_db()
    etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1",
                            (telephone,)).fetchone()
    conn.close()
    return render_template('mes_informations.html', etudiant=etudiant)

@app.route('/mon-dossier')
def mon_dossier():
    telephone = session.get('telephone_etudiant')
    if not telephone:
        return redirect(url_for('espace_etudiant'))
    conn = get_db()
    etudiant = conn.execute("SELECT * FROM preinscriptions WHERE telephone=? ORDER BY id DESC LIMIT 1",
                            (telephone,)).fetchone()
    notifications = conn.execute("SELECT * FROM notifications WHERE telephone=? ORDER BY id DESC",
                                 (telephone,)).fetchall()
    conn.execute("UPDATE notifications SET lu=1 WHERE telephone=?", (telephone,))
    conn.commit()
    conn.close()
    return render_template('mon_dossier.html', etudiant=etudiant, notifications=notifications)

if __name__ == '__main__':
    app.run(debug=True)