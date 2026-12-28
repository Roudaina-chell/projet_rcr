
"""
predicats.py : logique classique du PREMIER ORDRE (logique des predicats)

PRINCIPE
  - Les connaissances sont des FAITS (atomes sans variable) : Etudiant(e1), Maitrise(e1, prog), Exige(IA, data)...
  - Les connaissances generales sont des REGLES universellement quantifiees (∀x, ∀s, ∀c...).
  - Une seule base de faits contient TOUS les etudiants ; une seule regle s'applique a tous.

REGLES D'INFERENCE (logiques, valables pour tout domaine) utilisees par le moteur :
  - Instanciation universelle : de ∀x φ(x), on deduit φ(a) pour toute constante a   (substitution [x | a])
  - Introduction de la conjonction : de A et B, on deduit A ∧ B                       (toutes les conditions d'une regle)
  - Modus Ponens : de A et A ⇒ B, on deduit B
  Le moteur les combine : c'est le MODUS PONENS GENERALISE (chainage avant avec unification).

REGLES METIER (connaissances du domaine universitaire) : P0 a P5, ci-dessous.
  Notation : ∀ pour tout, ∧ et, ⇒ implique.  x : etudiant, s : specialite, c : competence ou critere.

  P0 Admission       ∀x ( Etudiant(x) ∧ Satisfait(x,cgpa) ∧ Satisfait(x,backlog)                 ⇒ Eligible(x) )
  P1 Refus           ∀x ∀c ( Etudiant(x) ∧ Echec(x,c)                                              ⇒ NonEligible(x) )
  P2 Accessibilite   ∀x ∀s ∀c1 ∀c2 ( Etudiant(x) ∧ Eligible(x) ∧ Exige(s,c1) ∧ Exige(s,c2) ∧ c1≠c2
                                      ∧ Maitrise(x,c1) ∧ Maitrise(x,c2)                          ⇒ Accessible(x,s) )
  P3 Blocage         ∀x ∀s ∀c ( Etudiant(x) ∧ Eligible(x) ∧ Exige(s,c) ∧ Manque(x,c)              ⇒ Bloque(x,s,c) )
  P4 Recommandation  ∀x ∀s ( Etudiant(x) ∧ Accessible(x,s) ∧ Interet(x,s)                         ⇒ Recommande(x,s) )
  P5 Objectif bloque ∀x ∀s ∀c ( Etudiant(x) ∧ Interet(x,s) ∧ Bloque(x,s,c)                        ⇒ ObjectifBloque(x,s,c) )

  Les variables qui n'apparaissent que dans les conditions (c, c1, c2) sont quantifiees ∀ devant la regle :
  ∀c (A(c) ⇒ B) est equivalent a (∃c A(c)) ⇒ B. La regle P1 se lit donc : si AU MOINS UN critere echoue, l'etudiant est refuse.
  Le predicat Etudiant(x) type la variable x : la regle ne s'applique qu'aux constantes declarees etudiants.

CONTRAINTES D'INTEGRITE (verifiees, ce ne sont pas des regles de deduction)
  C1 ∀x ¬( Eligible(x) ∧ NonEligible(x) )
  C2 ∀x ∀s ∀c ¬( Accessible(x,s) ∧ Bloque(x,s,c) )
  C3 aucun fait contradictoire : ¬( Maitrise ∧ Manque ), ¬( Satisfait ∧ Echec ), ¬( Inconnu ∧ valeur connue )
  T1 tout fait sur un etudiant porte sur une constante declaree Etudiant
  I1 les interets positifs, absents et inconnus correspondent aux valeurs 1, 0 et None

PROPRIETES DE COMPLETUDE (verifiees)
  K1 ∀x ( Etudiant(x) ⇒ Eligible(x) ∨ NonEligible(x) )                     si les donnees d'acces sont connues
  K2 ∀x ∀s ( Eligible(x) ⇒ Accessible(x,s) ∨ ∃c Bloque(x,s,c) )          si les competences exigees sont connues
  K3 ∀x ∀s ( Interet(x,s) ⇒ Recommande(x,s) ∨ NonEligible(x) ∨ ∃c ObjectifBloque(x,s,c) )  idem

DONNEES MANQUANTES : une case vide est conservee dans les metadonnees inconnus sous la forme (x, critere).
Elle ne produit AUCUN fait positif ni negatif : la logique classique ne devine pas. Les cas qui en dependent
sont comptes comme "indetermines".
"""
import argparse
from classique import charger_profils, raisonner, CGPA_MIN, BACKLOG_MAX, NIVEAU_MIN

# ============================================================
# 1. OUTILS : unification, substitution, instanciation
# ============================================================
def est_var(t):
    """Une variable est une chaine qui commence par '?' (ex: '?x'). Tout le reste est une constante."""
    return isinstance(t, str) and t.startswith("?")

def unifier(motif, fait, subst):
    """UNIFICATION. Essaie de rendre un motif (condition d'une regle, avec variables) identique a un fait.
    Exemple : motif ('Maitrise','?x','?c1') et fait ('Maitrise','e1','prog') donnent {'?x':'e1', '?c1':'prog'}.
    Retourne la substitution enrichie, ou None si les deux ne sont pas compatibles
    (autre predicat, autre arite, constante differente, ou variable deja liee a une autre valeur)."""
    if len(motif) != len(fait):
        return None
    s = dict(subst)
    for m, f in zip(motif, fait):
        if est_var(m):
            if m in s and s[m] != f:      # la meme variable doit recevoir la meme valeur partout
                return None
            s[m] = f
        elif m != f:                      # constante du motif differente de celle du fait
            return None
    return s

def appliquer(atome, subst):
    """SUBSTITUTION / INSTANCIATION UNIVERSELLE. Remplace chaque variable par sa valeur.
    Exemple : (Accessible, ?x, ?s) avec [?x|e1, ?s|IA] donne (Accessible, e1, IA)."""
    return tuple(subst.get(t, t) if est_var(t) else t for t in atome)

def substitutions(conditions, index, subst=None):
    """Toutes les substitutions qui satisfont la CONJONCTION des conditions (introduction de la conjonction).
    On traite la 1re condition contre tous les faits du meme predicat, puis la suite avec la substitution obtenue.
    ('!=', a, b) est un test d'inegalite : a placer APRES les conditions qui lient a et b."""
    subst = subst or {}
    if not conditions:
        yield subst
        return
    premiere, reste = conditions[0], conditions[1:]
    if premiere[0] == "!=":
        if subst.get(premiere[1], premiere[1]) != subst.get(premiere[2], premiere[2]):
            yield from substitutions(reste, index, subst)
        return
    for fait in index.get(premiere[0], ()):
        s = unifier(premiere, fait, subst)
        if s is not None:
            yield from substitutions(reste, index, s)

# ============================================================
# 2. BASE DE CONNAISSANCES DU DOMAINE (faits generaux, pas des regles)
# ============================================================
# Exige(s, c) : la specialite s exige la competence c (chaque specialite exige exactement 2 competences)
CONNAISSANCES = {
    ("Exige", "IA", "data"),       ("Exige", "IA", "prog"),
    ("Exige", "GL", "prog"),       ("Exige", "GL", "pb"),
    ("Exige", "CYBER", "domaine"), ("Exige", "CYBER", "pb"),
}
SPECIALITES = ("IA", "GL", "CYBER")

# ============================================================
# 3. REGLES METIER (formules du premier ordre) : (nom, conditions, conclusion)
#    Chaque regle est implicitement quantifiee universellement sur toutes ses variables.
# ============================================================
REGLES = [
    ("P0", [("Etudiant", "?x"), ("Satisfait", "?x", "cgpa"), ("Satisfait", "?x", "backlog")],
           ("Eligible", "?x")),
    ("P1", [("Etudiant", "?x"), ("Echec", "?x", "?c")],
           ("NonEligible", "?x")),
    ("P2", [("Etudiant", "?x"), ("Eligible", "?x"), ("Exige", "?s", "?c1"), ("Exige", "?s", "?c2"),
            ("Maitrise", "?x", "?c1"), ("Maitrise", "?x", "?c2"), ("!=", "?c1", "?c2")],
           ("Accessible", "?x", "?s")),
    ("P3", [("Etudiant", "?x"), ("Eligible", "?x"), ("Exige", "?s", "?c"), ("Manque", "?x", "?c")],
           ("Bloque", "?x", "?s", "?c")),
    ("P4", [("Etudiant", "?x"), ("Accessible", "?x", "?s"), ("Interet", "?x", "?s")],
           ("Recommande", "?x", "?s")),
    ("P5", [("Etudiant", "?x"), ("Interet", "?x", "?s"), ("Bloque", "?x", "?s", "?c")],
           ("ObjectifBloque", "?x", "?s", "?c")),
]

# ============================================================
# 4. DONNEES -> FAITS (une constante x par etudiant)
# ============================================================
COMPETENCES = {"prog": "programming_level", "data": "data_analysis_level",
               "domaine": "domain_knowledge_level", "pb": "problem_solving_level"}
INTERETS = {"interest_AI": "IA", "interest_software": "GL", "interest_cybersecurity": "CYBER"}

def constantes(profils):
    """Une constante par ETUDIANT. Les profile_id en double sont distingues par #1, #2."""
    total, vus, res = {}, {}, []
    for p in profils:
        total[p["profile_id"]] = total.get(p["profile_id"], 0) + 1
    for p in profils:
        i = p["profile_id"]
        vus[i] = vus.get(i, 0) + 1
        res.append(i if total[i] == 1 else f"{i}#{vus[i]}")
    return res

def faits_etudiant(p, x):
    """Retourne les faits logiques d'un etudiant et ses donnees inconnues."""
    f = {("Etudiant", x)}                     # declaration explicite de l'etudiant
    inconnus = set()
    if p["cgpa"] is None:
        inconnus.add((x, "cgpa"))
    else:
        f.add(("Satisfait", x, "cgpa") if p["cgpa"] >= CGPA_MIN else ("Echec", x, "cgpa"))
    if p["backlog_count"] is None:
        inconnus.add((x, "backlog"))
    else:
        f.add(("Satisfait", x, "backlog") if p["backlog_count"] <= BACKLOG_MAX else ("Echec", x, "backlog"))
    for c, col in COMPETENCES.items():
        if p[col] is None:
            inconnus.add((x, c))
        else:
            f.add(("Maitrise", x, c) if p[col] >= NIVEAU_MIN else ("Manque", x, c))
    for col, s in INTERETS.items():
        if p[col] == 1:
            f.add(("Interet", x, s))
        elif p[col] is None:
            inconnus.add((x, s))
    return f, inconnus

def base_de_faits(profils, consts):
    faits = set(CONNAISSANCES)
    inconnus = set()
    for p, x in zip(profils, consts):
        faits_etudiant_profil, inconnus_profil = faits_etudiant(p, x)
        faits |= faits_etudiant_profil
        inconnus |= inconnus_profil
    return faits, inconnus

# ============================================================
# 5. MOTEUR : Modus Ponens generalise (chainage avant)
# ============================================================
def chainage_avant(faits_initiaux):
    """Applique les regles en boucle jusqu'au POINT FIXE (plus aucun fait nouveau).
    Pour chaque regle : on cherche toutes les substitutions qui rendent TOUTES les conditions vraies
    (unification contre la base), on instancie la conclusion avec chacune (instanciation universelle),
    et on ajoute le fait obtenu (modus ponens). La justification memorise (regle, conditions, substitution)."""
    faits = set(faits_initiaux)
    index = {}                                   # predicat -> faits, pour ne parcourir que les faits utiles
    for f in faits:
        index.setdefault(f[0], []).append(f)
    justif = {}
    nouveau = True
    while nouveau:
        nouveau = False
        for nom, conds, concl in REGLES:
            for s in list(substitutions(conds, index)):
                nf = appliquer(concl, s)
                if nf not in faits:
                    faits.add(nf)
                    index.setdefault(nf[0], []).append(nf)
                    justif[nf] = (nom, [appliquer(c, s) for c in conds if c[0] != "!="], s)
                    nouveau = True
    return faits, justif

# ============================================================
# 6. RESULTATS ET VERIFICATIONS (coherence et completude)
# ============================================================
def resultats(faits, x):
    acc = sorted(f[2] for f in faits if f[0] == "Accessible" and f[1] == x)
    rec = sorted(f[2] for f in faits if f[0] == "Recommande" and f[1] == x)
    return ("Eligible", x) in faits, acc, rec

PREDICATS_ETUDIANT = ("Satisfait", "Echec", "Maitrise", "Manque", "Interet",
                      "Eligible", "NonEligible", "Accessible", "Bloque", "Recommande", "ObjectifBloque")

def verifier(profils, consts, faits, inconnus):
    """Retourne (violations, indetermines). Les violations doivent valoir 0.
    Les indetermines sont les cas ou une donnee manquante empeche de conclure (limite de la logique classique)."""
    bloques = {(f[1], f[2]) for f in faits if f[0] == "Bloque"}
    objectifs = {(f[1], f[2]) for f in faits if f[0] == "ObjectifBloque"}
    exige = {s: [f[2] for f in CONNAISSANCES if f[1] == s] for s in SPECIALITES}
    v = {k: 0 for k in ("equivalence", "C1", "C2", "C3", "T1", "I1", "K1", "K2", "K3")}
    ind = {"statut": 0, "specialites": 0, "interets": 0, "interets_inconnus": 0}

    # C3 : faits contradictoires ;  T1 : tout fait sur un sujet porte sur un Etudiant declare
    etudiants = {f[1] for f in faits if f[0] == "Etudiant"}
    v["T1"] += sum(x not in etudiants for x, _ in inconnus)
    for f in faits:
        if f[0] in PREDICATS_ETUDIANT and f[1] not in etudiants:
            v["T1"] += 1
        if f[0] == "Maitrise" and ("Manque", f[1], f[2]) in faits: v["C3"] += 1
        if f[0] == "Satisfait" and ("Echec", f[1], f[2]) in faits: v["C3"] += 1
    for x, critere in inconnus:
        if any((g, x, critere) in faits
               for g in ("Maitrise", "Manque", "Satisfait", "Echec", "Interet")):
            v["C3"] += 1

    for p, x in zip(profils, consts):
        r = raisonner(p)
        v["equivalence"] += resultats(faits, x) != (r["eligible"], r["accessibles"], r["recommandees"])
        for col, s in INTERETS.items():
            v["I1"] += (("Interet", x, s) in faits) != (p[col] == 1)
            v["I1"] += ((x, s) in inconnus) != (p[col] is None)
            if p[col] is None:
                ind["interets_inconnus"] += 1
        elig, nonelig = ("Eligible", x) in faits, ("NonEligible", x) in faits
        v["C1"] += elig and nonelig
        statut_inconnu = (x, "cgpa") in inconnus or (x, "backlog") in inconnus
        if not (elig or nonelig):                          # K1
            if statut_inconnu: ind["statut"] += 1
            else: v["K1"] += 1
        for s in SPECIALITES:
            acc, blq = ("Accessible", x, s) in faits, (x, s) in bloques
            v["C2"] += acc and blq
            comp_inconnue = any((x, c) in inconnus for c in exige[s])
            if elig and not (acc or blq):                  # K2
                if comp_inconnue: ind["specialites"] += 1
                else: v["K2"] += 1
            if ("Interet", x, s) in faits:                 # K3
                if not (("Recommande", x, s) in faits or nonelig or (x, s) in objectifs):
                    if statut_inconnu or comp_inconnue: ind["interets"] += 1
                    else: v["K3"] += 1
    return v, ind

def expliquer(faits, justif, x, inconnus):
    print(f"\nEtudiant {x}")
    base = [str(f) for f in faits if len(f) > 2 and f[1] == x and
            f[0] in ("Satisfait", "Echec", "Maitrise", "Manque", "Interet")]
    base.extend(str(("Inconnu", sujet, critere)) for sujet, critere in inconnus
                if sujet == x)
    base.sort()
    print("  Faits :", ", ".join(base))
    for f in sorted(justif, key=str):
        if len(f) > 1 and f[1] == x:
            nom, conds, s = justif[f]
            print(f"  {f}  <-  {nom}  avec {s}")

def statistiques(faits):
    n = lambda pred, i=None, val=None: sum(1 for f in faits if f[0] == pred and (i is None or f[i] == val))
    print(f"Eligibles : {n('Eligible')} | Non eligibles : {n('NonEligible')}")
    for s in SPECIALITES:
        print(f"  {s:6} accessible : {n('Accessible', 2, s):3} | recommandee : {n('Recommande', 2, s):3}"
              f" | blocages (etudiant, competence) : {n('Bloque', 2, s)}")
    print(f"Objectifs bloques : {n('ObjectifBloque')}")

# ============================================================
# 7. TESTS DES REGLES P0 A P5 (profils synthetiques)
# ============================================================
def _profil(i, cgpa=7.0, backlog=0, prog=80, data=80, domaine=80, pb=80, ia=0, gl=0, cyber=0):
    return {"profile_id": i, "cgpa": cgpa, "backlog_count": backlog, "programming_level": prog,
            "data_analysis_level": data, "domain_knowledge_level": domaine, "problem_solving_level": pb,
            "interest_AI": ia, "interest_software": gl, "interest_cybersecurity": cyber}

def _moteur(profils, extra=()):
    consts = constantes(profils)
    base, inconnus = base_de_faits(profils, consts)
    faits, justif = chainage_avant(base | set(extra))
    return faits, consts, inconnus

def tester_regles():
    print("\nTESTS DES REGLES (logique des predicats)")
    print("-" * 52)
    # P0 : admission
    f, c, _ = _moteur([_profil(1)])
    assert ("Eligible", 1) in f and ("NonEligible", 1) not in f
    print("[OK] P0 : criteres d'acces remplis => Eligible")
    # P1 : un seul critere echoue suffit ; sans donnee, ni Eligible ni NonEligible
    f, c, _ = _moteur([_profil(1, cgpa=5.0)])
    assert ("NonEligible", 1) in f and ("Eligible", 1) not in f
    f, c, _ = _moteur([_profil(2, cgpa=None, backlog=5)])
    assert ("NonEligible", 2) in f
    f, c, _ = _moteur([_profil(3, cgpa=None, backlog=0)])
    assert ("Eligible", 3) not in f and ("NonEligible", 3) not in f
    print("[OK] P1 : un critere rate => NonEligible ; critere inconnu seul => aucune conclusion")
    # P2 : accessibilite generale
    f, c, _ = _moteur([_profil(1, pb=40)])
    assert ("Accessible", 1, "IA") in f and ("Accessible", 1, "GL") not in f and ("Accessible", 1, "CYBER") not in f
    print("[OK] P2 : eligible + 2 competences exigees => Accessible (sinon non)")
    # P3 : blocage avec la raison
    assert ("Bloque", 1, "GL", "pb") in f and ("Bloque", 1, "CYBER", "pb") in f and ("Bloque", 1, "IA", "pb") not in f
    f2, c2, _ = _moteur([_profil(2, cgpa=5.0, pb=40)])
    assert not any(x[0] == "Bloque" for x in f2)
    print("[OK] P3 : competence manquante => Bloque(x, s, c) ; pas de blocage si non eligible")
    # P4 : recommandation
    f, c, _ = _moteur([_profil(1, ia=1, gl=1, pb=40)])
    assert ("Recommande", 1, "IA") in f and ("Recommande", 1, "GL") not in f
    print("[OK] P4 : accessible + interet => Recommande ; interet bloque => pas de recommandation")
    # P5 : objectif bloque
    assert ("ObjectifBloque", 1, "GL", "pb") in f
    print("[OK] P5 : interet pour une specialite bloquee => ObjectifBloque avec la competence en cause")
    # Donnee manquante : aucun fait fabrique
    f, c, inconnus = _moteur([_profil(1, prog=None)])
    assert ("Accessible", 1, "IA") not in f and not any(x[:3] == ("Bloque", 1, "IA") for x in f)
    assert ("Accessible", 1, "CYBER") in f
    assert (1, "prog") in inconnus and ("Inconnu", 1, "prog") not in f
    print("[OK] Competence inconnue : ni Accessible ni Bloque pour les specialites qui en dependent")
    # Interets : 1, 0 et None ont des representations distinctes
    profils_interets = [
        _profil(1, ia=1),
        _profil(2, ia=0),
        _profil(3, ia=None),
    ]
    f, c, inconnus = _moteur(profils_interets)
    assert ("Interet", 1, "IA") in f and (1, "IA") not in inconnus
    assert ("Interet", 2, "IA") not in f and (2, "IA") not in inconnus
    assert ("Interet", 3, "IA") not in f and (3, "IA") in inconnus
    assert ("Recommande", 3, "IA") not in f
    violations, ind = verifier(profils_interets, c, f, inconnus)
    assert violations["I1"] == 0 and ind["interets_inconnus"] == 1
    print("[OK] Interets : 1 positif, 0 absent, None inconnu et sans recommandation")
    # Generalite : une 4e specialite s'ajoute par des FAITS, sans nouvelle regle
    f, c, _ = _moteur([_profil(1)], extra={("Exige", "ROB", "prog"), ("Exige", "ROB", "pb")})
    assert ("Accessible", 1, "ROB") in f
    print("[OK] Generalite : nouvelle specialite ajoutee par 2 faits Exige, aucune regle modifiee")
    # Typage : une constante non declaree Etudiant n'active aucune regle
    f, c, _ = _moteur([_profil(1)], extra={("Satisfait", "fantome", "cgpa"), ("Satisfait", "fantome", "backlog")})
    assert ("Eligible", "fantome") not in f
    print("[OK] Etudiant(x) : les regles ne s'appliquent qu'aux constantes declarees etudiants")
    print("-" * 52)
    print("Tous les tests de regles sont reussis !")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Logique classique du premier ordre")
    ap.add_argument("--profile", help="etudiant (ex: 100335 ou 100476#2)")
    ap.add_argument("--csv", help="autre fichier CSV (par defaut : celui de classique.py)")
    ap.add_argument("--test", action="store_true", help="tester les regles P0 a P5")
    args = ap.parse_args()
    if args.test:
        tester_regles()
        raise SystemExit
    profils = charger_profils(args.csv) if args.csv else charger_profils()
    consts = constantes(profils)
    base, inconnus = base_de_faits(profils, consts)
    faits, justif = chainage_avant(base)
    print(f"{len(profils)} etudiants | {len(faits)} faits apres deduction")
    print(f"{len(inconnus)} valeurs inconnues suivies separement\n")
    statistiques(faits)
    print("\nVerification (nombre de violations, 0 attendu) :")
    violations, indetermines = verifier(profils, consts, faits, inconnus)
    for k, val in violations.items():
        print(f"  {k:12}: {val}  {'OK' if val == 0 else 'KO'}")
    print("\nCas indetermines a cause de donnees manquantes (limite de la logique classique) :")
    print(f"  statut d'eligibilite : {indetermines['statut']} etudiant(s)")
    print(f"  (etudiant, specialite) sans verdict : {indetermines['specialites']}")
    print(f"  interets sans verdict : {indetermines['interets']}")
    print(f"  interets inconnus : {indetermines['interets_inconnus']}")
    if args.profile:
        x = int(args.profile) if args.profile.isdigit() else args.profile
        expliquer(faits, justif, x, inconnus)
        