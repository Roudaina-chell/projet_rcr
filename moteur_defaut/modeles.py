"""Modèles de règle et d'alerte."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Set, Tuple

from .base import ErreurRegle
from .conditions import Condition, Et


# ======================================================================
# D. RÈGLES ET ALERTES (modèles)
# ======================================================================
@dataclass(frozen=True)
class Regle:
    """Règle du moteur.

    type "defaut"  : peut avoir des exceptions ; peut être PROVISIONAL sous hypothèse.
    type "stricte" : fait dérivé sans exception (ex. bon_analyste). Reste CONFIRMED
                     si toutes ses entrées le sont, et hérite du statut PROVISIONAL de
                     ses dépendances.
    exceptions     : la règle est bloquée si AU MOINS UNE exception est TRUE
                     (chaque exception peut elle-même combiner Et / Ou).
    dependances    : conclusions (d'autres règles) qui doivent être dérivées.
    supplante      : ids de règles que celle-ci supplante explicitement. La règle
                     supplantée est bloquée quand celle-ci est dérivée. Exige une
                     priorité strictement supérieure (garde-fou : la priorité seule
                     ne résout aucun conflit).
    interne        : conclusion technique, masquée dans la vue de compatibilité v1.
    """
    id: str
    conclusion: str
    type: str = "defaut"
    prerequis: Condition = field(default_factory=Et)
    exceptions: Tuple[Condition, ...] = ()
    dependances: Tuple[str, ...] = ()
    priorite: int = 0
    supplante: Tuple[str, ...] = ()
    description: str = ""
    justification: str = ""
    note_prerequis_faux: str = ""
    interne: bool = False

    def __post_init__(self):
        if self.type not in ("defaut", "stricte"):
            raise ErreurRegle(f"{self.id} : type inconnu {self.type!r}")
        if self.type == "stricte" and self.exceptions:
            raise ErreurRegle(f"{self.id} : une règle stricte ne peut pas avoir d'exception")

    def champs(self) -> Set[str]:
        out = set(self.prerequis.champs())
        for e in self.exceptions:
            out |= e.champs()
        return out


@dataclass(frozen=True)
class Alerte:
    """Alerte de qualité des données. Ce N'EST PAS une règle de raisonnement :
    elle ne produit aucune conclusion et n'influence aucune dérivation."""
    id: str
    code: str
    condition: Condition
    message: str


@dataclass
class AlerteEmise:
    id: str
    code: str
    message: str
    faits: Dict[str, Any] = field(default_factory=dict)
