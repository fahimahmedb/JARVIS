# Un zéro réellement lu ne signifie pas « aucun résultat disponible »

Sur l’[assemblage documentaire M03↔M04](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/dev/m03/AUTHORIZED-DOCUMENT-QUEUE.md), **33 blobs Git vérifiés**. Une nouvelle demande signée fictive cible sept documents et quatorze recherches littérales. Elle est traitée une seule fois ; les quatorze recherches attestées donnent **zéro occurrence**. La [projection expurgée](evidence/m06-native-zero-readback.synthetic.json) contient le vrai résultat de ce banc DEV. Les [attentes](evidence/m06-native-zero-expectation.synthetic.json) ont été obtenues séparément de la demande signée fictive et du reçu interne SQLite. Rien ne provient d’un dossier, d’une identité ou d’une clé réelle.

- Sans STOP, le reçu a le statut `LITERAL_FIELDS_RECOMPUTED` et le rendu M05 montre les trois compteurs à 0, sans identifiant ni empreinte. HTML Git : `3d188d48eafda2ac6d51f2c3e4fbab00fb2e8335`.
- Après STOP, la relecture M03 est refusée mais l’unique preuve historique demeure. Sans autorisation, M05 produit son écran neutre sans compteur. HTML Git : `61beb2d66bc7640f4a0e1a81134926935034989c`.
- Intervertir les attentes séparées avec la remise nominale, de test elle aussi, donne l’écran neutre dans les deux sens. La remise positive reste identique : HTML Git `9e7d7511ac3dff9ad0c37d8fd9d931c8b33ae86e`.

Les dix tests Python M05 et son résultat nominal ont été reproduits séparément, depuis son assemblage DEV de code (renderer SHA-256 `7e35c57b451bdf9aa7602b7fada018a6fa2683dc921e25d042617554eedee1ad`). Pour rejouer l’épreuve native zéro, ajouter le [test M06](test_authorized_document_covered_zero.py) dans `dev/m06/` d’une copie DEV du moteur ci-dessus et exécuter `python3 -B -S -m dev.m06.test_authorized_document_covered_zero`. Les identifiants de recette et les SHA du reçu sont recalculés d’une exécution à l’autre.

Aucun nouvel essai WebKit dans cette revue M06 ; jamais de service réel, d’iPhone, de modèles, de documents d’origine ni d’envoi réseau. Zéro est un constat littéral dans ce périmètre, pas une conclusion métier d’absence.
