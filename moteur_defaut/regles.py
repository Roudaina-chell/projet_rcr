"""LES RÈGLES : c'est le fichier à modifier pour changer le raisonnement."""
from __future__ import annotations

from typing import Any, Tuple

from config import BACKLOG_MAX, BON, CGPA_ACCES, CGPA_BON, FAIBLE

from .base import Tri
from .conditions import Cmp, Et, Inconnu, Ou, TriConclu
from .modeles import Alerte, Regle


# ======================================================================
# E. JEU DE RÈGLES V2
# ======================================================================
def _cmp(champ: str, op: str, seuil: Any) -> Cmp:
    return Cmp(champ, op, seuil)


# Les priorités n'ont d'effet que sur l'ordre d'affichage et sur le garde-fou
# de `supplante` : 100 = barrière d'accès, 90 = faits stricts, 50 = règles par
# défaut de base, 10 = conclusions de plus haut niveau.
REGLES_V2: Tuple[Regle, ...] = (
    Regle("ACC", "accessible", "stricte", priorite=100, interne=True,
          prerequis=Et(_cmp("cgpa", ">=", CGPA_ACCES), _cmp("backlog_count", "<=", BACKLOG_MAX)),
          description=f"cgpa >= {CGPA_ACCES} ET backlog_count <= {BACKLOG_MAX} -> accessible",
          justification="Règle d'accès du dataset (access_eligible), identique à R0 du classique. "
                        "Si cgpa ou backlog_count est inconnu, l'accès est UNKNOWN : aucune "
                        "recommandation n'est produite (choix conservateur validé)."),
    Regle("D1", "bon_programmeur", "defaut", priorite=50,
          prerequis=Ou(_cmp("problem_solving_level", ">=", BON), _cmp("programming_level", ">=", BON)),
          exceptions=(_cmp("programming_level", "<", FAIBLE),),
          description=f"(problem_solving >= {BON} OU programming >= {BON}) : ¬(programming < {FAIBLE}) / bon_programmeur",
          justification="Une bonne résolution de problèmes ou un bon niveau de programmation laisse "
                        "présumer un bon programmeur, sauf si la programmation connue est faible."),
    Regle("D2", "motive_data", "defaut", priorite=50,
          prerequis=_cmp("interest_AI", "==", 1),
          exceptions=(_cmp("data_analysis_level", "<", FAIBLE),),
          description=f"interest_AI = 1 : ¬(data_analysis < {FAIBLE}) / motive_data",
          justification="Un intérêt déclaré pour l'IA laisse présumer une motivation pour les "
                        "données, sauf si l'analyse de données connue est faible."),
    Regle("D3", "dossier_solide", "defaut", priorite=50,
          prerequis=_cmp("cgpa", ">=", CGPA_BON),
          exceptions=(_cmp("backlog_count", ">=", 1),),
          description=f"cgpa >= {CGPA_BON} : ¬(backlog >= 1) / dossier_solide",
          justification="Un CGPA élevé indique un dossier solide, sauf s'il reste des matières "
                        "non validées."),
    Regle("D4", "apte_cyber", "defaut", priorite=50,
          prerequis=_cmp("domain_knowledge_level", ">=", BON),
          exceptions=(Et(Ou(_cmp("interest_AI", "==", 1), _cmp("interest_software", "==", 1)),
                         _cmp("interest_cybersecurity", "!=", 1)),),
          description=f"domain_knowledge >= {BON} : ¬((interest_AI = 1 OU interest_software = 1) ET interest_cybersecurity != 1) / apte_cyber",
          justification="Un bon niveau de domaine prédispose à la cybersécurité, sauf si l'étudiant "
                        "a déclaré un autre intérêt (IA ou logiciel) sans intérêt Cyber."),
    Regle("D6", "bon_analyste", "stricte", priorite=90,
          prerequis=_cmp("data_analysis_level", ">=", BON),
          description=f"data_analysis >= {BON} -> bon_analyste",
          justification="Fait dérivé strict (même seuil BON que le fait bon_data du classique). "
                        "Ce n'est pas un défaut : aucune exception n'est définissable sans "
                        "colonne supplémentaire."),
    Regle("D8", "motive_cyber", "stricte", priorite=90,
          prerequis=_cmp("interest_cybersecurity", "==", 1),
          description="interest_cybersecurity = 1 -> motive_cyber",
          note_prerequis_faux="La valeur 0 signifie « aucun intérêt Cyber déclaré » : ce n'est ni "
                              "un désintérêt établi ni une information manquante (le dataset n'a "
                              "pas d'encodage « inconnu »). motive_cyber est donc seulement non établie.",
          justification="Intérêt Cyber explicitement établi. Dans le dataset, interest_cybersecurity = 1 "
                        "correspond uniquement aux carrières Network Engineer et System Administrator."),
    Regle("DG", "recommande_GL", "stricte", priorite=10,
          prerequis=_cmp("interest_software", "==", 1),
          dependances=("accessible", "bon_programmeur"),
          description="accessible ET interest_software = 1 ET bon_programmeur -> recommande_GL",
          justification="Recommandation Génie Logiciel : intérêt logiciel déclaré, accès possible, "
                        "et bon niveau de programmation (D1). Le statut hérite de celui de D1."),
    Regle("DI", "recommande_IA", "stricte", priorite=10,
          prerequis=_cmp("interest_AI", "==", 1),
          dependances=("accessible", "motive_data"),
          description="accessible ET interest_AI = 1 ET motive_data -> recommande_IA",
          justification="Recommandation IA : intérêt IA déclaré, accès possible, motivation data (D2). "
                        "Le statut hérite de celui de D2."),
    Regle("DC", "recommande_Cyber", "stricte", priorite=10,
          dependances=("accessible", "apte_cyber", "motive_cyber"),
          description="accessible ET apte_cyber ET motive_cyber -> recommande_Cyber",
          justification="Correction métier v2 : une recommandation Cyber exige un intérêt Cyber "
                        "explicitement établi (D8) en plus de l'aptitude (D4). Le statut hérite de D4."),
    Regle("D5", "profil_polyvalent", "stricte", priorite=10,
          dependances=("bon_programmeur", "motive_data"),
          description="bon_programmeur ET motive_data -> profil_polyvalent",
          justification="Étiquette descriptive : programmation et motivation data réunies. Ne recoupe "
                        "ni DG ni DI. Sans effet sur les recommandations ; hérite des statuts de D1 et D2."),
    Regle("D7", "profil_technique", "stricte", priorite=10,
          dependances=("bon_programmeur", "bon_analyste"),
          description="bon_programmeur ET bon_analyste -> profil_technique",
          justification="Étiquette descriptive : programmation et analyse de données solides (niveau >= BON). "
                        "Se distingue de D5 (qui exige un intérêt IA, pas un niveau d'analyse)."),
    Regle("D9", "profil_IA_renforce", "stricte", priorite=10,
          dependances=("motive_data", "bon_analyste"),
          description="motive_data ET bon_analyste -> profil_IA_renforce",
          justification="Niveau de confiance supplémentaire pour l'IA : motivation (D2) ET niveau d'analyse "
                        "établi (D6). Descriptif : n'est pas une recommandation (n'exige pas l'accès)."),
)

#: D10 est une ALERTE de qualité de données, pas une règle par défaut.
ALERTES_V2: Tuple[Alerte, ...] = (
    Alerte("D10", "dossier_a_verifier",
           Et(_cmp("cgpa", ">=", CGPA_BON), Inconnu("backlog_count")),
           f"cgpa >= {CGPA_BON} mais backlog_count inconnu : dossier_solide ne repose que sur une "
           "hypothèse non vérifiée."),
    Alerte("A-ACCES", "acces_indetermine", TriConclu("accessible", Tri.UNKNOWN),
           "accès indéterminé (cgpa ou backlog_count inconnu) : aucune recommandation ne peut être produite."),
)

#: Aucune paire de conclusions incompatibles : deux recommandations différentes
#: ne sont pas contradictoires (un étudiant peut être recommandé pour plusieurs spécialités).
INCOMPATIBILITES_V2: Tuple[Tuple[str, str], ...] = ()
