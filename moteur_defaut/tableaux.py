"""Un tableau par étudiant, puis un tableau final. Aucune règle ici : lecture des résultats du moteur."""
from __future__ import annotations

import textwrap

from .base import Statut

RECOS = (("recommande_IA", "IA"), ("recommande_GL", "GL"), ("recommande_Cyber", "Cyber"))
TEXTES = {
    "ACC": "CGPA >= 6 et matières non validées <= 2",
    "D1": "Résolution >= 70 ou programmation >= 70, sauf si programmation < 50",
    "D2": "Intérêt IA, sauf si analyse de données < 50",
    "D3": "CGPA >= 8, sauf s'il reste une matière non validée",
    "D4": "Domaine >= 70, sauf autre intérêt (IA/logiciel) sans intérêt cyber",
    "D5": "Bon programmeur et motivé data",
    "D6": "Analyse de données >= 70",
    "D7": "Bon programmeur et bon analyste",
    "D8": "Intérêt cybersécurité",
    "D9": "Motivé data et bon analyste",
    "DG": "Accessible, intérêt logiciel et bon programmeur",
    "DI": "Accessible, intérêt IA et motivé data",
    "DC": "Accessible, apte cyber et motivé cyber",
}


def tableau(entetes, lignes, largeurs):
    """Tableau à bordures ; le texte trop long passe à la ligne dans sa case."""
    def trait(g, m, d):
        print(g + m.join("─" * (w + 2) for w in largeurs) + d)

    def rangee(cases):
        cols = [textwrap.wrap(str(c), w) or [""] for c, w in zip(cases, largeurs)]
        for i in range(max(len(c) for c in cols)):
            print("│" + "│".join(f" {(c[i] if i < len(c) else ''):<{w}} " for c, w in zip(cols, largeurs)) + "│")

    trait("┌", "┬", "┐")
    rangee(entetes)
    trait("├", "┼", "┤")
    for ligne in lignes:
        rangee(ligne)
    trait("└", "┴", "┘")


def _reco(dossier, nom):
    return {Statut.CONFIRMED: "OUI", Statut.PROVISIONAL: "OUI (prov.)"}.get(dossier.statut(nom), "non")


def _val(dossier, champ):
    v = dossier.base.resolution(champ).valeur
    return "?" if v is None else f"{v:g}"


def etudiant(dossier, n):
    print(f"\n\n{'=' * 22}  ÉTUDIANT N° {n}  {'=' * 22}")
    tableau(("CGPA", "Mat. NV", "Prog.", "Résol.", "Data", "Domaine", "IA", "Logiciel", "Cyber"),
            [[_val(dossier, c) for c in ("cgpa", "backlog_count", "programming_level", "problem_solving_level",
                                         "data_analysis_level", "domain_knowledge_level", "interest_AI",
                                         "interest_software", "interest_cybersecurity")]],
            (4, 7, 5, 6, 5, 7, 2, 8, 5))
    lignes = []
    for r in dossier.moteur.regles:
        c = dossier.conclusion(r.conclusion)
        if c.est_derivee:
            lignes.append((r.id, TEXTES[r.id], r.conclusion + (" (provisoire)" if c.statut is Statut.PROVISIONAL else "")))
        elif c.statut is Statut.BLOCKED:
            lignes.append((r.id, TEXTES[r.id], f"{r.conclusion} : BLOQUÉE"))
    print("Règles utilisées :")
    tableau(("Règle", "Condition", "Résultat"), lignes or [("-", "Aucune règle applicable", "-")], (5, 38, 28))
    print("Décision : " + "   ".join(f"{lib} = {_reco(dossier, nom)}" for nom, lib in RECOS))


def tout(moteur, profils):
    finales, totaux = [], {nom: 0 for nom, _ in RECOS}
    for p in profils:
        d = moteur.ouvrir(p)
        etudiant(d, p["row_id"])
        acces = {"TRUE": "oui", "FALSE": "non"}.get(d.conclusion("accessible").tri.value, "?")
        finales.append([p["row_id"], acces] + [_reco(d, nom) for nom, _ in RECOS])
        for nom, _ in RECOS:
            totaux[nom] += d.conclusion(nom).est_derivee
    print(f"\n\n{'=' * 22}  TABLEAU FINAL  {'=' * 22}")
    tableau(("N°", "Accès", "IA", "GL", "Cyber"), finales, (5, 5, 11, 11, 11))
    tableau(("Étudiants", "IA", "GL", "Cyber", "Sans recommandation"),
            [[len(finales)] + [totaux[n] for n, _ in RECOS]
             + [sum(all(x == "non" for x in f[2:]) for f in finales)]], (9, 5, 5, 5, 19))
    print("Légende : ? = information inconnue ; prov. = provisoire ; Mat. NV = matières non validées")
