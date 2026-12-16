# M06 — consommation R08 : corrélation et provenance du retour
Relais High 16 décembre 2026. Verdict : PASS_SCOPE_M06_FEEDBACK_PAYLOAD_BOUNDARY_2_OF_2 / REUSE_R08_ORDERED_CORRELATION_TERMINAL / BLOCK_CONSUMER_ADOPTION_WITHOUT_OBSERVATION_BINDING / NO_CHANGE_REQUIRED_TO_SCOPED_R08_CANDIDATE.
## Identité / non-duplication
Main observé ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03 ; MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224 ; AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. Rôle M06 uniquement ; recovery, autonomous-execution et evidence-validation lus. Connecteur pull/push/admin=true ; aucun droit runtime déduit. Ancien fil physique UNKNOWN ; branches M06 4911a87eee7454f24a86790d12d7f2c53265ceca (reporting M02) et b447755826f8dd3ec2d973a779c438339c199fec (expiry) terminaux sur leurs scopes, non rejoués. Recherche feedback-identity avant écriture : seule branche R08. Branche evidence-only distincte ; pas de main/ETAT.
## Sujet / preuve consommée
R08 support/r08-feedback-identity-relay1436-20261216 @ d26d13f25697dc37d35d4412f94e1aff39670de1. PLAN blob d86afd0631b8b4235506e35fe41428db7a9ea735, regime.py 8f01305b3d1399f5fe060abb5cfa037061e800b3, feedback_identity.py 74beda5a237e8f8457b93f775cca10c90ee2582b, test_feedback_identity.py 686a893a8ab88b190fc525d2925b10f1969edc02, terminal.log 217d27a31ee3d76260b6c9edb73569adf4a33603. Plan, sources, tests et diff terminal lus. Terminal producteur rapporte 1092 séquences, 6015 pas, 6015 mauvais epochs, 4923 anciens identifiants, gardes 15/15, exit0 ; réemploi de ce résultat rapporté, pas rejeu. Il indique explicitement unicité epoch externe et absence de persistance/authentification. Le terminal ne lie pas les hashes du wrapper et du test effectivement exécutés ; custody complète UNKNOWN.
## Challenge M06 local, distinct
Critère avant exécution : vérifier si une identité courante correcte suffit à prouver la valeur de retour réellement observée. Trois retours -2 puis, sur le quatrième, oracle synthétique +10 versus valeur contradictoire -1 portant l'identité courante. Deux mondes de fixture, epochs distincts. Aucune donnée réelle. Sources recopiées en scratch temporaire et Git hash-object concordants avant/après, aucune exécution du runner R08. CPython 3.13.5, env vide sauf PATH, -I -B -S. Première invocation avec chemin interpréteur inexistant : exit127, aucun test exécuté ; correction minimale par command -v python3. Deuxième invocation exit0. Script exact (Git blob cceef4966efbabc7ca03943ca73e9ea5828f62e3) :
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from feedback_identity import BoundAdviser

def prime(epoch):
    a = BoundAdviser(epoch)
    for _ in range(3):
        ident, active = a.decide()
        assert active
        a.complete(ident, -2)
    return a

def state(a):
    return (a.sequence, a.pending, tuple(a.adviser.history), a.adviser.cooldown, a.adviser.probe, a.adviser.pending)

a = prime('fixture-conflicting-payload')
reference = prime('fixture-reference')
ident, active = a.decide()
ref_ident, ref_active = reference.decide()
assert active and ref_active
# Both utility values are legitimate integers, but only +10 is the fixture's oracle.
a.complete(ident, -1)
reference.complete(ref_ident, 10)
before = state(a)
try:
    a.complete(ident, 10)
except ValueError:
    assert state(a) == before
else:
    raise AssertionError('late correction should be refused')
print('PASS same_current_identity_accepts_conflicting_payload_then_refuses_correction; no mutation on late rejection')
print('observed_history=', tuple(a.adviser.history), 'cooldown=',a.adviser.cooldown)
print('reference_history=', tuple(reference.adviser.history), 'cooldown=',reference.adviser.cooldown)
assert a.adviser.cooldown == 3 and reference.adviser.cooldown == 0
assert a.decide()[1] is False and reference.decide()[1] is True
print('PASS divergent_next_advisory_decision; fixture_oracle_only; no dispatch')
```
Terminal observé :
```
INTERPRETER=/opt/pyvenv/bin/python3
8f01305b3d1399f5fe060abb5cfa037061e800b3
74beda5a237e8f8457b93f775cca10c90ee2582b
cceef4966efbabc7ca03943ca73e9ea5828f62e3
PASS same_current_identity_accepts_conflicting_payload_then_refuses_correction; no mutation on late rejection
observed_history= () cooldown= 3
reference_history= (-2, -2, -2, 10) cooldown= 0
PASS divergent_next_advisory_decision; fixture_oracle_only; no dispatch
EXIT=0
8f01305b3d1399f5fe060abb5cfa037061e800b3
74beda5a237e8f8457b93f775cca10c90ee2582b
cceef4966efbabc7ca03943ca73e9ea5828f62e3
```
## Décision de consommation M06
Corrélation et unicité de session ne prouvent pas le contenu du retour. La valeur incorrecte mais bien corrélée est acceptée et modifie la prochaine décision ; la correction tardive est refusée. Ce n'est pas une régression du scope R08 : le candidat n'a jamais revendiqué l'authenticité. Pour I7.a/I7.d, le futur consommateur doit lier l'identité de décision au reçu primaire et au résultat effectivement observé, à la version et au scope d'autorité, puis valider avant consommation ; incohérence = UNKNOWN/BLOCK, pas d'apprentissage ni de promotion sur cette valeur. Réutiliser les reçus et la primitive d'identité existants, pas de nouveau registre ni patch sur R08. Ce raccord réel n'existe pas dans ce témoin et reste NON_EXECUTED/PARK. Une vraie correction d'observation nécessite réconciliation explicite et ne peut pas être assimilée à un retry automatique. Pas de nouvelle expérience sur ce mécanisme sans consommateur admis ou changement matériel.
C2 STOP/NON_EXECUTED ; C1 BLOCK ; N4/N5 BLOCK ; R8 et F24 réels non admis. Aucun modèle, corpus réel, Oracle, Quant, projet réel, service, coût, permission, credential, PR, merge, activation ou STOP touché. Revue de rôle M06, même principal GitHub, pas APPROVE indépendant.
