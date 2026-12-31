"""Affichage détaillé des résultats et résumé."""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

from .base import Cause, EtatFait, Statut, Tri
from .faits import BaseFaits, normaliser_valeur
from .conditions import Contexte, Et, Eval
from .moteur import Conclusion, MoteurDefaut, _fmt_faits
from .dossier import Dossier


# ======================================================================
# J. AFFICHAGE DÉTAILLÉ : un bloc par étudiant, puis résumé final
# ======================================================================
# Cette section ne contient AUCUNE règle et ne modifie AUCUN résultat : elle ne fait
# que lire les objets produits par le moteur (Conclusion, Eval, Resultat, Dossier) et
# les afficher. Toutes les explications viennent des règles réellement exécutées.
_CONCLUSION_ACCES = "accessible"
_RECOMMANDATIONS = ("recommande_IA", "recommande_GL", "recommande_Cyber")
_ORDRE_ATTRIBUTS = ("cgpa", "backlog_count", "programming_level", "data_analysis_level",
                    "domain_knowledge_level", "problem_solving_level",
                    "interest_AI", "interest_software", "interest_cybersecurity")
_META_AFFICHEES = ("current_field", "career_interest", "industry_interest", "access_eligible")
_CAUSES_PREREQUIS_NON_ETABLI = (Cause.PREREQUIS_FAUX, Cause.PREREQUIS_INCONNU, Cause.PREREQUIS_CONFLIT,
                                Cause.DEPENDANCE_ABSENTE, Cause.DEPENDANCE_INCONNUE, Cause.DEPENDANCE_CONFLIT)


def _txt_champ(base: BaseFaits, champ: str) -> str:
    r = base.resolution(champ)
    if r.etat is EtatFait.KNOWN:
        return f"{champ} = {r.valeur}"
    if r.etat is EtatFait.CONFLICT:
        return f"{champ} = CONFLIT ({r.motif})"
    return f"{champ} = INCONNU"


def _txt_eval(ev: Eval) -> str:
    """Valeurs réelles derrière une évaluation (faits décisifs, champs inconnus, conflits, dépendances)."""
    parts = []
    if ev.faits:
        parts.append(_fmt_faits(ev.faits))
    if ev.inconnus:
        parts.append("champs inconnus : " + ", ".join(sorted(ev.inconnus)))
    if ev.conflits:
        parts.append("champs contradictoires : " + ", ".join(sorted(ev.conflits)))
    if ev.deps:
        parts.append("conclusions lues : " + ", ".join(f"{k} ({v.value})" for k, v in sorted(ev.deps.items())))
    return f" ({' ; '.join(parts)})" if parts else ""


def _bloc_conclusion(dossier: Dossier, nom: str) -> List[str]:
    """Bloc d'explication d'UNE conclusion : règle, prérequis, conditions, exceptions, dépendances, statut, pourquoi."""
    m, res = dossier.moteur, dossier.resultat
    r, c = m._par_conclusion[nom], res.conclusions[nom]
    rang = {n: i for i, n in enumerate(res.ordre)}
    ctx = Contexte(dossier.base, res.conclusions)
    genre = "règle par défaut" if r.type == "defaut" else "règle stricte"
    L = [f"  >> [{r.id}] {nom} : {c.statut.value}",
         f"     Règle          : {r.id} ({genre}) : {r.description}",
         "     Valeurs lues   : " + ("; ".join(_txt_champ(dossier.base, ch) for ch in sorted(r.champs()))
                                     or "aucune donnée brute (la règle ne lit que des conclusions)")]
    pre = r.prerequis
    elements = pre.elements if isinstance(pre, Et) else (pre,)
    if not elements:
        L.append("     Prérequis      : aucun prérequis propre (condition vide = VRAI) ; la règle repose sur ses dépendances")
    elif len(elements) == 1:
        L.append(f"     Prérequis      : {c.prerequis.texte} -> {c.prerequis.tri.value}{_txt_eval(c.prerequis)}")
    else:
        L.append(f"     Prérequis      : {c.prerequis.texte} -> {c.prerequis.tri.value}")
        for cond in elements:
            e = cond.evaluer(ctx)
            L.append(f"        - {cond} -> {e.tri.value}{_txt_eval(e)}")
    deps = sorted(m.dependances_directes(nom), key=lambda n: rang[n])
    if deps:
        L.append("     Dépendances    : " + " ; ".join(
            f"{d} ({res.conclusions[d].regle_id}) {res.conclusions[d].statut.value}" for d in deps))
    else:
        L.append("     Dépendances    : aucune")
    succ = sorted(m.dependants_directs(nom), key=lambda n: rang[n])
    L.append("     Alimente       : " + (" ; ".join(
        f"{s} ({res.conclusions[s].regle_id}) {res.conclusions[s].statut.value}" for s in succ) or "aucune conclusion"))
    if c.exceptions:
        note = " (évaluées, non décisives : le prérequis n'est pas établi)" if c.cause in _CAUSES_PREREQUIS_NON_ETABLI else ""
        L.append("     Exceptions     :" + note)
        for t, v, e in c.exceptions:
            L.append(f"        - {t} -> {v.value}{_txt_eval(e)}")
    else:
        L.append("     Exceptions     : aucune exception déclarée pour cette règle")
    L.append(f"     Statut         : {c.statut.value} (cause moteur : {c.cause} ; valeur logique : {c.tri.value})"
             + (f" ; retirée à l'événement n° {c.retiree_a}" if c.statut is Statut.WITHDRAWN and c.retiree_a is not None else ""))
    L.append("     Pourquoi       :")
    L.extend(f"        - {x}" for x in (c.raisons or ["(aucune raison enregistrée par le moteur)"]))
    if c.hypotheses:
        L.append("     Hypothèses     : " + " ; ".join(c.hypotheses))
    if c.conditions_retrait:
        L.append("     Retrait si     : " + " ; ".join(c.conditions_retrait))
    return L


def _chaine_causale(dossier: Dossier, nom: str, niveau: int = 0) -> List[str]:
    """Pourquoi `nom` n'est pas dérivée : sa raison, puis celle de chaque dépendance non dérivée."""
    res = dossier.resultat
    c = res.conclusions[nom]
    pad = "          " + "    " * niveau
    L = [f"{pad}- {nom} ({c.regle_id}) {c.statut.value} : " + (c.raisons[0] if c.raisons else c.cause)]
    for d in sorted(dossier.moteur.dependances_directes(nom), key=res.ordre.index):
        if not res.conclusions[d].est_derivee:
            L.extend(_chaine_causale(dossier, d, niveau + 1))
    return L


def _etat_acces(c: Conclusion) -> str:
    return {Tri.TRUE: "ACCESSIBLE", Tri.FALSE: "NON ACCESSIBLE"}.get(c.tri, "ACCÈS INDÉTERMINÉ")


def _synthese_etudiant(dossier: Dossier) -> List[str]:
    """Réponse à : « pourquoi cette spécialité (ou aucune) et quelle règle l'a justifiée ? »"""
    res, m = dossier.resultat, dossier.moteur
    acc = res.conclusions[_CONCLUSION_ACCES]
    L = ["  SYNTHÈSE",
         f"    Accessibilité    : {_etat_acces(acc)} (règle {acc.regle_id}, statut {acc.statut.value}) : "
         + " ; ".join(acc.raisons)]
    for nom in _RECOMMANDATIONS:
        c = res.conclusions[nom]
        r = m._par_conclusion[nom]
        if c.est_derivee:
            L.append(f"    {nom:<17}: RECOMMANDÉE, statut {c.statut.value}, règle {r.id} : {r.description}")
            L.append(f"          Justification de la règle : {r.justification}")
            L.extend(f"          - {x}" for x in c.raisons)
            if c.hypotheses:
                L.append("          Hypothèses : " + " ; ".join(c.hypotheses))
        else:
            L.append(f"    {nom:<17}: NON RECOMMANDÉE, statut {c.statut.value} (règle {r.id}, cause {c.cause}). Pourquoi :")
            L.extend(_chaine_causale(dossier, nom))
    return L


def _bloc_etudiant(dossier: Dossier, p: Dict[str, Any]) -> List[str]:
    res, base = dossier.resultat, dossier.base
    attributs = [a for a in _ORDRE_ATTRIBUTS if a in dossier.moteur.champs_faits]
    attributs += sorted(a for a in dossier.moteur.champs_faits if a not in attributs)
    L = ["=" * _LARGEUR_DETAIL,
         f"ETUDIANT row_id = {p.get('row_id')} | profile_id = {p.get('profile_id', 'non disponible')}",
         "=" * _LARGEUR_DETAIL,
         "  Attributs utilisés par les règles :"]
    L.extend(f"    {_txt_champ(base, a)}" for a in attributs)
    meta = [f"{k} = {dossier.meta[k]}" for k in _META_AFFICHEES if k in dossier.meta]
    if meta:
        L.append("  Informations du dataset non utilisées par les règles : " + " ; ".join(meta))
    acc = res.conclusions[_CONCLUSION_ACCES]
    L.append(f"  Accessibilité : {_etat_acces(acc)} ({acc.regle_id} : {acc.statut.value})")
    L.append("  Recommandations :")
    for nom in _RECOMMANDATIONS:
        c = res.conclusions[nom]
        L.append(f"    {nom:<17}: {c.statut.value}" + (f" (règle {c.regle_id})" if c.est_derivee else ""))
    autres = [n for n in res.ordre if n != _CONCLUSION_ACCES and n not in _RECOMMANDATIONS
              and res.conclusions[n].est_derivee]
    L.append("  Autres conclusions dérivées : " + (", ".join(f"{n} [{res.conclusions[n].statut.value}]" for n in autres) or "aucune"))
    for st in (Statut.BLOCKED, Statut.WITHDRAWN, Statut.NOT_DERIVED):
        lst = res.par_statut(st)
        L.append(f"  Règles {st.value:<11}: " + (", ".join(f"{c.regle_id}:{c.nom} ({c.cause})" for c in lst) or "aucune"))
    L.append("  Alertes : " + (" ; ".join(f"{a.id} {a.code}" for a in res.alertes) or "aucune"))
    L.append("")
    L.extend(_synthese_etudiant(dossier))
    L.append("")
    L.append("  DÉTAIL DU RAISONNEMENT (une section par conclusion, dans l'ordre d'évaluation du moteur)")
    for nom in res.ordre:
        L.extend(_bloc_conclusion(dossier, nom))
        L.append("")
    return L


_LARGEUR_DETAIL = 100


def afficher_resultats_detailles(moteur: MoteurDefaut, profils: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Affiche un bloc détaillé par étudiant et retourne les compteurs pour le résumé final.
    Les compteurs sont calculés sur les mêmes objets que ceux affichés."""
    from collections import Counter
    stats: Dict[str, Any] = {
        "lignes": len(profils), "traites": 0, "erreurs": [], "statuts": Counter(),
        "statuts_par_conclusion": {}, "recos": Counter(), "recos_statuts": Counter(),
        "sans_reco": [], "alertes": Counter(), "alertes_exemples": {}, "champs_inconnus": [],
        "acces_incoherent": [], "acces_indetermine": [], "nb_regles": len(moteur.regles),
        "profile_id_dupliques": {},
    }
    ids = Counter(p.get("profile_id") for p in profils)
    stats["profile_id_dupliques"] = {k: v for k, v in sorted(ids.items(), key=lambda kv: str(kv[0])) if v > 1 and k is not None}
    print("\n" + "#" * _LARGEUR_DETAIL + f"\nRÉSULTATS DÉTAILLÉS : {len(profils)} étudiants\n" + "#" * _LARGEUR_DETAIL)
    for p in profils:
        rid = p.get("row_id")
        try:
            d = moteur.ouvrir(p)
            texte = "\n".join(_bloc_etudiant(d, p))
        except Exception as exc:  # une erreur sur un étudiant ne doit pas masquer les autres
            stats["erreurs"].append((rid, p.get("profile_id"), f"{type(exc).__name__}: {exc}"))
            print("=" * _LARGEUR_DETAIL + f"\nETUDIANT row_id = {rid} | profile_id = {p.get('profile_id')}\n"
                  f"ERREUR : {type(exc).__name__}: {exc}\n" + "=" * _LARGEUR_DETAIL + "\n")
            continue
        print(texte)
        res = d.resultat
        stats["traites"] += 1
        for nom, c in res.conclusions.items():
            stats["statuts"][c.statut.value] += 1
            stats["statuts_par_conclusion"].setdefault(nom, Counter())[c.statut.value] += 1
        derivees = [n for n in _RECOMMANDATIONS if res.conclusions[n].est_derivee]
        for n in derivees:
            stats["recos"][n] += 1
            stats["recos_statuts"][f"{n}:{res.conclusions[n].statut.value}"] += 1
        if not derivees:
            stats["sans_reco"].append(rid)
        for a in res.alertes:
            stats["alertes"][f"{a.id} {a.code}"] += 1
            stats["alertes_exemples"].setdefault(f"{a.id} {a.code}", (rid, a.message))
        inconnus = [a for a in d.moteur.champs_faits if d.base.resolution(a).etat is not EtatFait.KNOWN]
        if inconnus:
            stats["champs_inconnus"].append((rid, sorted(inconnus)))
        acc = res.conclusions[_CONCLUSION_ACCES]
        if acc.tri is Tri.UNKNOWN:
            stats["acces_indetermine"].append(rid)
        attendu = normaliser_valeur(d.meta.get("access_eligible"))
        if attendu in (0, 1) and acc.tri in (Tri.TRUE, Tri.FALSE) and (acc.tri is Tri.TRUE) != bool(attendu):
            stats["acces_incoherent"].append((rid, attendu, acc.tri.value))
    return stats


def afficher_resume_final(stats: Dict[str, Any]) -> None:
    n = stats["traites"]
    print("\n" + "#" * _LARGEUR_DETAIL + "\nRÉSUMÉ FINAL\n" + "#" * _LARGEUR_DETAIL)
    print(f"Lignes chargées du dataset             : {stats['lignes']}")
    print(f"Nombre total d'étudiants traités       : {n}")
    print(f"Recommandations IA                     : {stats['recos']['recommande_IA']}")
    print(f"Recommandations Génie Logiciel         : {stats['recos']['recommande_GL']}")
    print(f"Recommandations Cybersécurité          : {stats['recos']['recommande_Cyber']}")
    for k, v in sorted(stats["recos_statuts"].items()):
        print(f"    dont {k:<34}: {v}")
    print(f"Étudiants sans aucune recommandation   : {len(stats['sans_reco'])}")
    if stats["sans_reco"]:
        print("    row_id : " + ", ".join(str(x) for x in stats["sans_reco"]))
    total = sum(stats["statuts"].values())
    print(f"\nConclusions par statut (toutes règles, {n} étudiants x {stats['nb_regles']} règles = {total}) :")
    for st in Statut:
        print(f"  {st.value:<12} {stats['statuts'][st.value]}")
    print("\nConclusions par statut et par règle :")
    print(f"  {'conclusion':<20}" + "".join(f"{st.value:>13}" for st in Statut))
    for nom, cnt in stats["statuts_par_conclusion"].items():
        print(f"  {nom:<20}" + "".join(f"{cnt[st.value]:>13}" for st in Statut))
    print("\nErreurs et données problématiques :")
    pb = 0
    for rid, pid, msg in stats["erreurs"]:
        pb += 1
        print(f"  ERREUR d'exécution : row_id {rid} (profile_id {pid}) : {msg}")
    for k, v in stats["profile_id_dupliques"].items():
        pb += 1
        print(f"  profile_id dupliqué : {k} ({v} lignes ; aucune ligne fusionnée ni supprimée)")
    for rid, champs in stats["champs_inconnus"]:
        pb += 1
        print(f"  champs inconnus : row_id {rid} : {', '.join(champs)}")
    for rid, attendu, calc in stats["acces_incoherent"]:
        pb += 1
        print(f"  accès incohérent : row_id {rid} : access_eligible = {attendu} dans le dataset, accessible = {calc} dans le moteur")
    for code, cnt in sorted(stats["alertes"].items()):
        pb += 1
        rid, msg = stats["alertes_exemples"][code]
        print(f"  alerte {code} : {cnt} étudiant(s) ; exemple row_id {rid} : {msg}")
    if not pb:
        print("  aucune erreur, aucune donnée problématique détectée")
    print("#" * _LARGEUR_DETAIL)
