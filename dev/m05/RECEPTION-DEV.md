# JARVIS M05 · Banc de réception DEV, sans réseau

Ce lot publie les mêmes scripts et le même reçu d’un premier banc M05 auparavant livré séparément. Les données restent fictives ou des résumés historiques déjà expurgés. Le dispositif réseau réel n’est pas lancé par ces scripts.

- **23 échanges HTTP réels du point de vue du format et des parseurs Python**, sur des flux mémoire et avec des valeurs de recette. Aucun socket, aucun port, aucun serveur réseau. Le cloud a refusé la création d'un socket Unix ; rien n'a été contourné.
- Le brief expurgé synthétique **7 documents / 7 références** reparsé du côté lecteur est identique à la projection attendue. Un autre destinataire ou une autre demande ne reçoit pas de brief. STOP, changement d'époque ou omission d'une remise effacent les chiffres du résultat.
- Au moment de remettre les octets au client de test, une garde locale revalide la portée. STOP ou retrait d'accès survenus après préparation empêchent la remise. Un échec du client ne déclenche pas une seconde remise.
- La capsule historique L06 a un brief valide **7/18**, mais ne peut pas remplacer la projection 7/7. Elle n'est ni une tâche live ni un reçu de canal. Aucun résultat n'est mis en cache par ce banc ; les en-têtes non-cache sont contrôlés, selon [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html#section-5.2.2.5), sans prétendre mesurer un cache Safari distant.
- Les **deux corps effectivement reparsés en HTTP** sont les octets testés dans la même vue WebKit Mac aux largeurs 320/393/430 et aux deux zooms. Le brief disparaît après remplacement par la vue neutre. Ce test n'exerce ni la connexion privée, ni Safari iOS, ni le déploiement.

## Rejouer

Depuis une copie DEV du [dépôt JARVIS](https://github.com/fahimahmedb/JARVIS/tree/71e223c79b2a7ec1a01b4c83f5c6fddbb3680f8a) qui contient les objets du [témoin M03–M04](https://github.com/fahimahmedb/JARVIS/blob/606ea52773d55394c4e801acc1d47e247c278cdf/dev/m04/evidence/dossier-readback-publication-fixture.json) et de la [capsule historique M03](https://github.com/fahimahmedb/JARVIS/blob/6f2a0d2973d2c7e7c5205094e937f969dc8133c6/dev/m03/evidence/l06-history-capsule.redacted.json), rejouer ces scripts et ce reçu depuis la branche M05 qui les contient. Cette branche n’est pas main.

```sh
python3 -I -S -B dev/m05/replay_mobile_readback.py
python3 -I -S -B dev/m05/replay_mobile_readback.py --webkit-only \
  | osascript -l JavaScript dev/m05/qa/webkit_macos.js m04-readback-publication-json
```

Le premier test utilise Python standard et ne contacte pas le réseau. Le deuxième, facultatif sur Mac, rend les deux corps ; remplacer le mode par `m04-readback-publication-zoom-json` pour 200 %. Un blob manquant est refusé, pas téléchargé. Aucun compte, Xcode, identifiant utilisateur, DNS ou touche de terminal distante à fournir pour ces essais.

Le module `mobile_readback_response.py` n'est pas un authentificateur ni une nouvelle route. Il suppose qu'un véritable hôte nous fournit, séparément, la portée autorisée, la preuve attendue et le verrou pertinent. Le code teste la remise d'une réponse en mémoire sous ce contrôle ; il ne rend pas atomique une écriture réseau et ne prouve aucune réception extérieure. Le canal admis devra revalider sa propre autorisation avant publication réelle.
