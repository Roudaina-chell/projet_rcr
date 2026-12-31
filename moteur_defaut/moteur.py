"""Moteur : validation, dépendances, évaluation."""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .base import Cause, ErreurCycle, ErreurRegle, EtatFait, Statut, Tri, _TRI_DE_CAUSE, et_tri, ou_tri
from .faits import BaseFaits, DOMAINES_DEFAUT, POLITIQUE_DEFAUT
from .conditions import Conclu, Contexte, Et, Eval, Ou
from .modeles import Alerte, AlerteEmise, Regle


# ======================================================================
# F. MOTEUR
# ======================================================================
@dataclass
class Conclusion:
    """Résultat de l'évaluation d'une règle, avec tout ce qu'il faut pour l'expliquer."""
    regle_id: str
    nom: str
    type_regle: str
    statut: Statut
    tri: Tri
    cause: str
    prerequis: Eval
    dependances: Dict[str, Statut] = field(default_factory=dict)
    exceptions: List[Tuple[str, Tri, Eval]] = field(default_factory=list)
    hypotheses: List[str] = field(default_factory=list)
    conditions_retrait: List[str] = field(default_factory=list)
    raisons: List[str] = field(default_factory=list)
    retiree_a: Optional[int] = None  # n° d'événement du retrait (WITHDRAWN)

    @property
    def est_derivee(self) -> bool:
        return self.statut.est_derivee

    def to_dict(self) -> Dict[str, Any]:
        return {
            "regle": self.regle_id, "conclusion": self.nom, "statut": self.statut.value,
            "tri": self.tri.value, "cause": self.cause,
            "dependances": {k: v.value for k, v in self.dependances.items()},
            "exceptions": [{"condition": t, "valeur": v.value, "faits": e.faits} for t, v, e in self.exceptions],
            "hypotheses": list(self.hypotheses), "conditions_retrait": list(self.conditions_retrait),
            "raisons": list(self.raisons), "retiree_a": self.retiree_a,
        }

    def explication(self) -> str:
        """Explication détaillée, en français, d'une décision."""
        L = [f"Conclusion : {self.nom}", f"Statut     : {self.statut.value}",
             f"Règle      : {self.regle_id} ({'règle par défaut' if self.type_regle == 'defaut' else 'règle stricte'})"]
        if self.statut is Statut.WITHDRAWN and self.retiree_a is not None:
            L.append(f"Retirée à  : événement n° {self.retiree_a}")
        L.append("Justification :")
        L.extend(f"  - {r}" for r in self.raisons) if self.raisons else L.append("  - (aucune)")
        if self.dependances:
            L.append("Dépendances :")
            L.extend(f"  - {k} : {v.value}" for k, v in self.dependances.items())
        if self.exceptions:
            L.append("Exceptions évaluées :")
            for t, v, e in self.exceptions:
                detail = f" ({', '.join(f'{k} = {x}' for k, x in sorted(e.faits.items()))})" if e.faits else ""
                if e.inconnus:
                    detail += f" (champs inconnus : {', '.join(sorted(e.inconnus))})"
                if e.conflits:
                    detail += f" (champs contradictoires : {', '.join(sorted(e.conflits))})"
                L.append(f"  - {t} : {v.value}{detail}")
        if self.hypotheses:
            L.append("Hypothèses :")
            L.extend(f"  - {h}" for h in self.hypotheses)
        if self.conditions_retrait:
            L.append("Condition de retrait :")
            L.extend(f"  - {c}" for c in self.conditions_retrait)
        return "\n".join(L)


@dataclass
class Resultat:
    """État complet après une évaluation."""
    conclusions: Dict[str, Conclusion]
    ordre: List[str]
    alertes: List[AlerteEmise] = field(default_factory=list)
    suspendues: Set[str] = field(default_factory=set)

    def statut(self, nom: str) -> Statut:
        return self.conclusions[nom].statut

    def noms_derivees(self) -> List[str]:
        return [n for n in self.ordre if self.conclusions[n].est_derivee]

    def par_statut(self, statut: Statut) -> List[Conclusion]:
        return [self.conclusions[n] for n in self.ordre if self.conclusions[n].statut is statut]

    def recommandations(self) -> Dict[str, Statut]:
        return {n.split("_", 1)[1]: self.conclusions[n].statut for n in self.ordre
                if n.startswith("recommande_") and self.conclusions[n].est_derivee}

    def to_dict(self) -> Dict[str, Any]:
        return {"conclusions": {n: self.conclusions[n].to_dict() for n in self.ordre},
                "alertes": [vars(a) for a in self.alertes], "suspendues": sorted(self.suspendues)}


@dataclass
class _Exc:
    """Exception évaluée (déclarée ou issue d'un override)."""
    libelle: str
    ev: Eval
    hypothese: str
    retrait: str


def _fmt_faits(faits: Dict[str, Any]) -> str:
    return ", ".join(f"{k} = {v}" for k, v in sorted(faits.items()))


def _sans_doublon(seq: Iterable[str]) -> List[str]:
    vu, out = set(), []
    for x in seq:
        if x not in vu:
            vu.add(x)
            out.append(x)
    return out


class MoteurDefaut:
    """Moteur : valide les règles, construit le graphe de dépendances et évalue.

    Le moteur est sans état (réutilisable pour tous les étudiants). L'état d'un étudiant
    (faits, historique) vit dans un Dossier, créé par `ouvrir()`.
    """

    def __init__(self, regles: Sequence[Regle], alertes: Sequence[Alerte] = (),
                 incompatibilites: Sequence[Tuple[str, str]] = (),
                 politique_conflit: Sequence[str] = POLITIQUE_DEFAUT,
                 fiabilites: Optional[Dict[str, float]] = None,
                 priorites_explicites: Optional[Dict[str, Sequence[str]]] = None,
                 domaines: Optional[Dict[str, Tuple]] = None):
        self.regles: Tuple[Regle, ...] = tuple(regles)              # ordre de déclaration
        self.alertes: Tuple[Alerte, ...] = tuple(alertes)
        self.incompatibilites: Tuple[Tuple[str, str], ...] = tuple(tuple(p) for p in incompatibilites)
        self._config_base = dict(politique=tuple(politique_conflit), fiabilites=fiabilites,
                                 priorites_explicites=priorites_explicites, domaines=domaines)
        self._valider_et_construire()

    # ------------------------------------------------ validation + graphe
    def _valider_et_construire(self) -> None:
        par_id: Dict[str, Regle] = {}
        par_conclusion: Dict[str, Regle] = {}
        for r in self.regles:
            if r.id in par_id:
                raise ErreurRegle(f"identifiant de règle dupliqué : {r.id}")
            if r.conclusion in par_conclusion:
                raise ErreurRegle(f"conclusion produite par deux règles : {r.conclusion}")
            par_id[r.id], par_conclusion[r.conclusion] = r, r
        self._par_id, self._par_conclusion = par_id, par_conclusion

        self._overrides_sur: Dict[str, List[Regle]] = {r.id: [] for r in self.regles}
        for r in self.regles:
            for cible in r.supplante:
                if cible not in par_id:
                    raise ErreurRegle(f"{r.id} supplante une règle inconnue : {cible}")
                if r.priorite <= par_id[cible].priorite:
                    raise ErreurRegle(f"{r.id} ne peut supplanter {cible} : priorité {r.priorite} <= "
                                      f"{par_id[cible].priorite} (la priorité est un garde-fou)")
                self._overrides_sur[cible].append(r)

        for a, b in self.incompatibilites:
            for n in (a, b):
                if n not in par_conclusion:
                    raise ErreurRegle(f"incompatibilité sur une conclusion inconnue : {n}")

        # preds[c] : conclusions dont dépend directement la conclusion c
        self._preds: Dict[str, Set[str]] = {}
        for r in self.regles:
            p = set(r.dependances) | r.prerequis.conclusions()
            for e in r.exceptions:
                p |= e.conclusions()
            p |= {a.conclusion for a in self._overrides_sur[r.id]}
            for n in p:
                if n not in par_conclusion:
                    raise ErreurRegle(f"{r.id} dépend d'une conclusion inconnue : {n}")
            self._preds[r.conclusion] = p
        self._succs: Dict[str, Set[str]] = {r.conclusion: set() for r in self.regles}
        for c, ps in self._preds.items():
            for p in ps:
                self._succs[p].add(c)

        for a in self.alertes:
            for n in a.condition.conclusions():
                if n not in par_conclusion:
                    raise ErreurRegle(f"alerte {a.id} référence une conclusion inconnue : {n}")

        self._ordre = self._tri_topologique()
        self.champs_faits: Set[str] = set(self._config_base["domaines"] or DOMAINES_DEFAUT)
        for r in self.regles:
            self.champs_faits |= r.champs()
        for a in self.alertes:
            self.champs_faits |= a.condition.champs()

    def _tri_topologique(self) -> List[Regle]:
        """Ordre d'évaluation déduit des DÉPENDANCES (jamais de l'ordre de déclaration).
        À égalité : priorité décroissante, puis identifiant (résultat déterministe)."""
        indeg = {c: len(ps) for c, ps in self._preds.items()}
        pret = [(-self._par_conclusion[c].priorite, self._par_conclusion[c].id, c) for c, d in indeg.items() if d == 0]
        heapq.heapify(pret)
        ordre: List[Regle] = []
        while pret:
            _, _, c = heapq.heappop(pret)
            ordre.append(self._par_conclusion[c])
            for s in self._succs[c]:
                indeg[s] -= 1
                if indeg[s] == 0:
                    heapq.heappush(pret, (-self._par_conclusion[s].priorite, self._par_conclusion[s].id, s))
        if len(ordre) != len(self.regles):
            restants = {c for c, d in indeg.items() if d > 0}
            raise ErreurCycle("dépendances circulaires : " + " -> ".join(self._trouver_cycle(restants))
                              + "  (chaque flèche = « alimente »)")
        return ordre

    def _trouver_cycle(self, restants: Set[str]) -> List[str]:
        couleur: Dict[str, int] = {}
        pile: List[str] = []

        def dfs(n: str) -> Optional[List[str]]:
            couleur[n] = 1
            pile.append(n)
            for m in sorted(self._succs[n] & restants):
                if couleur.get(m) == 1:
                    return pile[pile.index(m):] + [m]
                if m not in couleur:
                    r = dfs(m)
                    if r:
                        return r
            pile.pop()
            couleur[n] = 2
            return None

        for n in sorted(restants):
            if n not in couleur:
                r = dfs(n)
                if r:
                    return r
        return sorted(restants)  # pragma: no cover

    # -------------------------------------------------- requêtes sur le graphe
    def ordre_evaluation(self) -> List[str]:
        return [r.id for r in self._ordre]

    def dependances_directes(self, conclusion: str) -> Set[str]:
        return set(self._preds[conclusion])

    def dependances_indirectes(self, conclusion: str) -> Set[str]:
        return self._fermeture(conclusion, self._preds)

    def dependants_directs(self, conclusion: str) -> Set[str]:
        return set(self._succs[conclusion])

    def dependants_indirects(self, conclusion: str) -> Set[str]:
        return self._fermeture(conclusion, self._succs)

    @staticmethod
    def _fermeture(depart: str, adj: Dict[str, Set[str]]) -> Set[str]:
        vus: Set[str] = set()
        pile = list(adj[depart])
        while pile:
            n = pile.pop()
            if n not in vus:
                vus.add(n)
                pile.extend(adj[n])
        return vus

    def regles_concernees_par(self, champ: str) -> List[str]:
        """Règles à réévaluer quand `champ` change : celles qui le lisent, plus tous leurs dépendants."""
        directes = {r.conclusion for r in self.regles if champ in r.champs()}
        toutes = set(directes)
        for c in directes:
            toutes |= self.dependants_indirects(c)
        return [r.id for r in self._ordre if r.conclusion in toutes]

    def graphe_texte(self) -> str:
        """Graphe lisible : chaque conclusion avec ses faits lus, ses dépendances et ses dépendants."""
        L = []
        for r in self._ordre:
            lus = ", ".join(sorted(r.champs())) or "-"
            deps = ", ".join(sorted(self._preds[r.conclusion])) or "-"
            succ = ", ".join(sorted(self._par_conclusion[s].id + ":" + s for s in self._succs[r.conclusion])) or "-"
            L.append(f"{r.id:<4} {r.conclusion:<19} faits[{lus}]  dépend[{deps}]  alimente[{succ}]")
        return "\n".join(L)

    def chaines(self, conclusion: str) -> List[str]:
        """Chaînes de dérivation menant à `conclusion` (ex. D1 -> bon_programmeur -> DG -> recommande_GL)."""
        feuilles: List[List[str]] = []

        def remonter(c: str, aval: List[str]) -> None:
            r = self._par_conclusion[c]
            chemin = [r.id, c] + aval
            if not self._preds[c]:
                feuilles.append(chemin)
                return
            for p in sorted(self._preds[c]):
                remonter(p, chemin)

        remonter(conclusion, [])
        return [" -> ".join(ch) for ch in feuilles]

    # ----------------------------------------------------------- évaluation
    def nouvelle_base(self) -> BaseFaits:
        c = self._config_base
        return BaseFaits(c["politique"], c["fiabilites"], c["priorites_explicites"], c["domaines"])

    def evaluer(self, base: BaseFaits, deja_derivees: Iterable[str] = ()) -> Resultat:
        """Évalue TOUTES les règles à partir des faits courants (recalcul complet).
        `deja_derivees` : conclusions produites plus tôt dans la session (pour WITHDRAWN)."""
        deja = set(deja_derivees)
        suspendues: Set[str] = set()
        conclusions: Dict[str, Conclusion] = {}
        for _ in range(len(self.regles) + 2):
            conclusions = self._evaluer_toutes(base, deja, suspendues)
            derivees = {n for n, c in conclusions.items() if c.est_derivee}
            nouvelles: Set[str] = set()
            for a, b in self.incompatibilites:
                if a in derivees and b in derivees:
                    nouvelles |= {a, b}
            nouvelles -= suspendues
            if not nouvelles:
                break
            suspendues |= nouvelles
        else:  # pragma: no cover
            raise RuntimeError("résolution des incompatibilités non convergente")
        ctx = Contexte(base, conclusions)
        return Resultat(conclusions, [r.conclusion for r in self._ordre], self._alertes(base, ctx), suspendues)

    def _evaluer_toutes(self, base: BaseFaits, deja: Set[str], suspendues: Set[str]) -> Dict[str, Conclusion]:
        ctx = Contexte(base)
        for r in self._ordre:
            ctx.conclusions[r.conclusion] = self._evaluer_regle(r, ctx, deja, r.conclusion in suspendues)
        return ctx.conclusions

    def _evaluer_regle(self, r: Regle, ctx: Contexte, deja: Set[str], suspendue: bool) -> Conclusion:
        ev_pre = r.prerequis.evaluer(ctx)
        ev_deps = {d: Conclu(d).evaluer(ctx) for d in r.dependances}
        tri_faits = ev_pre.tri
        tri_deps = et_tri(e.tri for e in ev_deps.values())
        tri_pre = et_tri([tri_faits, tri_deps])

        excs: List[_Exc] = [_Exc(str(c), c.evaluer(ctx), str(c.niee()), str(c)) for c in r.exceptions]
        for a in self._overrides_sur[r.id]:
            excs.append(_Exc(f"supplantée par {a.id} ({a.conclusion})", Conclu(a.conclusion).evaluer(ctx),
                             f"{a.id} ({a.conclusion}) n'est pas dérivée", f"{a.id} ({a.conclusion}) devient dérivée"))
        tri_exc = ou_tri(x.ev.tri for x in excs) if excs else Tri.FALSE

        dependances = {d: ctx.conclusions[d].statut for d in r.dependances}
        soutiens = {**dependances, **ev_pre.deps}
        c = Conclusion(r.id, r.conclusion, r.type, Statut.NOT_DERIVED, Tri.UNKNOWN, Cause.PREREQUIS_INCONNU, ev_pre,
                       dict(dependances), [(x.libelle, x.ev.tri, x.ev) for x in excs])
        derivee = False

        if tri_pre is Tri.FALSE:
            if tri_faits is Tri.FALSE:
                c.cause = Cause.PREREQUIS_FAUX
                c.raisons.append(f"prérequis non satisfait : {ev_pre.texte}"
                                 + (f" ({_fmt_faits(ev_pre.faits)})" if ev_pre.faits else ""))
                if r.note_prerequis_faux:
                    c.raisons.append(r.note_prerequis_faux)
            else:
                c.cause = Cause.DEPENDANCE_ABSENTE
                manquantes = [d for d, e in ev_deps.items() if e.tri is Tri.FALSE]
                c.raisons.append("dépendance absente : " + ", ".join(
                    f"{d} ({ctx.conclusions[d].statut.value})" for d in manquantes))
        elif tri_pre is Tri.CONFLICT:
            c.cause = Cause.PREREQUIS_CONFLIT if tri_faits is Tri.CONFLICT else Cause.DEPENDANCE_CONFLIT
            champs = sorted(ev_pre.conflits)
            c.raisons.append("prérequis indécidable : données contradictoires"
                             + (f" ({', '.join(champs)})" if champs else " (dépendance en conflit)"))
        elif tri_pre is Tri.UNKNOWN:
            c.cause = Cause.PREREQUIS_INCONNU if tri_faits is Tri.UNKNOWN else Cause.DEPENDANCE_INCONNUE
            inc = sorted(ev_pre.inconnus)
            c.raisons.append("prérequis indéterminé : information manquante"
                             + (f" ({', '.join(inc)})" if inc else " (dépendance indéterminée)"))
        else:  # prérequis TRUE
            if tri_exc is Tri.TRUE:
                vraies = [x for x in excs if x.ev.tri is Tri.TRUE]
                c.cause = Cause.SUPPLANTEE if all(x.libelle.startswith("supplantée") for x in vraies) else Cause.EXCEPTION_VRAIE
                c.raisons.append("exception établie : " + "; ".join(
                    x.libelle + (f" ({_fmt_faits(x.ev.faits)})" if x.ev.faits else "") for x in vraies))
            elif tri_exc is Tri.CONFLICT:
                c.cause = Cause.EXCEPTION_CONFLIT
                champs = sorted(set().union(*(x.ev.conflits for x in excs)))
                c.raisons.append("exception indécidable : données contradictoires"
                                 + (f" ({', '.join(champs)})" if champs else ""))
            else:
                derivee = True
                c.cause = Cause.DERIVEE
                if not (isinstance(r.prerequis, (Et, Ou)) and not r.prerequis.elements):
                    c.raisons.append(f"prérequis satisfait : {ev_pre.texte}"
                                     + (f" ({_fmt_faits(ev_pre.faits)})" if ev_pre.faits else ""))
                for d in r.dependances:
                    c.raisons.append(f"dépendance {d} dérivée ({ctx.conclusions[d].statut.value})")
                for x in excs:
                    if x.ev.tri is Tri.FALSE:
                        c.raisons.append(f"exception non satisfaite : {x.libelle}"
                                         + (f" ({_fmt_faits(x.ev.faits)})" if x.ev.faits else ""))
                    else:
                        inc = ", ".join(sorted(x.ev.inconnus))
                        c.raisons.append(f"exception inconnue : {x.libelle} (champs inconnus : {inc})")
                        c.hypotheses.append(f"{x.hypothese} (inconnu : {inc})")
                        c.conditions_retrait.append(x.retrait)
                for d, st in soutiens.items():
                    if st is Statut.PROVISIONAL:
                        h = ctx.conclusions[d]
                        c.raisons.append(f"dépendance {d} provisoire : hypothèses héritées")
                        c.hypotheses.extend(h.hypotheses)
                        c.conditions_retrait.extend(h.conditions_retrait)
                c.hypotheses = _sans_doublon(c.hypotheses)
                c.conditions_retrait = _sans_doublon(c.conditions_retrait)
                c.statut = Statut.PROVISIONAL if (c.hypotheses or any(
                    st is Statut.PROVISIONAL for st in soutiens.values())) else Statut.CONFIRMED

        if suspendue:  # conflit non résolu entre conclusions incompatibles
            derivee = False
            c.cause = Cause.CONFLIT_CONCLUSIONS
            partenaires = sorted({b for a, b in self.incompatibilites if a == r.conclusion}
                                 | {a for a, b in self.incompatibilites if b == r.conclusion})
            c.raisons.insert(0, "suspendue : incompatible avec " + ", ".join(partenaires)
                             + " dérivée(s) simultanément, sans relation de priorité explicite")
            c.hypotheses, c.conditions_retrait = [], []

        if derivee:
            c.tri = Tri.TRUE
        else:
            c.tri = _TRI_DE_CAUSE[c.cause]
            if r.conclusion in deja:
                c.statut = Statut.WITHDRAWN
            elif c.cause in (Cause.EXCEPTION_VRAIE, Cause.SUPPLANTEE):
                c.statut = Statut.BLOCKED
            else:
                c.statut = Statut.NOT_DERIVED
        return c

    def _alertes(self, base: BaseFaits, ctx: Contexte) -> List[AlerteEmise]:
        out: List[AlerteEmise] = []
        for a in self.alertes:
            ev = a.condition.evaluer(ctx)
            if ev.tri is Tri.TRUE:
                out.append(AlerteEmise(a.id, a.code, a.message, dict(ev.faits)))
        for champ in base.champs():
            res = base.resolution(champ)
            if res.etat is EtatFait.CONFLICT:
                out.append(AlerteEmise("Q-CONFLIT", "conflit_donnee", f"{champ} : {res.motif}"))
        for o in base.observations_invalides():
            out.append(AlerteEmise("Q-DOMAINE", "valeur_hors_domaine",
                                   f"{o.champ} = {o.valeur!r} (source {o.source}) rejetée : {o.raison_invalide} ; "
                                   "traitée comme inconnue", {o.champ: o.valeur}))
        return out

    def catalogue(self) -> str:
        """Tableau texte des règles, de leurs exceptions et de leurs justifications métier."""
        L = []
        for r in self.regles:
            L.append(f"{r.id:<4} [{r.type:<7}] {r.conclusion}")
            L.append(f"       règle        : {r.description}")
            if r.exceptions:
                L.append("       exceptions   : " + " | ".join(str(e) for e in r.exceptions))
            if r.dependances:
                L.append("       dépendances  : " + ", ".join(r.dependances))
            L.append(f"       justification: {r.justification}")
        for a in self.alertes:
            L.append(f"{a.id:<4} [alerte ] {a.code} : {a.condition}")
        return "\n".join(L)

    # ------------------------------------------------------------ ouverture
    def ouvrir(self, profil: Dict[str, Any], source: str = "dataset",
               horodatage: Optional[float] = None) -> "Dossier":
        """Crée le dossier d'un étudiant : charge les faits, évalue, journalise."""
        base = self.nouvelle_base()
        meta = {}
        inconnus = []
        for cle, valeur in profil.items():
            if cle in self.champs_faits:
                if base.ajouter(cle, valeur, source, horodatage) is None:
                    inconnus.append(cle)
            else:
                meta[cle] = valeur
        for cle in sorted(self.champs_faits):
            if cle not in profil:
                inconnus.append(cle)
        from .dossier import Dossier  # import local : évite un import circulaire
        return Dossier(self, base, meta, sorted(set(inconnus)))
