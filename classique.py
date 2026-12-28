"""
classique.py
Raisonnement en logique classique
Methode : Chainage avant (Forward Chaining)

Projet : Systeme d'orientation universitaire
Dataset : 150 profils d'etudiants
"""


import csv
import argparse
import math
import sys
from pathlib import Path


# ============================================================
# 1. CONFIGURATION ET SEUILS
# ============================================================

# Le dossier data doit se trouver a cote de ce fichier.
DOSSIER_PROJET = Path(__file__).resolve().parent
CHEMIN_CSV = DOSSIER_PROJET / "data" / "dataset_orientation_RCR.csv"

# Seuils de transformation des valeurs numeriques en faits.
CGPA_MIN = 6.0
BACKLOG_MAX = 2
NIVEAU_MIN = 65.0


# ============================================================
# 2. BASE DE REGLES
# ============================================================

# Chaque regle est representee par :
# (nom de la regle, ensemble des conditions, conclusion)
#
# Lecture : conditions (ET) => conclusion
REGLES = [
    ("R0", {"cgpa_ok", "backlog_ok"}, "eligible"),

    ("R1", {"eligible", "data_ok", "prog_ok"},
     "accessible_IA"),

    ("R2", {"eligible", "prog_ok", "pb_ok"},
     "accessible_GL"),

    ("R3", {"eligible", "domaine_ok", "pb_ok"},
     "accessible_CYBER"),

    ("R4", {"accessible_IA", "interet_IA"},
     "recommande_IA"),

    ("R5", {"accessible_GL", "interet_GL"},
     "recommande_GL"),

    ("R6", {"accessible_CYBER", "interet_CYBER"},
     "recommande_CYBER"),
]


# ============================================================
# 3. COLONNES NECESSAIRES
# ============================================================

COLONNES_REELLES = (
    "cgpa",
    "programming_level",
    "data_analysis_level",
    "domain_knowledge_level",
    "problem_solving_level",
)

COLONNES_ENTIERES = (
    "backlog_count",
    "interest_AI",
    "interest_software",
    "interest_cybersecurity",
    "access_eligible",
    "profile_id",
)

COLONNES_REQUISES = set(
    COLONNES_REELLES + COLONNES_ENTIERES
)


def eligibilite_determinable(profil):
    """Indique si les donnees permettent de conclure sur l'eligibilite."""
    cgpa = profil["cgpa"]
    backlog_count = profil["backlog_count"]
    return (
        (cgpa is not None and cgpa < CGPA_MIN)
        or (backlog_count is not None and backlog_count > BACKLOG_MAX)
        or (cgpa is not None and backlog_count is not None)
    )


# ============================================================
# 4. EXTRACTION DES FAITS
# ============================================================

def extraire_faits(profil):
    """
    Transforme les donnees d'un profil en faits logiques.

    Exemple :
    cgpa >= 6.0 devient cgpa_ok
    """

    faits = set()

    # Conditions d'eligibilite
    if profil["cgpa"] is not None and profil["cgpa"] >= CGPA_MIN:
        faits.add("cgpa_ok")

    if (
        profil["backlog_count"] is not None
        and profil["backlog_count"] <= BACKLOG_MAX
    ):
        faits.add("backlog_ok")

    # Competences
    if (
        profil["programming_level"] is not None
        and profil["programming_level"] >= NIVEAU_MIN
    ):
        faits.add("prog_ok")

    if (
        profil["data_analysis_level"] is not None
        and profil["data_analysis_level"] >= NIVEAU_MIN
    ):
        faits.add("data_ok")

    if (
        profil["domain_knowledge_level"] is not None
        and profil["domain_knowledge_level"] >= NIVEAU_MIN
    ):
        faits.add("domaine_ok")

    if (
        profil["problem_solving_level"] is not None
        and profil["problem_solving_level"] >= NIVEAU_MIN
    ):
        faits.add("pb_ok")

    # Interets
    if profil["interest_AI"] == 1:
        faits.add("interet_IA")

    if profil["interest_software"] == 1:
        faits.add("interet_GL")

    if profil["interest_cybersecurity"] == 1:
        faits.add("interet_CYBER")

    return faits


# ============================================================
# 5. MOTEUR D'INFERENCE : CHAINAGE AVANT
# ============================================================

def chainage_avant(faits_initiaux):
    """
    Applique les regles en utilisant le chainage avant.

    On part des faits initiaux et on ajoute les conclusions
    des regles dont toutes les conditions sont satisfaites.

    Le processus continue jusqu'a ce qu'aucun nouveau fait
    ne puisse etre deduit.
    """

    faits = set(faits_initiaux)

    # Memorisation des justifications
    justifications = {}

    nouveau = True

    while nouveau:
        nouveau = False

        for nom_regle, conditions, conclusion in REGLES:

            # Verification de toutes les conditions (ET)
            if conditions.issubset(faits):

                # Eviter d'ajouter deux fois la meme conclusion
                if conclusion not in faits:

                    faits.add(conclusion)

                    justifications[conclusion] = (
                        nom_regle,
                        sorted(conditions)
                    )

                    nouveau = True

    return faits, justifications


# ============================================================
# 6. RAISONNEMENT SUR UN PROFIL
# ============================================================

def raisonner(profil):
    """
    Applique le raisonnement classique sur un profil.
    Retourne les faits, l'eligibilite, les specialites
    accessibles, les recommandations et les justifications.
    """

    faits_initiaux = extraire_faits(profil)

    faits_finaux, justifications = chainage_avant(
        faits_initiaux
    )

    # Extraction des specialites accessibles
    accessibles = sorted(
        fait.replace("accessible_", "")
        for fait in faits_finaux
        if fait.startswith("accessible_")
    )

    # Extraction des specialites recommandees
    recommandees = sorted(
        fait.replace("recommande_", "")
        for fait in faits_finaux
        if fait.startswith("recommande_")
    )

    return {
        "id": profil["profile_id"],
        "faits": sorted(faits_initiaux),
        "faits_finaux": sorted(faits_finaux),
        "eligible": "eligible" in faits_finaux,
        "eligibilite_determinable": eligibilite_determinable(profil),
        "accessibles": accessibles,
        "recommandees": recommandees,
        "justifications": justifications
    }


# ============================================================
# 7. CHARGEMENT DU DATASET CSV
# ============================================================

def charger_profils(chemin=CHEMIN_CSV):
    """
    Charge les profils depuis le fichier CSV.
    Verifie les colonnes et convertit les types de donnees.
    """

    profils = []

    chemin = Path(chemin)

    if not chemin.exists():
        raise FileNotFoundError(
            f"Fichier CSV introuvable : {chemin}\n"
            "Verifiez le dossier data et le nom du fichier."
        )

    with open(
        chemin,
        mode="r",
        newline="",
        encoding="utf-8-sig"
    ) as fichier:

        lecteur = csv.DictReader(fichier)

        if lecteur.fieldnames is None:
            raise ValueError("Le fichier CSV est vide.")

        colonnes_manquantes = (
            COLONNES_REQUISES - set(lecteur.fieldnames)
        )

        if colonnes_manquantes:
            raise ValueError(
                "Colonnes manquantes dans le CSV : "
                + ", ".join(sorted(colonnes_manquantes))
            )

        for numero_ligne, ligne in enumerate(
            lecteur, start=2
        ):

            try:
                for colonne in COLONNES_REELLES:
                    valeur = (ligne[colonne] or "").strip()
                    ligne[colonne] = (
                        float(valeur) if valeur else None
                    )

                for colonne in COLONNES_ENTIERES:
                    valeur = (ligne[colonne] or "").strip()
                    if not valeur:
                        ligne[colonne] = None
                        continue

                    nombre = float(valeur)
                    if not math.isfinite(nombre) or not nombre.is_integer():
                        raise ValueError(
                            f"{colonne} doit etre un entier."
                        )
                    ligne[colonne] = int(nombre)

                if ligne["profile_id"] is None:
                    raise ValueError("profile_id ne peut pas etre vide.")
                if ligne["access_eligible"] is None:
                    raise ValueError(
                        "access_eligible ne peut pas etre vide."
                    )

                # Verification des valeurs binaires
                for colonne in (
                    "interest_AI",
                    "interest_software",
                    "interest_cybersecurity",
                    "access_eligible"
                ):
                    if (
                        ligne[colonne] is not None
                        and ligne[colonne] not in (0, 1)
                    ):
                        raise ValueError(
                            f"{colonne} doit etre egal a 0 ou 1."
                        )

                # Verification des valeurs numeriques
                for colonne in COLONNES_REELLES:
                    valeur = ligne[colonne]
                    if valeur is not None and (
                        not math.isfinite(valeur)
                        or not 0 <= valeur <= 100
                    ):
                        raise ValueError(
                            f"{colonne} doit etre entre 0 et 100."
                        )

                if ligne["cgpa"] is not None and (
                    ligne["cgpa"] < 0 or ligne["cgpa"] > 10
                ):
                    raise ValueError(
                        "CGPA doit etre entre 0 et 10."
                    )

                if (
                    ligne["backlog_count"] is not None
                    and ligne["backlog_count"] < 0
                ):
                    raise ValueError(
                        "backlog_count ne peut pas etre negatif."
                    )

                profils.append(ligne)

            except (ValueError, TypeError, KeyError) as erreur:
                raise ValueError(
                    f"Erreur a la ligne {numero_ligne} : {erreur}"
                ) from erreur

    if not profils:
        raise ValueError("Aucun profil valide dans le CSV.")

    return profils


# ============================================================
# 8. AFFICHAGE DES RESULTATS
# ============================================================

def afficher(resultat):
    """
    Affiche le raisonnement et les conclusions d'un profil.
    """

    print("\n" + "=" * 65)

    print(f"PROFIL : {resultat['id']}")

    print("=" * 65)

    print("\nFaits initiaux :")

    for fait in resultat["faits"]:
        print(f"  + {fait}")

    print("\nConclusion sur l'eligibilite :")

    if resultat["eligible"]:
        conclusion_eligibilite = "Eligible"
    elif resultat["eligibilite_determinable"]:
        conclusion_eligibilite = "Non eligible"
    else:
        conclusion_eligibilite = "Indeterminee (donnees manquantes)"
    print(f"  {conclusion_eligibilite}")

    print("\nSpecialites accessibles :")

    if resultat["accessibles"]:
        for specialite in resultat["accessibles"]:
            print(f"  - {specialite}")
    else:
        print("  Aucune specialite accessible.")

    print("\nSpecialites recommandees :")

    if resultat["recommandees"]:
        for specialite in resultat["recommandees"]:
            print(f"  - {specialite}")
    else:
        print("  Aucune recommandation.")

    print("\nJustification des conclusions :")

    if resultat["justifications"]:

        for conclusion, (regle, conditions) in (
            resultat["justifications"].items()
        ):

            conditions_str = " ET ".join(conditions)

            print(
                f"  {conclusion} <- {regle} : "
                f"{conditions_str}"
            )

    else:
        print("  Aucune nouvelle conclusion deduite.")


# ============================================================
# 9. EVALUATION DU SYSTEME SUR LES 150 PROFILS
# ============================================================

def evaluer_systeme(profils):
    """
    Applique le raisonnement a tous les profils
    et compare l'eligibilite avec access_eligible.
    """

    resultats = [raisonner(p) for p in profils]

    nb_eligibles = sum(
        resultat["eligible"] for resultat in resultats
    )

    nb_non_eligibles = sum(
        r["eligibilite_determinable"] and not r["eligible"]
        for r in resultats
    )
    nb_indetermines = sum(
        not r["eligibilite_determinable"] for r in resultats
    )

    nb_ia = sum(
        "IA" in r["accessibles"] for r in resultats
    )

    nb_gl = sum(
        "GL" in r["accessibles"] for r in resultats
    )

    nb_cyber = sum(
        "CYBER" in r["accessibles"] for r in resultats
    )

    rec_ia = sum(
        "IA" in r["recommandees"] for r in resultats
    )

    rec_gl = sum(
        "GL" in r["recommandees"] for r in resultats
    )

    rec_cyber = sum(
        "CYBER" in r["recommandees"] for r in resultats
    )

    # Comparaison avec la colonne de reference
    ecarts = []
    profils_comparables = 0
    profils_incomplets = 0

    for profil, resultat in zip(profils, resultats):

        if (
            not resultat["eligibilite_determinable"]
        ):
            profils_incomplets += 1
            continue

        profils_comparables += 1
        reference = bool(profil["access_eligible"])

        if resultat["eligible"] != reference:
            ecarts.append(profil["profile_id"])

    print("\n")
    print("=" * 65)
    print("       EVALUATION DU SYSTEME DE LOGIQUE CLASSIQUE")
    print("=" * 65)

    print(f"\nNombre total de profils : {len(profils)}")

    print("\n--- ELIGIBILITE ---")

    print(f"Eligibles       : {nb_eligibles}")
    print(f"Non eligibles   : {nb_non_eligibles}")
    print(f"Indetermines    : {nb_indetermines}")

    print("\n--- SPECIALITES ACCESSIBLES ---")

    print(f"Intelligence Artificielle : {nb_ia}")
    print(f"Genie Logiciel            : {nb_gl}")
    print(f"Cybersecurite             : {nb_cyber}")

    print("\n--- SPECIALITES RECOMMANDEES ---")

    print(f"IA      : {rec_ia}")
    print(f"GL      : {rec_gl}")
    print(f"CYBER   : {rec_cyber}")

    print("\n--- VERIFICATION ---")

    print(f"Ecarts avec access_eligible : {len(ecarts)}")
    print(f"Profils compares             : {profils_comparables}")
    print(f"Profils non evaluables       : {profils_incomplets}")

    if ecarts:
        print("Profils avec ecarts :", ecarts)
    else:
        print("Tous les profils comparables correspondent a la reference.")

    print("=" * 65)

    return resultats


# ============================================================
# 10. TESTS UNITAIRES
# ============================================================

def tester_systeme():
    """
    Tests des conditions limites et du moteur d'inference.
    """

    print("\nDEBUT DES TESTS UNITAIRES")
    print("-" * 45)

    # Test 1 : valeurs exactement aux seuils
    profil = {
        "profile_id": 1,
        "cgpa": 6.0,
        "backlog_count": 2,
        "programming_level": 65,
        "data_analysis_level": 65,
        "domain_knowledge_level": 65,
        "problem_solving_level": 65,
        "interest_AI": 1,
        "interest_software": 1,
        "interest_cybersecurity": 1
    }

    resultat = raisonner(profil)

    assert resultat["eligible"] is True
    print("[OK] Test 1 : valeurs exactement aux seuils")

    # Test 2 : etudiant non eligible
    profil["cgpa"] = 5.0

    resultat = raisonner(profil)

    assert resultat["eligible"] is False
    assert resultat["accessibles"] == []
    assert resultat["recommandees"] == []

    print("[OK] Test 2 : etudiant non eligible")

    # Test 3 : eligible mais aucune competence suffisante
    profil["cgpa"] = 7.0
    profil["programming_level"] = 40
    profil["data_analysis_level"] = 40
    profil["domain_knowledge_level"] = 40
    profil["problem_solving_level"] = 40

    resultat = raisonner(profil)

    assert resultat["eligible"] is True
    assert resultat["accessibles"] == []

    print("[OK] Test 3 : eligible sans competence suffisante")

    # Test 4 : accessible mais sans interet
    profil["programming_level"] = 80
    profil["data_analysis_level"] = 80
    profil["interest_AI"] = 0
    profil["interest_software"] = 0
    profil["interest_cybersecurity"] = 0

    resultat = raisonner(profil)

    assert "IA" in resultat["accessibles"]
    assert "IA" not in resultat["recommandees"]

    print("[OK] Test 4 : accessible sans interet")

    # Test 5 : recommandation avec conditions satisfaites
    profil["interest_AI"] = 1

    resultat = raisonner(profil)

    assert "IA" in resultat["recommandees"]

    print("[OK] Test 5 : recommandation IA")

    profil_incomplet = {
        "profile_id": 2,
        "cgpa": 7.0,
        "backlog_count": None,
        "programming_level": None,
        "data_analysis_level": 80,
        "domain_knowledge_level": 80,
        "problem_solving_level": 80,
        "interest_AI": None,
        "interest_software": 0,
        "interest_cybersecurity": 0,
    }
    resultat = raisonner(profil_incomplet)
    assert resultat["eligible"] is False
    assert resultat["eligibilite_determinable"] is False
    assert "eligible" not in resultat["faits_finaux"]
    print("[OK] Test 6 : donnees manquantes traitees comme inconnues")

    print("-" * 45)
    print("Tous les tests sont reussis !")


# ============================================================
# 11. PROGRAMME PRINCIPAL
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Systeme de raisonnement en logique classique"
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Afficher les resultats de tous les profils."
    )

    parser.add_argument(
        "--profile",
        type=int,
        help="Afficher le raisonnement d'un profil par son ID."
    )

    parser.add_argument(
        "--test",
        action="store_true",
        help="Executer les tests unitaires."
    )

    args = parser.parse_args()

    try:

        # Execution des tests independants
        if args.test:
            tester_systeme()
            return

        # Chargement du dataset
        profils = charger_profils()

        print(f"\n{len(profils)} profils charges avec succes.")

        # Traitement et evaluation de tous les profils
        resultats = evaluer_systeme(profils)

        # Affichage de tous les profils si demande
        if args.all:

            for resultat in resultats:
                afficher(resultat)

        # Affichage d'un profil particulier
        if args.profile is not None:

            profil_trouve = next(
                (
                    r for r in resultats
                    if r["id"] == args.profile
                ),
                None
            )

            if profil_trouve is None:
                print(
                    f"\nProfil {args.profile} introuvable."
                )
            else:
                afficher(profil_trouve)

        # Par defaut, afficher les 10 premiers profils
        if not args.all and args.profile is None:

            print("\nAffichage des 10 premiers profils :")

            for resultat in resultats[:10]:
                afficher(resultat)

    except (FileNotFoundError, ValueError, OSError) as erreur:

        print(f"\nERREUR : {erreur}", file=sys.stderr)

        sys.exit(1)


if __name__ == "__main__":
    main()
