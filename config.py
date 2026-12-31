"""
config.py : seuils uniques du projet (ASCII seulement, pour eviter tout probleme d'encodage).

Regle : toujours `from config import NOM`, jamais de chiffre ecrit en dur ailleurs.

Qui importe quoi :
    default.py   -> BACKLOG_MAX, BON, CGPA_ACCES, CGPA_BON, FAIBLE   (les 5 sont obligatoires)
    classique.py -> BACKLOG_MAX, BON, CGPA_ACCES
    NEUTRE n'est utilisee ni par default.py ni par classique.py (reservee a la partie floue).

PROVENANCE DE CHAQUE VALEUR

DEFINIES PAR LE DATASET / LE TP
    Colonne eligibility_rule_note du CSV, identique sur les 150 lignes :
    "Proposed TP rule: CGPA >= 6.0 and backlog_count <= 2 (not from original dataset)"
        CGPA_ACCES  = 6.0
        BACKLOG_MAX = 2
    Verifie : cette regle redonne la colonne access_eligible sur 150 lignes sur 150.

CHOIX D'ANALYSE : NON definis par le dataset ni par l'enonce, A VALIDER par l'equipe
    Reperes arrondis tires de la distribution du dataset :
        BON      = 70   medianes des 4 niveaux : 69.8 / 72.4 / 71.2 / 73.8
        FAIBLE   = 50   10e percentiles des 4 niveaux : 47.9 / 54.1 / 53.5 / 57.1
        CGPA_BON = 8.0  3e quartile du CGPA : 8.13
    Changer une de ces valeurs change les resultats du moteur.

NON UTILISEE PAR default.py
        NEUTRE = 50     valeur neutre prevue pour la partie floue
"""

# --- Acces (defini par le dataset / le TP) ---------------------------------
CGPA_ACCES = 6.0     # CGPA minimum pour etre accessible (echelle 0-10)
BACKLOG_MAX = 2      # nombre maximal de matieres non validees

# --- Seuils d'analyse (choix a valider) ------------------------------------
CGPA_BON = 8.0       # "dossier solide" (CGPA >= 8.0)
BON = 70             # niveau >= 70  -> "bon"     (echelle 0-100)
FAIBLE = 50          # niveau <  50  -> "faible"  (echelle 0-100)

# --- Reservee a la partie floue --------------------------------------------
NEUTRE = 50          # valeur neutre quand un niveau est inconnu