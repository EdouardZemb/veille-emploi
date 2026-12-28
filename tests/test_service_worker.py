"""Le service worker : la notification qu'il montre, et `pushsubscriptionchange` (E11, décision 13
du plan du lot 3).

Quand le navigateur change l'abonnement, `sw.js` renvoie le nouveau au serveur, en se réabonnant
avec la clé de l'ancien s'il n'en a pas reçu, puis retire l'ancien s'il diffère ; sans l'un ni
l'autre, il ne fait rien, et la prochaine ouverture de la console répare.

Chrome ne déclenche presque jamais l'événement : il s'éprouve sous Node, dans un harnais qui
charge `sw.js` avec un faux `self` (ses écouteurs notés, `skipWaiting` et `clients.claim`
fournis, `registration.pushManager.subscribe` simulé) et un faux `fetch` qui note ses appels. Les
faux abonnements portent `options.applicationServerKey` en `ArrayBuffer`, comme dans Chrome. Sans
Node, ces tests se sautent, ce que `SUITE_COMPLETE=1` interdit (CI).
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path
from urllib.parse import quote

import pytest

from tests.sauts import sauter

SW = Path(__file__).resolve().parents[1] / "src" / "veille" / "static" / "sw.js"
ANCIEN = "https://push.exemple.invalid/ancien"
NOUVEAU = "https://push.exemple.invalid/nouveau"
# Celui que rend le `subscribe` simulé.
REABONNE = "https://push.exemple.invalid/reabonne"
# Une clé publique inventée, de 65 octets comme une clé P-256 non compressée.
CLE = [4, *range(1, 65)]


def _node() -> str | None:
    return shutil.which("node") or shutil.which("node.exe")


pytestmark = pytest.mark.skipif(sauter(lambda: _node() is not None), reason="node absent")

HARNAIS = """
const SCENARIO = %(scenario)s;
const ecouteurs = {};
const appels = [];
const subscribes = [];
const notifications = [];
function abonnement(endpoint, cle) {
  return {
    endpoint,
    options: { userVisibleOnly: true, applicationServerKey: new Uint8Array(cle).buffer },
    toJSON: () => ({ endpoint, expirationTime: null,
                     keys: { p256dh: 'p256dh-' + endpoint, auth: 'auth-' + endpoint } }),
  };
}
const faux = {
  addEventListener: (type, ecouteur) => { ecouteurs[type] = ecouteur; },
  skipWaiting: () => Promise.resolve(),
  clients: { claim: () => Promise.resolve(), matchAll: () => Promise.resolve([]),
             openWindow: () => Promise.resolve(null) },
  registration: {
    showNotification: (titre, options) => {
      notifications.push({ titre, ...options });
      return Promise.resolve();
    },
    pushManager: {
      subscribe: async options => {
        const cle = options.applicationServerKey;
        subscribes.push({ userVisibleOnly: options.userVisibleOnly,
                          type: Object.prototype.toString.call(cle),
                          octets: Array.from(new Uint8Array(cle)) });
        return abonnement(%(reabonne)s, Array.from(new Uint8Array(cle)));
      },
    },
  },
};
const fauxFetch = async (adresse, options = {}) => {
  appels.push({ adresse, methode: options.method || 'GET', credentials: options.credentials || '',
                entetes: options.headers || null,
                corps: options.body === undefined ? null : JSON.parse(options.body) });
  return { ok: true, status: 200, json: async () => ({ ok: true }) };
};
new Function('self', 'fetch', %(source)s)(faux, fauxFetch);
(async () => {
  for (const charge of SCENARIO.pushs || []) {
    let attente = null;
    ecouteurs.push({ data: charge && { json: () => charge },
                     waitUntil(promesse) { attente = promesse; } });
    await attente;
  }
  const evenement = {
    oldSubscription: SCENARIO.ancien
      && abonnement(SCENARIO.ancien.endpoint, SCENARIO.ancien.cle),
    newSubscription: SCENARIO.nouveau
      && abonnement(SCENARIO.nouveau.endpoint, SCENARIO.nouveau.cle),
    attente: null,
    waitUntil(promesse) { this.attente = promesse; },
  };
  let issue = 'pas de waitUntil';
  if (ecouteurs.pushsubscriptionchange) {
    ecouteurs.pushsubscriptionchange(evenement);
    if (evenement.attente) {
      try { await evenement.attente; issue = 'ok'; } catch (e) { issue = String(e); }
    }
  }
  console.log(JSON.stringify({ ecouteurs: Object.keys(ecouteurs), issue, appels, subscribes,
                               notifications }));
})();
"""


def _changer(ancien: dict | None, nouveau: dict | None, pushs: tuple = ()) -> dict:
    """Reçoit ces notifications, lance `pushsubscriptionchange` avec ces deux abonnements, et rend
    ce que le service worker a fait."""
    harnais = HARNAIS % {
        "scenario": json.dumps({"ancien": ancien, "nouveau": nouveau, "pushs": pushs}),
        "reabonne": json.dumps(REABONNE),
        "source": json.dumps(SW.read_text(encoding="utf-8")),
    }
    r = subprocess.run([_node()], input=harnais, capture_output=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    resultat = json.loads(r.stdout)
    assert "pushsubscriptionchange" in resultat["ecouteurs"]
    assert resultat["issue"] == "ok", resultat["issue"]
    return resultat


def _json(endpoint: str) -> dict:
    return {"endpoint": endpoint, "expirationTime": None,
            "keys": {"p256dh": f"p256dh-{endpoint}", "auth": f"auth-{endpoint}"}}


def _renvoi(endpoint: str) -> dict:
    """Le `POST` du nouvel abonnement : sans `Content-Type: application/json`, FastAPI rend 422."""
    return {"adresse": "/api/push/abonnement", "methode": "POST", "credentials": "same-origin",
            "entetes": {"Content-Type": "application/json"}, "corps": _json(endpoint)}


def _retrait(endpoint: str) -> dict:
    return {"adresse": f"/api/push/abonnement?endpoint={quote(endpoint, safe='')}",
            "methode": "DELETE", "credentials": "same-origin", "entetes": None, "corps": None}


def test_un_nouvel_abonnement_est_renvoye_puis_l_ancien_retire():
    resultat = _changer({"endpoint": ANCIEN, "cle": CLE}, {"endpoint": NOUVEAU, "cle": CLE})
    assert resultat["appels"] == [_renvoi(NOUVEAU), _retrait(ANCIEN)]
    assert resultat["subscribes"] == []


def test_sans_nouvel_abonnement_le_service_worker_se_reabonne_avec_la_cle_d_avant():
    """La clé de l'ancien, un `ArrayBuffer`, passe telle quelle à `subscribe` : un code qui la
    traiterait en chaîne base64url (`atob`) lèverait."""
    resultat = _changer({"endpoint": ANCIEN, "cle": CLE}, None)
    assert resultat["subscribes"] == [
        {"userVisibleOnly": True, "type": "[object ArrayBuffer]", "octets": CLE}]
    assert resultat["appels"] == [_renvoi(REABONNE), _retrait(ANCIEN)]


def test_le_meme_abonnement_n_est_pas_retire():
    resultat = _changer({"endpoint": NOUVEAU, "cle": CLE}, {"endpoint": NOUVEAU, "cle": CLE})
    assert resultat["appels"] == [_renvoi(NOUVEAU)]


def test_sans_rien_a_renvoyer_le_service_worker_ne_fait_rien():
    resultat = _changer(None, None)
    assert resultat["appels"] == []
    assert resultat["subscribes"] == []


def _notifications(*pushs: dict | None) -> list[dict]:
    return _changer(None, None, pushs)["notifications"]


def test_une_notification_ne_remplace_que_celle_du_meme_ecran():
    """L'offre annoncée le matin reste dans le volet quand une autre arrive à midi. Deux résumés
    ouvrent la même file : le dernier suffit."""
    matin, midi, encore, resume, dernier, sans_adresse = _notifications(
        {"titre": "a", "corps": "", "url": "/?offre=1"},
        {"titre": "b", "corps": "", "url": "/?offre=2"},
        {"titre": "a", "corps": "", "url": "/?offre=1"},
        {"titre": "c", "corps": "", "url": "/?filtre=nouveau"},
        {"titre": "d", "corps": "", "url": "/?filtre=nouveau"},
        None)
    assert matin["tag"] == encore["tag"] != midi["tag"]
    assert resume["tag"] == dernier["tag"]
    assert len({n["tag"] for n in (matin, midi, resume, sans_adresse)}) == 4
    # Un remplacement sonne quand même, et chacune ouvre son écran.
    assert all(n["renotify"] is True for n in (matin, midi, resume))
    assert [n["data"]["url"] for n in (midi, resume, sans_adresse)] == [
        "/?offre=2", "/?filtre=nouveau", "/"]


def test_l_icone_de_la_barre_d_etat_est_transparente():
    """Android n'en garde que la transparence : l'icône opaque de l'application y faisait un
    carré plein."""
    (notification,) = _notifications({"titre": "a", "corps": "", "url": "/"})
    brut = (SW.parents[1] / notification["badge"].lstrip("/")).read_bytes()
    largeur, hauteur, profondeur, couleur = struct.unpack(">IIBB", brut[16:26])
    # Gris et transparence, huit bits, un seul bloc de données, aucune ligne filtrée.
    assert (largeur, hauteur, profondeur, couleur) == (96, 96, 8, 4)
    debut = brut.index(b"IDAT")
    taille = struct.unpack(">I", brut[debut - 4:debut])[0]
    lignes = zlib.decompress(brut[debut + 4:debut + 4 + taille])
    pas = 1 + 2 * largeur
    assert not any(lignes[::pas])
    alphas = [a for y in range(hauteur) for a in lignes[y * pas + 2:(y + 1) * pas:2]]
    assert alphas[0] == alphas[largeur - 1] == 0
    assert 0.15 < sum(a > 200 for a in alphas) / len(alphas) < 0.6
