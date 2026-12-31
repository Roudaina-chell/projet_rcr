"""Compatibilité avec la version 1."""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, Tuple

from .base import Cause
from .regles import ALERTES_V2, INCOMPATIBILITES_V2, REGLES_V2
from .moteur import MoteurDefaut
from .dossier import Dossier


# ======================================================================
# H. COUCHE DE COMPATIBILITÉ v1  (même contrat que defaut.py)
# ======================================================================
_MOTEUR: Optional[MoteurDefaut] = None


def moteur_par_defaut() -> MoteurDefaut:
    """Moteur v2 avec le jeu de règles REGLES_V2 (créé une seule fois)."""
    global _MOTEUR
    if _MOTEUR is None:
        _MOTEUR = MoteurDefaut(REGLES_V2, ALERTES_V2, INCOMPATIBILITES_V2)
    return _MOTEUR


def _vue_v1(dossier: Dossier) -> Dict[str, Any]:
    """Vue au format v1 : {conclusions, bloquees, retirees, trace}.
    Différences assumées avec v1 : "bloquees" ne contient plus les dépendances absentes
    (elles sont NOT_DERIVED) ; la trace indique le statut ; les nouvelles conclusions
    apparaissent ; la conclusion technique "accessible" est masquée."""
    res = dossier.resultat
    conclusions, bloquees, trace = [], [], []
    for r in dossier.moteur.regles:
        c = res.conclusions[r.conclusion]
        if c.est_derivee:
            if not r.interne:
                conclusions.append(r.conclusion)
            note = f" (hypothèses : {'; '.join(c.hypotheses)})" if c.hypotheses else ""
            trace.append(f"{r.id} ✔ {r.conclusion} [{c.statut.value}]{note}")
        elif c.cause in (Cause.EXCEPTION_VRAIE, Cause.SUPPLANTEE) and not r.interne:
            bloquees.append((r.id, r.conclusion, c.raisons[0]))
            trace.append(f"{r.id} ⛔ {r.conclusion} [{c.statut.value}] : {c.raisons[0]}")
    return {"conclusions": conclusions, "bloquees": bloquees, "retirees": [], "trace": trace}


def raisonner(profil: Dict[str, Any], avant: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Compatible avec defaut.raisonner() : {"conclusions", "bloquees", "retirees", "trace"}.
    `retirees` = conclusions présentes dans `avant` (résultat précédent) et absentes maintenant."""
    vue = _vue_v1(moteur_par_defaut().ouvrir(profil))
    if avant is not None:
        vue["retirees"] = [c for c in avant["conclusions"] if c not in vue["conclusions"]]
    return vue


def ajouter_fait(profil: Dict[str, Any], champ: str, valeur: Any) -> Dict[str, Any]:
    """Copie du profil avec un fait de plus (l'original reste intact)."""
    nouveau = dict(profil)
    nouveau[champ] = valeur
    return nouveau


def masquer(profil: Dict[str, Any], champs: Iterable[str]) -> Dict[str, Any]:
    """Simule une information manquante : les champs deviennent None."""
    return {**profil, **{c: None for c in champs}}


def reviser(profil: Dict[str, Any], champ: str, valeur: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Compatible avec defaut.reviser() : (avant, après) au format v1.
    Utilise la vraie révision du moteur (WITHDRAWN, cascade, historique)."""
    dossier = moteur_par_defaut().ouvrir(profil)
    avant = _vue_v1(dossier)
    dossier.modifier_fait(champ, valeur)
    apres = _vue_v1(dossier)
    interne = {r.conclusion for r in dossier.moteur.regles if r.interne}
    apres["retirees"] = [n for n in dossier.retirees_derniere_revision if n not in interne]
    return avant, apres
