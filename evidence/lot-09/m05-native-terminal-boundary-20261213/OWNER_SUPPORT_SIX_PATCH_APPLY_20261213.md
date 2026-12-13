# M05 — appui indépendant, application Git réelle des six patches
13 décembre 2026. Lot explicitement pris dans #21 7679346959, sans transfert de titularité. Base M05 16e3dca11660a23dee8b364130c15dcb7853117c ; Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Reçu préalable STATUS_ROUTER_RECEIPT.md f9912a7a962088547b298ed2a78df5676203a59f.

Mac facultatif, sessions DC vides au relevé, scratch privé /tmp/jarvis-m05-support.8zBYf9Jt, créé PID31947, Python3.13.7 et Git2.37.1. Aucune charge ARM, aucune modification checkout ni installation. Première tentative de collecte interrompue avant transfert : SHA du chat_ws dans le log historique 6d5b5d30ae0cc277dc0e3b8f9f59472265d8e9ea tronqué/erroné ; source exacte relue au commit Hermes, correction du pin à 015d2d6816bd8b6c641e1add7d1075f6371f0702. Aucune source modifiée. Transfert par deux appels DC terminaux PID31974/31991 ; chaque fichier rehash Git avant création exclusive.

Pins source :
- web_server_surface.py 9d16817952d0e4e95a19bdcda94690bb17d2fabe
- web_server.py c9207e04e78150090a0724f39a026b362f276a49
- web_routers/chat_ws.py 015d2d6816bd8b6c641e1add7d1075f6371f0702
- web_routers/webapp.py 6b48560c931271f14262d4fd0a8f18f053952634
- web_server_chat.py 692afdbdc1231afc9fd6806f3ed30da836c85b90
Pins des patches dans l'ordre : candidate 8ba7ae45006ec02bac296cd0317a5b6c0e82d394 ; admin_router 9284c4f66528c8b9ba4f32fa56566f1c3b9013b5 ; ws_scope 486d117e84c6312ca688003df1a43cb95c04ee21 ; legacy_sidecar 277b001fca421b16011acec8e7c958d8ea5e4144 ; host_maintenance ab2ea4ee00316cc59802e335c4ad6d35892d4a16 ; status_router f01484c3f3e8bd04e6b969765f563a4efbbf261b.

Test exécuté : git init -q dans scratch, rehash des onze entrées, pour chacun des six patches git apply --check puis git apply. Comparaison des cinq blobs résultants aux attendus historiques et nouveau pin server du reçu ; compile(read_bytes(), path, "exec") avec Python -I -B. Puis git apply --check -R / git apply -R du sixième, contrôle exact du blob précédent 7811457b616aa3ac0ba7e76b4bfddd2c3c52b123, application à nouveau et contrôle exact du nouveau blob. Suppression du seul scratch créé. Sortie primaire DC (shell PID32010) :
```
TEST_PID 32025 PYTHON 3.13.7
PASS_INPUT_PINS 11
APPLIED candidate.patch
APPLIED admin_router.patch
APPLIED ws_scope.patch
APPLIED legacy_sidecar.patch
APPLIED host_maintenance.patch
APPLIED status_router.patch
COMPILED 93c296acb54a99339a28bcd22b70f063c10b546d hermes_cli/web_server_surface.py
COMPILED 679796e40bb657b2d4ada153561c656af390f572 hermes_cli/web_server.py
COMPILED 1752195af6db7f07db439e1d282b9831b4dd6e09 hermes_cli/web_routers/chat_ws.py
COMPILED 982e90012311ce27bf5677c4b45f093d2f9c362c hermes_cli/web_routers/webapp.py
COMPILED 803d142dc84c072f57b90180824712976576059c hermes_cli/web_server_chat.py
PASS_REVERSE_SIXTH_PATCH_EXACT_PRIOR
PASS_REAPPLY_EXACT
PASS_SCOPE_SIX_PATCH_GIT_APPLY_COMPILE_AND_ROLLBACK_ONLY
SCRATCH_CLEANED
VERIFY_EXIT=0
```
PASS DEV uniquement, six patches applicables, cinq modules compilables, sixième retour arrière exact. Le challenge du pin erroné a été détecté avant staging. Ne pas rejouer ce contrôle à sujet inchangé. Aucun import des modules, serveur, modèle, route, authentification, STOP, admission, iPhone ou restauration réelle démontrés. M05 peut passer directement au raccord natif autorisé avec M03/M04 et les cinq pins ci-dessus ; aucune promotion. Aucun coût additionnel ni opération restante.
