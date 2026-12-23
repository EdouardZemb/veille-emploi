"""Les avertissements de `veille config verifier` : ce qui ne sert à rien se dit, sans bloquer.

Un avertissement n'est jamais un refus : `VERIFIER_CONFIG` tourne à chaque déploiement, et une
clé mal tapée ou un accent perdu ne doit pas arrêter la console.
"""

from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path

import pytest
import yaml

from veille import cli, config, schema_config

RACINE = Path(__file__).resolve().parent.parent
EXEMPLE = RACINE / "exemple"


@pytest.fixture
def copie(tmp_path) -> Path:
    destination = tmp_path / "copie"
    shutil.copytree(EXEMPLE, destination)
    return destination


def _modifier(dossier: Path, changement, nom: str = "criteres.yaml") -> None:
    chemin = dossier / nom
    brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    changement(brut)
    chemin.write_text(yaml.safe_dump(brut, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _pour(dossier: Path, changement, nom: str = "criteres.yaml") -> list[str]:
    _modifier(dossier, changement, nom)
    return schema_config.avertissements(dossier)


# --- Rien à dire ------------------------------------------------------------


def test_l_exemple_ne_donne_aucun_avertissement():
    assert schema_config.avertissements(EXEMPLE) == []


def test_les_extraits_de_la_documentation_ne_donnent_aucun_avertissement():
    """Une clé documentée est une clé connue : la documentation et la liste vont ensemble."""
    texte = (RACINE / "docs" / "CRITERES.md").read_text(encoding="utf-8")
    lus = 0
    for bloc in re.findall(r"^```yaml\n(.*?)^```", texte.replace("\r\n", "\n"), re.S | re.M):
        try:
            brut = yaml.safe_load(bloc.replace(", ...]", "]").replace(", …]", "]"))
        except yaml.YAMLError:
            continue
        # Un extrait indenté, sans sa section, ne se rattache à rien.
        if not isinstance(brut, dict) or not set(brut) <= set(schema_config.CRITERES.cles):
            continue
        lus += 1
        assert schema_config.ecarts(brut, schema_config.CRITERES, "criteres.yaml") == [], bloc
    assert lus >= 10, "la plupart des extraits doivent être lus"


# --- Les clés inconnues -----------------------------------------------------


def test_une_cle_mal_tapee_est_nommee_avec_la_cle_proche(copie):
    def changer(c):
        c["atouts"]["accessibilite"]["formul"] = c["atouts"]["accessibilite"].pop("formule")

    assert _pour(copie, changer) == [
        "criteres.yaml : atouts.accessibilite.formul : clé inconnue, sans effet "
        "(clé proche : formule)"]


@pytest.mark.parametrize("changer,chemin", [
    (lambda c: c.update(scorin={}), "scorin"),
    (lambda c: c["familles"]["test_fonctionnel"].update(formule={}),
     "familles.test_fonctionnel.formule"),
    (lambda c: c["zones"]["zone_proche"].update(acess="quotidien"), "zones.zone_proche.acess"),
    (lambda c: c["geographie"].update(teletravail_motifs=["x"]), "geographie.teletravail_motifs"),
    (lambda c: c["geographie"]["lieux_imprecis"]["larges"].update(poid=1),
     "geographie.lieux_imprecis.larges.poid"),
    (lambda c: c["langues"]["allemand_exige"].update(eliminatoir=True),
     "langues.allemand_exige.eliminatoir"),
    (lambda c: c["eliminatoires"]["automatisme_industriel"]["sauf_si"].update(famille=True),
     "eliminatoires.automatisme_industriel.sauf_si.famille"),
    (lambda c: c["salaire"]["france"].update(planché=1), "salaire.france.planché"),
    (lambda c: c["salaire"].update(allemagne={"plancher": 1}), "salaire.allemagne"),
    (lambda c: c["langue_annonce"].update(allemand={}), "langue_annonce.allemand"),
    (lambda c: c["atouts"]["domaine_logistique"]["poids_par_pays"].update(luxembourg=3),
     "atouts.domaine_logistique.poids_par_pays.luxembourg"),
    (lambda c: c["affirmations_refusees"][1].update(motif="x"), "affirmations_refusees[1].motif"),
    (lambda c: c["entretien"]["declencheurs"][0].update(raison="x"),
     "entretien.declencheurs[0].raison"),
    (lambda c: c["scoring"].update(seuil_plancher=15), "scoring.seuil_plancher"),
    (lambda c: c.update(zone_inconnue_poids=-12), "zone_inconnue_poids"),
    (lambda c: c["contrat"].update({68: 1}), "contrat.68"),
])
def test_une_cle_inconnue_se_dit_a_chaque_niveau(changer, chemin, copie):
    trouves = _pour(copie, changer)
    assert len(trouves) == 1, trouves
    assert trouves[0].startswith(f"criteres.yaml : {chemin} : clé inconnue")


def test_les_noms_libres_ne_sont_pas_des_cles_inconnues(copie):
    """Une famille, un atout, une zone, un contexte, un pays portent le nom qu'on veut."""
    def changer(c):
        c["familles"]["a_moi"] = {"libelle": "À moi", "poids": 1, "motifs": ["zzz"]}
        c["zones"]["ailleurs"] = {"libelle": "Ailleurs", "poids": 1, "acces": "hybride",
                                  "motifs": ["zzz"]}
        c["geographie"]["pays"]["autriche"] = ["wien"]
        c["geographie"]["lieux_imprecis"]["autres"] = {"poids": 0, "motifs": ["tyrol"]}

    assert _pour(copie, changer) == []


def test_le_profil_reste_libre_sauf_une_cle_presque_connue(copie):
    """Le profil se lit par la personne : ses notes n'avertissent pas, une faute de frappe si."""
    def changer(c):
        c["profil"]["permis"] = "B"
        c["profil"]["nom_fichir"] = c["profil"].pop("nom_fichier")

    trouves = _pour(copie, changer)
    assert len(trouves) == 1, trouves
    assert "profil.nom_fichir" in trouves[0] and "nom_fichier" in trouves[0]


# --- La forme et les valeurs ------------------------------------------------


@pytest.mark.parametrize("changer,chemin,attendu", [
    (lambda c: c["atouts"]["accessibilite"].update(formule="les tests"),
     "atouts.accessibilite.formule", "une table est attendue"),
    (lambda c: c["atouts"]["domaine_logistique"].update(champs="titre"),
     "atouts.domaine_logistique.champs", "une liste est attendue"),
    (lambda c: c["langues"]["allemand_exige"].update(mise_en_attente="non"),
     "langues.allemand_exige.mise_en_attente", "true ou false est attendu"),
    (lambda c: c["atouts"]["outils_test"].update(plafond="15"),
     "atouts.outils_test.plafond", "un nombre est attendu"),
    (lambda c: c["contrat"].update(cdi_bonus=True), "contrat.cdi_bonus", "un nombre est attendu"),
    (lambda c: c["familles"]["test_fonctionnel"].update(libelle=None),
     "familles.test_fonctionnel.libelle", "un texte est attendu"),
    (lambda c: c["geographie"].update(suisse_teletravail_complet="ecartr"),
     "geographie.suisse_teletravail_complet", "signaler, ecarter ou ignorer"),
    (lambda c: c["zones"]["zone_proche"].update(acces="quotidient"),
     "zones.zone_proche.acces", "quotidien ou hybride"),
    (lambda c: c["atouts"]["domaine_logistique"].update(champs=["titre", "entreprise"]),
     "atouts.domaine_logistique.champs[1]", "titre, employeur"),
    (lambda c: c["langues"]["allemand_exige"].update(exigence="alemand"),
     "langues.allemand_exige.exigence", "allemand"),
    (lambda c: c["langues"]["allemand_exige"].update(valeurs=["courant", "bilingue"]),
     "langues.allemand_exige.valeurs[1]", "natif"),
    (lambda c: c["atouts"]["accessibilite"].update(ignorer_contextes=["recrutements"]),
     "atouts.accessibilite.ignorer_contextes[0]", "contextes_ignores"),
])
def test_une_valeur_sans_effet_ou_mal_formee_se_dit(changer, chemin, attendu, copie):
    trouves = _pour(copie, changer)
    assert len(trouves) == 1, trouves
    assert trouves[0].startswith(f"criteres.yaml : {chemin} : ")
    assert attendu in trouves[0]


def test_les_champs_d_un_atout_et_d_un_eliminatoire_n_ont_pas_les_memes_noms(copie):
    """Le contrat se nomme `contrat` pour un atout, `type_contrat` pour un éliminatoire."""
    def bons(c):
        c["atouts"]["domaine_logistique"]["champs"] = ["contrat"]
        c["eliminatoires"]["astreinte"]["champs"] = ["type_contrat"]

    def inverses(c):
        c["atouts"]["domaine_logistique"]["champs"] = ["type_contrat"]
        c["eliminatoires"]["astreinte"]["champs"] = ["contrat"]

    assert _pour(copie, bons) == []
    assert len(_pour(copie, inverses)) == 2


def test_un_atout_dit_non_mis_en_avant_n_avertit_pas(copie):
    """`false` est admis par la vérification : ce n'est pas une table mal formée."""
    assert _pour(copie, lambda c: c["atouts"]["contexte_mobile"].update(mis_en_avant=False)) == []


@pytest.mark.parametrize("changer,chemin", [
    (lambda c: c["zones"]["zone_proche"].update(acces=None), "zones.zone_proche.acces"),
    (lambda c: c["langues"]["allemand_exige"].update(exigence=""),
     "langues.allemand_exige.exigence"),
])
def test_une_valeur_laissee_vide_se_dit_vide(changer, chemin, copie):
    trouves = _pour(copie, changer)
    assert len(trouves) == 1, trouves
    assert trouves[0].startswith(f"criteres.yaml : {chemin} : valeur vide : ")


def test_un_eliminatoire_peut_chercher_dans_tout_texte_de_l_offre(copie):
    """`scoring._texte_des_champs` lit n'importe quel attribut texte."""
    assert _pour(copie, lambda c: c["eliminatoires"]["astreinte"].update(
        champs=["texte_complet", "source", "url", "salaire_devise"])) == []
    assert len(_pour(copie, lambda c: c["eliminatoires"]["astreinte"].update(
        champs=["salaire_min"]))) == 1


def test_un_contexte_a_ignorer_ne_sert_a_rien_a_cote_de_champs(copie):
    """`scoring._regle_atouts` ne retire aucune phrase quand `champs` restreint la recherche."""
    assert _pour(copie, lambda c: c["atouts"]["domaine_logistique"].update(
        ignorer_contextes=["recrutement"])) == [
        "criteres.yaml : atouts.domaine_logistique.ignorer_contextes : "
        "sans effet quand champs est posé"]


def test_une_cle_sur_deux_lignes_tient_en_une_ligne(copie):
    trouves = _pour(copie, lambda c: c.update({"zz\nzz": 1}))
    assert len(trouves) == 1 and "\n" not in trouves[0]


def test_un_texte_ne_s_affiche_pas_en_entier_dans_l_avertissement(copie):
    """Une valeur mal formée est une donnée de l'instance : son chemin suffit."""
    trouves = _pour(copie, lambda c: c["atouts"]["accessibilite"].update(formule="zzsecret"))
    assert trouves and "zzsecret" not in " ".join(trouves)


# --- sources.yaml -----------------------------------------------------------


@pytest.mark.parametrize("changer,chemin", [
    (lambda s: s.update(arbeitno={}), "arbeitno"),
    (lambda s: s["arbeitnow"].update(mot_cles=["x"]), "arbeitnow.mot_cles"),
    (lambda s: s["courriel"].update(mode="expediteur"), "courriel.mode"),
    (lambda s: s["france_travail"].update(actif="non"), "france_travail.actif"),
    (lambda s: s["france_travail"]["recherches"][0].update(plafon=3),
     "france_travail.recherches[0].plafon"),
    (lambda s: s.update(rss=[{"cle": "a", "url": "https://a.invalid", "lieu": "x"}]),
     "rss[0].lieu"),
    (lambda s: s["enrichissement"].update(domaine_autorises=["x"]),
     "enrichissement.domaine_autorises"),
])
def test_sources_yaml_est_controle_aussi(changer, chemin, copie):
    trouves = _pour(copie, changer, "sources.yaml")
    assert len(trouves) == 1, trouves
    assert trouves[0].startswith(f"sources.yaml : {chemin} : ")


def test_les_parametres_d_une_recherche_france_travail_sont_libres(copie):
    """Ils partent tels quels à l'API : la console n'en connaît pas la liste."""
    assert _pour(copie, lambda s: s["france_travail"]["recherches"][0].update(
        commune="68297", distance=20), "sources.yaml") == []


@pytest.mark.parametrize("contenu", ["", "rss:\n", "france_travail:\ncourriel:\n"])
def test_une_section_vide_de_sources_yaml_n_avertit_pas(contenu, copie):
    (copie / "sources.yaml").write_text(contenu, encoding="utf-8")
    assert schema_config.avertissements(copie) == []


def test_une_option_de_flux_laissee_vide_vaut_absente(copie):
    assert _pour(copie, lambda s: s.update(rss=[{
        "cle": "a", "url": "https://a.invalid", "employeur_fixe": None, "employeur_motif": None,
        "lieu_motif": None, "titre_nettoyage": None}]), "sources.yaml") == []


def test_sans_sources_yaml_rien_a_dire(copie):
    (copie / "sources.yaml").unlink()
    assert schema_config.avertissements(copie) == []


# --- Les accents ------------------------------------------------------------


@pytest.mark.parametrize("changer,chemin,mot", [
    (lambda c: c["familles"]["recette_donnees"].update(libelle="Recette des donnees"),
     "familles.recette_donnees.libelle", "donnees"),
    (lambda c: c["familles"]["recette_donnees"].update(libelle="Donnees et recette"),
     "familles.recette_donnees.libelle", "Donnees"),
    (lambda c: c["atouts"]["accessibilite"]["formule"].update(fr="la qualite"),
     "atouts.accessibilite.formule.fr", "qualite"),
    (lambda c: c["familles"]["test_fonctionnel"]["formule_cv"].update(fr="la qualite"),
     "familles.test_fonctionnel.formule_cv.fr", "qualite"),
    (lambda c: c["langue_annonce"]["de"].update(motif="langue non maitrisee, interet"),
     "langue_annonce.de.motif", "interet"),
    (lambda c: c["entretien"]["declencheurs"][0].update(pourquoi="ton experience"),
     "entretien.declencheurs[0].pourquoi", "experience"),
    (lambda c: c["atouts"]["accessibilite"]["mis_en_avant"].update(titre="La qualite"),
     "atouts.accessibilite.mis_en_avant.titre", "qualite"),
])
def test_un_libelle_sans_accents_avertit(changer, chemin, mot, copie):
    trouves = _pour(copie, changer)
    assert trouves == [f"criteres.yaml : {chemin} : paraît privé de ses accents ({mot})"]


def test_ni_les_motifs_ni_les_formules_anglaises_n_avertissent(copie):
    def changer(c):
        c["familles"]["test_fonctionnel"]["motifs"].append("qualite des donnees")
        c["familles"]["test_fonctionnel"]["formule_cv"]["en"] = "hands-on experience"
        c["entretien"]["declencheurs"][0]["cle_section"] = "ton experience"

    assert _pour(copie, changer) == []


def test_un_mot_juste_sans_accent_n_avertit_pas(copie):
    assert _pour(copie, lambda c: c["entretien"]["declencheurs"][0].update(
        pourquoi="l'employeur publie ses outils, le salaire plafonne")) == []


def test_un_accent_decompose_reste_un_accent(copie):
    """« é » écrit en deux caractères (macOS) n'est pas un « e » nu."""
    decompose = unicodedata.normalize("NFD", "Qualité des données")
    assert _pour(copie, lambda c: c["familles"]["recette_donnees"].update(
        libelle=decompose)) == []


# --- La commande ------------------------------------------------------------


def test_un_dossier_qui_n_a_que_des_avertissements_reste_sain(capsys, copie):
    _modifier(copie, lambda c: c.update(scorin={}))
    _modifier(copie, lambda s: s.update(arbeitno={}), "sources.yaml")
    assert cli.principal(["config", "verifier", str(copie)]) == 0
    sortie = capsys.readouterr()
    assert sortie.out.strip() == "sain"
    lignes = sortie.err.splitlines()
    assert len(lignes) == 2
    assert all(ligne.startswith("avertissement : ") for ligne in lignes)


def test_un_refus_reste_un_refus_et_n_est_pas_repete(capsys, copie):
    def changer(c):
        c["familles"]["test_fonctionnel"]["poids"] = "24"
        c["scorin"] = {}

    _modifier(copie, changer)
    assert cli.principal(["config", "verifier", str(copie)]) == 2
    sortie = capsys.readouterr()
    assert sortie.out == ""
    lignes = [x for x in sortie.err.splitlines() if "test_fonctionnel.poids" in x]
    assert len(lignes) == 1 and not lignes[0].startswith("avertissement")
    assert "avertissement : criteres.yaml : scorin" in sortie.err


def test_un_refus_ne_tait_que_son_propre_chemin(copie):
    """Le dossier peut porter le nom d'une clé : seul le chemin refusé se tait."""
    _modifier(copie, lambda c: c.update(copie={}))
    refus = [f"{copie / 'criteres.yaml'} : version absente (versions connues : 1)"]
    trouves = schema_config.avertissements(copie, refus)
    assert len(trouves) == 1 and trouves[0].startswith("criteres.yaml : copie : ")


def test_une_section_refusee_par_ce_qui_lui_manque_n_est_pas_repetee(copie):
    _modifier(copie, lambda c: c.update(scoring=[]))
    refus = config.verifier_dossier(copie)
    assert any("scoring.seuil_interessant" in r for r in refus)
    assert schema_config.avertissements(copie, refus) == []


def test_un_refus_sur_un_nom_voisin_ne_tait_rien(copie):
    """`mobile-web` commence comme `mobile` : le refus de l'un ne vaut pas pour l'autre."""
    _modifier(copie, lambda c: c["atouts"].update(
        {"mobile": "x", "mobile-web": {"motifs": "x"}}))
    refus = config.verifier_dossier(copie)
    assert any("atouts.mobile-web.motifs" in r for r in refus)
    assert "criteres.yaml : atouts.mobile : une table est attendue" in \
        schema_config.avertissements(copie, refus)


def test_un_refus_sous_une_cle_inconnue_ne_la_tait_pas(copie):
    _modifier(copie, lambda c: c.update(zzz={"motifs": "x"}))
    refus = config.verifier_dossier(copie)
    assert any("zzz.motifs" in r for r in refus)
    assert schema_config.avertissements(copie, refus) == [
        "criteres.yaml : zzz : clé inconnue, sans effet"]


@pytest.mark.parametrize("nom", ["criteres.yaml", "sources.yaml"])
def test_une_etiquette_yaml_mal_employee_est_un_refus(nom, capsys, copie):
    with (copie / nom).open("a", encoding="utf-8") as f:
        f.write("\nzz: !!timestamp x\n")
    assert cli.principal(["config", "verifier", str(copie)]) == 2
    assert f"{nom} : illisible (AttributeError)" in capsys.readouterr().err


@pytest.mark.parametrize("nom", ["criteres.yaml", "sources.yaml"])
def test_une_date_impossible_est_un_refus(nom, capsys, copie):
    """PyYAML lève ValueError sur `2026-02-30` : la commande le dit, elle ne tombe pas."""
    with (copie / nom).open("a", encoding="utf-8") as f:
        f.write("\nzz: 2026-02-30\n")
    assert cli.principal(["config", "verifier", str(copie)]) == 2
    assert f"{nom} : illisible (ValueError)" in capsys.readouterr().err


@pytest.mark.parametrize("contenu", ["a: [", "- 1\n", "texte\n"])
def test_un_fichier_illisible_ne_donne_que_le_refus(contenu, capsys, copie):
    (copie / "criteres.yaml").write_text(contenu, encoding="utf-8")
    assert cli.principal(["config", "verifier", str(copie)]) == 2
    assert "avertissement" not in capsys.readouterr().err


def test_un_controle_qui_tombe_le_dit_sans_faire_tomber_la_commande(capsys, monkeypatch, copie):
    def tombe(*_a, **_k):
        raise RuntimeError("panne")

    monkeypatch.setattr(schema_config, "ecarts", tombe)
    assert cli.principal(["config", "verifier", str(copie)]) == 0
    sortie = capsys.readouterr()
    assert sortie.out.strip() == "sain"
    assert "n'ont pas pu tourner (RuntimeError)" in sortie.err


def test_verifier_dossier_ne_rend_pas_les_avertissements(copie):
    """Les autres lecteurs de `verifier_dossier` n'y voient que des refus."""
    _modifier(copie, lambda c: c.update(scorin={}))
    assert config.verifier_dossier(copie) == []


# --- La liste des clés suit le code -----------------------------------------


def test_chaque_cle_connue_est_encore_lue_par_le_code():
    """Une clé que plus aucun module ne lit est sans effet : elle quitte la liste. Simple
    recherche dans le texte : une clé commune (`libelle`) y paraît tant qu'une section la lit."""
    code = "\n".join(f.read_text(encoding="utf-8")
                     for f in sorted((RACINE / "src" / "veille").rglob("*.py"))
                     if f.name != "schema_config.py")
    orphelines = sorted(cle for cle in schema_config.cles_connues()
                        if not re.search(rf"[\"']{re.escape(cle)}[\"']", code))
    assert orphelines == []
