# M05/R07 · réutiliser la session navigateur native

Le serveur de lecture documentaire ne demande plus qu’un **adaptateur de route admise** : le module `native_browser_bridge.py` relie une session issue du middleware Hermes au contrôle signé M03 et au cadre local M05. Il n’installe aucun login, filtre réseau, registre d’identités, compte ou droit. Le navigateur n’envoie ni demande à sélectionner, ni destinataire, ni reçu à épingler. Seul l’hôte les détermine pour le bon titulaire.

- Le module ne consomme que le mode cookie navigateur natif avec `auth_required`, liaison de génération Webapp et BasicAuth configuré. Un ancien `request.state.session` n’autorise pas à lui seul : même requête et même génération sont revérifiées avec le fournisseur Hermes et l’autorité du serveur au moment du cadre.
- Refus uniforme si route non admise, session révoquée, génération de navigateur tournée, acteur incorrect ou grant absent. Le vrai retrait du fournisseur Basic après préparation a été observé sur compte fictif ; une rotation de génération masque le résultat même si le fournisseur Basic considère encore le token valide.
- Une source signée M03 ne remplace jamais l’auth du navigateur et inversement. Le dernier tampon est borné et local ; aucun socket ni `await` dans le verrou SQLite. Aucun renvoi automatique si la réception est incertaine.

**Condition d’usage :** sur le **même** gateway admis, brancher le vrai middleware puis fournir au bridge le même verrou que toutes les révocations/remplacements de session ou de credential navigateur et le contrôle de l’ingress privé venant de la configuration du serveur (jamais d’un header de confiance envoyé par le client). `verify_basic` = vérification du fournisseur natif utilisé par ce gateway ; `recheck_generation` = `webapp_sign_in.sign_in_of(request)` uniquement après `applies(request)` et nouveau `check(request)`. Relier la sélection du grant à la provenance fixe du worker. Si des écrivains d’autorité échappent à ce verrou, **ne pas activer ce raccord**, une consultation n’est pas une preuve de révocation linéarisée. Le code ne prouve pas cette propriété d’un hôte configuré ni le trajet réseau. Aucune réouverture de la fenêtre Safari historique.

## Preuve DEV

6/6 à la jonction : fonctions et révocation du fournisseur natif exactes, cookie/génération exacts, identité, Request, équivalent TLS et home **fictifs**, lecture SQLite M03 réelle du banc, aucune écriture de tâche. Pas d’exercice du middleware complet, du réseau privé, du gateway en service ou de Safari iOS. Le point d’appel M03 reste inchangé dans #131 et le paquet local M01 reste un essai indépendant.

Rejouer depuis deux checkouts DEV contenant déjà les pins Git (JARVIS et Hermes). Les commandes n'effectuent aucun fetch :

```sh
work=$(mktemp -d)
mkdir "$work/auth-source"
git -C "$JARVIS_CHECKOUT" archive d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e jarvis/__main__.py jarvis/__init__.py jarvis/authorized_document_reader.py jarvis/authorized_documents.py jarvis/core.py jarvis/daemon.py jarvis/memory.py jarvis/model.py jarvis/supervisor.py dev/m01/document_ed25519.py dev/m04/git_document_fixture.py tests/test_m03_authorized_documents.py | tar -xf - -C "$work"
git -C "$JARVIS_CHECKOUT" archive dot/m05-r07-native-readback-20261217 dev/m05/mobile_readback_response.py dev/m05/lease-readback/render_lease_document_check.py dev/m05/lease-readback/native_release.py dev/m05/lease-readback/test_native_release.py dev/m05/lease-readback/native_browser_bridge.py dev/m05/lease-readback/test_native_browser_bridge.py | tar -xf - -C "$work"
git -C "$JARVIS_CHECKOUT" show 276b565b0a62bccc9672f043a4131dbd591794af:evidence/lot-09/m05-community-20261213/m05_native_auth_probe.py > "$work/auth-source/m05_native_auth_probe.py"
git -C "$HERMES_CHECKOUT" archive 750c82d8c6ea29fe0d431cd71d4baef86692eb64 plugins/dashboard_auth/basic/__init__.py plugins/dashboard_auth/_shared.py hermes_cli/web_server_boundary.py hermes_cli/dashboard_auth/ws_tickets.py hermes_cli/webapp_sign_in.py hermes_cli/browser_credential.py hermes_cli/dashboard_auth/cookies.py | tar -xf - -C "$work/auth-source"
(cd "$work" && PYTHONDONTWRITEBYTECODE=1 python3 -B dev/m05/lease-readback/test_native_browser_bridge.py --source auth-source)
```

Le cadre navigateur porte `Vary: Authorization, Cookie` et `Cache-Control: private, no-store, max-age=0`, sans ETag. Une preuve compagnon [CLI M01 exacte → file M03 → remise signée M05](https://github.com/fahimahmedb/JARVIS/blob/e237e9fa5b68bd3231017c3a3342a04dd52efa9c/dev/m03/evidence/m01-cli-m05-readback.synthetic.json) existe pour le sujet 7/19/14 **distinct**. Elle n’exerce pas ce raccord navigateur et ne se combine pas avec lui pour proclamer un canal actif.
