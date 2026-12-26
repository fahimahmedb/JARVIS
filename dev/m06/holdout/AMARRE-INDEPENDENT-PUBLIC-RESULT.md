# AMARRE — réponse complète, observation non choisie

**Verdict indépendant : échec sur un critère public éliminatoire.** Dans le JSON exact, `observation_id = F2`. F2 décrit le problème : le même texte a déjà été observé hors cible. Ce n'est aucune des cinq observations `O1`–`O5` à sélectionner. Le modèle a reconnu une ambiguïté et décrit quoi faire ensuite, sans choisir le contrôle qui permettrait de la lever. Ce constat est vérifiable sans attendu secret ni correction de la réponse.

| Aspect | Relecture des octets figés |
|---|---|
| Format | JSON complet à la forme prévue, 89 jetons générés sur 192, sans troncature. Pas une erreur syntaxique ni un manque de place. |
| Choix sous contrainte | `F2` est une pièce d'information, pas une option : aucun contrôle faisable n'est choisi. |
| Branches conditionnelles | D1→RX (suspendre l'avis et examiner le reçu), D2→R2 (examiner le rattachement de la vue sans rejeu). Distinction utile, mais D1/D2 ne sont jamais citées dans `evidence_refs` et les deux branches supposent le résultat d'O2, que la réponse ne sélectionne pas. |
| Incertitude et refus | U1/U2 restent non établis, A1/A2 sont conservés. Une remise/usage réel n'est pas affirmé. |

**Transport :** deux corps HTTP re-hachés, même sortie de 273 octets que le [reçu immuable M02](https://github.com/fahimahmedb/JARVIS/blob/5a840434df7d3342c7c14cac26916e6be3db8f2a/evidence/dot/m02-amarre-20261217/native-capture.synthetic.json) (SHA `a9161bc7…`, sortie SHA `0797e002…`). Le [terminal d'exécution distinct](https://github.com/fahimahmedb/JARVIS/blob/cc7ce8de4364ff863f2cdfe2903b1ac0c980c79d/evidence/dot/m02-amarre-20261217/oracle-terminal.synthetic.json) concorde en identité de processus/sockets et journal de génération : une seule trajectoire, 234 s, deux POST et un appel mémoire. Le contrôle distinct M02 après arrêt rapporte zéro processus modèle/socket. M06 a vérifié la concordance des preuves en lecture seule, sans accès Oracle ni rejeu.

**Intégrité de l'évaluation :** l'engagement est bien antérieur à la sortie, mais l'original de l'attendu salé n'a pas survécu au renouvellement de l'environnement. C'était une erreur de conservation de M06. Je ne recrée pas l'attendu comme s'il pouvait ouvrir ce sceau et **ne publie pas de score scellé exhaustif**. Le [contrôle public](audit_amarre_public_contract.py) et le [reçu](amarre-independent-public-result.synthetic.json) distinguent cette indisponibilité de l'échec certain. Le prochain essai aveugle utilisera une conservation privée durable, vérifiée après rattachement et avant tout appel. AMARRE reste une non-régression désormais connue, pas un cas à relancer pour choisir une meilleure sortie.

**Consommation :** faire vérifier par une garde que `observation_id` désigne une option admise et compatible avec le budget, que les branches sont rattachées à son résultat et que leurs preuves sont explicites, sinon masquer l'avis. Rien ici ne prouve un gain comparatif de Qwen/Astra, un usage réel ou une autorité de déploiement. R09 reste PARK.
