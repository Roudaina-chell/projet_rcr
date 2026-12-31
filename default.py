"""default.py : point d'entrée du raisonnement par défaut.

Lancer : python default.py   (options : --row N, --resume, --liste, --detail, --catalogue)

Le code est dans moteur_defaut/ :
    presentation.py Affichage organisé.
    tableaux.py    Un tableau par étudiant et tableau final.
    base.py        Types de base : valeurs logiques, statuts, causes, erreurs.
    faits.py       Base de faits : observations, domaines, contradictions.
    conditions.py  Conditions évaluées par les règles.
    modeles.py     Modèles de règle et d'alerte.
    regles.py      LES RÈGLES : c'est le fichier à modifier pour changer le raisonnement.
    moteur.py      Moteur : validation, dépendances, évaluation.
    dossier.py     Dossier d'un étudiant : révision, historique, explications.
    compat.py      Compatibilité avec la version 1.
    chargement.py  Chargement du dataset.
    affichage.py   Affichage détaillé des résultats et résumé.
"""
from __future__ import annotations

import sys
from typing import Optional, Sequence

from moteur_defaut import presentation, tableaux
from moteur_defaut.base import *  # noqa: F401,F403
from moteur_defaut.faits import *  # noqa: F401,F403
from moteur_defaut.conditions import *  # noqa: F401,F403
from moteur_defaut.modeles import *  # noqa: F401,F403
from moteur_defaut.regles import *  # noqa: F401,F403
from moteur_defaut.moteur import *  # noqa: F401,F403
from moteur_defaut.dossier import *  # noqa: F401,F403
from moteur_defaut.compat import *  # noqa: F401,F403
from moteur_defaut.chargement import *  # noqa: F401,F403
from moteur_defaut.affichage import *  # noqa: F401,F403


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    moteur = moteur_par_defaut()
    if "--catalogue" in argv:
        print(moteur.catalogue())
        return 0
    profils = charger_dataset()
    if "--row" in argv:
        i = argv.index("--row") + 1
        if i >= len(argv) or not argv[i].isdigit() or not 1 <= int(argv[i]) <= len(profils):
            print(f"Usage : python default.py --row N   (N entre 1 et {len(profils)})")
            return 1
        n = int(argv[i])
        tableaux.etudiant(moteur.ouvrir(profils[n - 1]), n)
    elif "--liste" in argv:
        presentation.liste(moteur, profils)
    elif "--detail" in argv:
        afficher_resume_final(afficher_resultats_detailles(moteur, profils))
    elif "--resume" in argv:
        presentation.regles(moteur)
        presentation.exemples(moteur, profils)
        presentation.revision(moteur)
        presentation.resume(moteur, profils)
    else:
        tableaux.tout(moteur, profils)
    return 0


if __name__ == "__main__":
    sys.exit(main())
