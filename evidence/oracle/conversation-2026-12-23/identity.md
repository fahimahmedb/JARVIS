# Identification du moteur utilisé par le chat

Le 23 décembre 2026 sur Oracle ARM, la version de chat.py portant l’empreinte `9443584de7b2f63091039c90d93c52c0a5f159c17ce55bd7a466200c2e258b8e` a passé 14 tests en préproduction locale sur le serveur. Le contrôle utilise l’identité du processus connecté à la socket Unix, le fichier exécutable attendu, le périphérique et l’inœud des poids mappés et le nom du modèle dans la réponse. Les nouveaux reçus indiquent `unverified` avec un modèle nul en cas de désaccord ou d’identité inaccessible.

Après bascule, un tour HTTP authentifié de contrôle a produit la réponse OK. Relevé expurgé du reçu relu par le client.

```json
{"model":"Qwen3.5-4B-Q4_K_M","model_evidence":"local_peer_and_mapped_file","seconds":2.189,"attempts":1,"answer_sha256":"565339bc4d33d72817b583024112eb7f5cdf3e5eef0252d6ec1b9c9a94e12bb3"}
```

Le chat, le modèle et la sonde étaient actifs après la bascule. Les reçus historiques conservent leurs champs d’origine. Un ancien champ model_sha256 représente la configuration attendue. Le nouveau champ expected_model_sha256 explicite ce sens. Le contrôle local ne mesure pas de nouveau les octets à chaque tour et reste exécuté par le chat. Toute promotion autonome exige une vérification extérieure au candidat, des tests réservés et une décision liée à l’artefact exact. La fenêtre d’endurance de la nouvelle version débute au plus tôt à cette bascule.

Contre-épreuve Cloud sur deux copies et des données synthétiques. Le simulateur a déclaré exactement le nom Qwen attendu. Le reçu a conservé le modèle à null et l’état unverified. Le retour à la version précédente a conservé la lecture des tours, le refus après déconnexion, le STOP et la déduplication. Ce test local a utilisé un changement de feuille de style entre les deux copies et une altération volontaire de la roadmap.
