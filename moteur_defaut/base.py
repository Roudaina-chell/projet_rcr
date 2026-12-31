"""Types de base : valeurs logiques, statuts, causes, erreurs."""
from __future__ import annotations

from enum import Enum
from typing import Iterable


# ======================================================================
# A. TYPES DE BASE
# ======================================================================
class Tri(Enum):
    """Valeur d'une condition ou d'un fait booléen."""
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"


class Statut(Enum):
    """Statut d'une conclusion (voir la docstring du module)."""
    CONFIRMED = "CONFIRMED"
    PROVISIONAL = "PROVISIONAL"
    BLOCKED = "BLOCKED"
    WITHDRAWN = "WITHDRAWN"
    NOT_DERIVED = "NOT_DERIVED"

    @property
    def est_derivee(self) -> bool:
        return self in (Statut.CONFIRMED, Statut.PROVISIONAL)


class EtatFait(Enum):
    """État de connaissance d'un champ de données."""
    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"


class Cause:
    """Cause (constantes) pour laquelle une conclusion est dérivée ou non."""
    DERIVEE = "derivee"
    EXCEPTION_VRAIE = "exception_vraie"
    EXCEPTION_CONFLIT = "exception_conflit"
    SUPPLANTEE = "supplantee"
    PREREQUIS_FAUX = "prerequis_faux"
    PREREQUIS_INCONNU = "prerequis_inconnu"
    PREREQUIS_CONFLIT = "prerequis_conflit"
    DEPENDANCE_ABSENTE = "dependance_absente"
    DEPENDANCE_INCONNUE = "dependance_inconnue"
    DEPENDANCE_CONFLIT = "dependance_conflit"
    CONFLIT_CONCLUSIONS = "conflit_conclusions"


_TRI_DE_CAUSE = {
    Cause.DERIVEE: Tri.TRUE,
    Cause.EXCEPTION_VRAIE: Tri.FALSE, Cause.SUPPLANTEE: Tri.FALSE,
    Cause.PREREQUIS_FAUX: Tri.FALSE, Cause.DEPENDANCE_ABSENTE: Tri.FALSE,
    Cause.PREREQUIS_INCONNU: Tri.UNKNOWN, Cause.DEPENDANCE_INCONNUE: Tri.UNKNOWN,
    Cause.PREREQUIS_CONFLIT: Tri.CONFLICT, Cause.DEPENDANCE_CONFLIT: Tri.CONFLICT,
    Cause.EXCEPTION_CONFLIT: Tri.CONFLICT, Cause.CONFLIT_CONCLUSIONS: Tri.CONFLICT,
}


class ErreurRegle(ValueError):
    """Jeu de règles invalide (doublon, référence inconnue, règle incohérente...)."""


class ErreurCycle(ErreurRegle):
    """Dépendances circulaires entre règles."""


def et_tri(valeurs: Iterable[Tri]) -> Tri:
    """ET à trois valeurs (+ CONFLICT). Dominance : FALSE > CONFLICT > UNKNOWN > TRUE."""
    vs = list(valeurs)
    for dominant in (Tri.FALSE, Tri.CONFLICT, Tri.UNKNOWN):
        if dominant in vs:
            return dominant
    return Tri.TRUE


def ou_tri(valeurs: Iterable[Tri]) -> Tri:
    """OU à trois valeurs (+ CONFLICT). Dominance : TRUE > CONFLICT > UNKNOWN > FALSE."""
    vs = list(valeurs)
    for dominant in (Tri.TRUE, Tri.CONFLICT, Tri.UNKNOWN):
        if dominant in vs:
            return dominant
    return Tri.FALSE


def non_tri(v: Tri) -> Tri:
    """NON : TRUE <-> FALSE ; UNKNOWN et CONFLICT sont inchangés."""
    return {Tri.TRUE: Tri.FALSE, Tri.FALSE: Tri.TRUE}.get(v, v)
