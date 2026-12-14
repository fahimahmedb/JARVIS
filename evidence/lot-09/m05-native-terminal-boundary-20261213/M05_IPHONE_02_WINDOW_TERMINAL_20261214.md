# M05 — essai privé 02 consommé : ouverture, authentification et fermeture réelles

Admission OWNER #7697051722, préparation #7697426340 / 5de8cc73f366faaf0e7d94e4b748497472e1b5a7. Main observé 01936fb15b53f449ec2be19849f7005cd8006df6 ; candidat exact d753f9ee2dc61e26bb66ffa2251eb6508a4980f5 blob 8e540054694828011fcd465528c609f49d30cb72. OWNER a exécuté --owner-run via son SSH personnel après une erreur de cible Mac sans exécution Oracle ; lecture intermédiaire PID856766 avait attesté identité 02 non consommée. Trace OWNER : quatre PASS de staging, unité jarvis-m05-gateway-w4bxzg53.service. PID859022 a observé CONSUMED=true, terminal absent, Foreground présent ; URL privée communiquée au seul OWNER, non archivée ici. OWNER répond « C'est bon » après transmission du lien. Ce témoignage non détaillé ne suffit pas à établir les éléments effectivement rendus dans Safari.

## PASS_SCOPE_M05_PRIVATE_WINDOW_AUTH_AND_CLOSURE
Terminal root de l'identité 02 présent, SHA256 b2d48fad7132915c8d3e7b5ad1d3669e9d9c16f098d8e6a5607cec05119e4e2b. PID861341 exit0 : attempted=true, window_opened=true, transport_closed_verified=true, cleanup=true, native_fixture_terminal=true, safari_ui_verified=false. PID861369 exit0 : même SHA vérifié, cleanup_attempt_error=false, native_auth_event_delta login_success=1 logout=0 session_rejected=0. L'authentification réelle est attestée ; pas de déconnexion volontaire ni refus de session observés dans ce delta. Le témoin Safari détaillé reste dû. Contrôles indépendants postérieurs : Serve et Funnel vides, ShieldsUp=true, aucune écoute 443, 0 unité JARVIS active, marqueur CONSUMED01 pin exact. CONSUMED02=true, ne pas rejouer ni réinitialiser. Aucun nouveau droit, projet réel, ouverture permanente ou dépense additionnelle engagée. Les critères C01/C10 complets, INT/N4/N5 et raccords autorité réelle restent non déclarés qualifiés. F21/F22 PARK. Aucun main/ETAT, Work/Codex/automation.

Prochaine action : demander uniquement au propriétaire ce qu'il a effectivement vu dans Safari (écran de connexion ou interface de consultation et contenu), sans secret ni nouveau chargement. Consommer cette observation au regard du contrat M05, ne pas extrapoler à un refus ou logout non observé. Libérer le créneau hôte M05 : aucun nouveau lancement.

## Terminaux primaires
### PID 861341

```
[Reading last 11 lines (total: 11 lines)]

CONSUMED02 True TERMINAL02 True
TERMINAL_SHA256 b2d48fad7132915c8d3e7b5ad1d3669e9d9c16f098d8e6a5607cec05119e4e2b
TERMINAL_KEYS ['attempted', 'cleanup', 'cleanup_attempt_error', 'native_fixture_terminal', 'observations', 'safari_ui_verified', 'transport_closed_verified', 'window_opened']
VERDICTS {'attempted': True, 'window_opened': True, 'transport_closed_verified': True, 'cleanup': True, 'native_fixture_terminal': True, 'safari_ui_verified': False}
OBSERVATIONS_NUMERIC {}
serve RC 0 EMPTY True
funnel RC 0 EMPTY True
SHIELDS_UP True
PORT443_CLOSED True
JARVIS_ACTIVE_COUNT 0 RC 0
CONSUMED01_PIN True
✅ Process completed with exit code 0 (runtime: 0.10s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```

### PID 861369

```
[Reading last 3 lines (total: 3 lines)]

CLEANUP_ATTEMPT_ERROR False
AUTH_EVENT_DELTA {'login_success': 1, 'logout': 0, 'session_rejected': 0}
OBS_KEYS ['native_auth_event_delta']
✅ Process completed with exit code 0 (runtime: 0.06s)

[executed on device: quant-p0-targer (8ceea4d9-4c05-4e47-8030-07f293642676)]
```
