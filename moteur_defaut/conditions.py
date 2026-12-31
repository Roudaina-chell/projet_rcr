"""Conditions évaluées par les règles."""
from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Any, Dict, Sequence, Set, Tuple

from .base import ErreurRegle, EtatFait, Statut, Tri, et_tri, non_tri, ou_tri
from .faits import BaseFaits


# ======================================================================
# C. CONDITIONS
# ======================================================================
@dataclass
class Eval:
    """Résultat détaillé de l'évaluation d'une condition (sert aux explications)."""
    tri: Tri
    texte: str
    faits: Dict[str, Any] = field(default_factory=dict)      # champs connus et décisifs
    inconnus: Set[str] = field(default_factory=set)
    conflits: Set[str] = field(default_factory=set)
    deps: Dict[str, Statut] = field(default_factory=dict)    # conclusions référencées


@dataclass
class Contexte:
    faits: BaseFaits
    conclusions: Dict[str, "Conclusion"] = field(default_factory=dict)


_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le,
        "<": operator.lt, "==": operator.eq, "!=": operator.ne}
_COMPLEMENT = {">=": "<", "<": ">=", ">": "<=", "<=": ">", "==": "!=", "!=": "=="}


def _fusion(evals: Sequence[Eval]) -> Tuple[Dict[str, Any], Set[str], Set[str], Dict[str, Statut]]:
    faits: Dict[str, Any] = {}
    inconnus: Set[str] = set()
    conflits: Set[str] = set()
    deps: Dict[str, Statut] = {}
    for e in evals:
        faits.update(e.faits)
        inconnus |= e.inconnus
        conflits |= e.conflits
        deps.update(e.deps)
    return faits, inconnus, conflits, deps


class Condition:
    """Classe de base. Une condition s'évalue dans un Contexte et retourne une Eval."""

    def evaluer(self, ctx: Contexte) -> Eval:  # pragma: no cover
        raise NotImplementedError

    def niee(self) -> "Condition":
        return Non(self)

    def champs(self) -> Set[str]:
        return set()

    def conclusions(self) -> Set[str]:
        return set()

    def __repr__(self) -> str:
        return str(self)


class Cmp(Condition):
    """Comparaison d'un champ à un seuil : champ OP seuil. UNKNOWN si le champ est inconnu."""

    def __init__(self, champ: str, op: str, seuil: Any):
        if op not in _OPS:
            raise ErreurRegle(f"opérateur inconnu : {op}")
        self.champ, self.op, self.seuil = champ, op, seuil

    def evaluer(self, ctx: Contexte) -> Eval:
        r = ctx.faits.resolution(self.champ)
        if r.etat is EtatFait.CONFLICT:
            return Eval(Tri.CONFLICT, str(self), conflits={self.champ})
        if r.etat is EtatFait.UNKNOWN:
            return Eval(Tri.UNKNOWN, str(self), inconnus={self.champ})
        ok = _OPS[self.op](r.valeur, self.seuil)
        return Eval(Tri.TRUE if ok else Tri.FALSE, str(self), faits={self.champ: r.valeur})

    def niee(self) -> "Condition":
        return Cmp(self.champ, _COMPLEMENT[self.op], self.seuil)

    def champs(self) -> Set[str]:
        return {self.champ}

    def __str__(self) -> str:
        return f"{self.champ} {self.op} {self.seuil}"


class Inconnu(Condition):
    """TRUE si le champ est inconnu (aucune observation valide), FALSE sinon."""

    def __init__(self, champ: str):
        self.champ = champ

    def evaluer(self, ctx: Contexte) -> Eval:
        r = ctx.faits.resolution(self.champ)
        if r.etat is EtatFait.UNKNOWN:
            return Eval(Tri.TRUE, str(self), inconnus={self.champ})
        if r.etat is EtatFait.CONFLICT:
            return Eval(Tri.FALSE, str(self), conflits={self.champ})
        return Eval(Tri.FALSE, str(self), faits={self.champ: r.valeur})

    def champs(self) -> Set[str]:
        return {self.champ}

    def __str__(self) -> str:
        return f"{self.champ} inconnu"


class Conclu(Condition):
    """TRUE si la conclusion est dérivée (CONFIRMED ou PROVISIONAL). Sert aux dépendances.
    FALSE / UNKNOWN / CONFLICT selon la cause pour laquelle elle n'est pas dérivée."""

    def __init__(self, nom: str):
        self.nom = nom

    def evaluer(self, ctx: Contexte) -> Eval:
        c = ctx.conclusions.get(self.nom)
        if c is None:
            raise ErreurRegle(f"conclusion {self.nom} pas encore évaluée (ordre topologique violé ?)")
        return Eval(c.tri, str(self), deps={self.nom: c.statut})

    def conclusions(self) -> Set[str]:
        return {self.nom}

    def __str__(self) -> str:
        return f"{self.nom} dérivée"


class TriConclu(Condition):
    """TRUE si la valeur logique de la conclusion est exactement `attendu` (utile aux alertes)."""

    def __init__(self, nom: str, attendu: Tri):
        self.nom, self.attendu = nom, attendu

    def evaluer(self, ctx: Contexte) -> Eval:
        c = ctx.conclusions.get(self.nom)
        if c is None:
            raise ErreurRegle(f"conclusion {self.nom} inconnue du contexte")
        return Eval(Tri.TRUE if c.tri is self.attendu else Tri.FALSE, str(self), deps={self.nom: c.statut})

    def conclusions(self) -> Set[str]:
        return {self.nom}

    def __str__(self) -> str:
        return f"{self.nom} est {self.attendu.value}"


class Et(Condition):
    """Conjonction. Vide = TRUE. Les sous-évaluations non décisives sont élaguées
    (ex. une branche FALSE rend inutile le détail des branches UNKNOWN)."""

    def __init__(self, *elements: Condition):
        self.elements: Tuple[Condition, ...] = tuple(elements)

    def evaluer(self, ctx: Contexte) -> Eval:
        evs = [c.evaluer(ctx) for c in self.elements]
        tri = et_tri(e.tri for e in evs)
        decisifs = evs if tri is Tri.TRUE else [e for e in evs if e.tri is tri]
        faits, inc, conf, deps = _fusion(decisifs)
        return Eval(tri, str(self), faits, inc, conf, deps)

    def niee(self) -> Condition:
        return Ou(*(e.niee() for e in self.elements))

    def champs(self) -> Set[str]:
        return set().union(*(e.champs() for e in self.elements)) if self.elements else set()

    def conclusions(self) -> Set[str]:
        return set().union(*(e.conclusions() for e in self.elements)) if self.elements else set()

    def __str__(self) -> str:
        return "(" + " ET ".join(str(e) for e in self.elements) + ")" if self.elements else "VRAI"


class Ou(Condition):
    """Disjonction. Vide = FALSE."""

    def __init__(self, *elements: Condition):
        self.elements: Tuple[Condition, ...] = tuple(elements)

    def evaluer(self, ctx: Contexte) -> Eval:
        evs = [c.evaluer(ctx) for c in self.elements]
        tri = ou_tri(e.tri for e in evs)
        decisifs = evs if tri is Tri.FALSE else [e for e in evs if e.tri is tri]
        faits, inc, conf, deps = _fusion(decisifs)
        return Eval(tri, str(self), faits, inc, conf, deps)

    def niee(self) -> Condition:
        return Et(*(e.niee() for e in self.elements))

    def champs(self) -> Set[str]:
        return set().union(*(e.champs() for e in self.elements)) if self.elements else set()

    def conclusions(self) -> Set[str]:
        return set().union(*(e.conclusions() for e in self.elements)) if self.elements else set()

    def __str__(self) -> str:
        return "(" + " OU ".join(str(e) for e in self.elements) + ")" if self.elements else "FAUX"


class Non(Condition):
    """Négation à trois valeurs."""

    def __init__(self, interne: Condition):
        self.interne = interne

    def evaluer(self, ctx: Contexte) -> Eval:
        e = self.interne.evaluer(ctx)
        return Eval(non_tri(e.tri), str(self), e.faits, e.inconnus, e.conflits, e.deps)

    def niee(self) -> Condition:
        return self.interne

    def champs(self) -> Set[str]:
        return self.interne.champs()

    def conclusions(self) -> Set[str]:
        return self.interne.conclusions()

    def __str__(self) -> str:
        if isinstance(self.interne, Inconnu):
            return f"{self.interne.champ} connu"
        return f"non ({self.interne})"
