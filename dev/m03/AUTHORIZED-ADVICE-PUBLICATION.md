# M03 DEV : le délai reste opposable au moment de publier l’avis

Mandat relu sur `main` à `eec852a9579c343bd26b391ebfaa1d9864e9fd73` (18 h 05, Paris). Le parcours signé après déconnexion était déjà consommé par l’image M01 `8bdb21ef` et le vrai middleware M05 en ASGI `657c8cb`. Ne pas les rejouer à l’identique. Le delta vérifié est à la frontière **fichier privé / publication**, après l’unique validation du reçu M03.

Sur le code précédent, un ralentissement qui poussait le processus à la fin de l’autorisation producteur pendant la première écriture laissait pourtant apparaître l’avis. Le nouveau writer prépare et synchronise la preuve sans la rendre visible, puis revalide l’autorisation producteur et la même transaction avant publication. Aucun champ de reçu ou d’avis ne change. Les écritures partielles restent des traces privées et n’autorisent ni publication ni réparation. Le seul résultat durable admissible reste le reçu signé et ses compteurs si l’avis ne peut pas être publié.

| Cas synthétique | Résultat observé |
|---|---|
| Expiration contrôlée au fsync du compagnon | Même comptage disponible pour son destinataire, aucun avis, aucun renouvellement |
| Expiration contrôlée après préparation durable de l’empreinte | Même résultat; état temporaire inerte, aucune nouvelle tentative |
| SIGKILL pendant la publication, suivi d’un processus indépendant | Même résultat, aucun rejeu; la copie qui perd les hardlinks n’accorde pas plus de droits |
| Nominal, STOP, révocation, signatures et chaîne détachée | Régressions vertes; mêmes formats, un seul bail et un seul reçu signé |

Test exécuté sur `1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b`: 60 tests de wake, relecture, autorisation, file et daemon + 7 signatures. [Reçu expurgé](evidence/authorized-advice-publication.synthetic.json). Prochains consommateurs : M01 intègre la version exacte dans la fermeture de l’image, M05 garde sa lecture du même reçu, M06 peut vérifier précisément la frontière intermédiaire plutôt que répéter la chaîne nominale. Aucun effet Oracle, service système, corpus réel, route privée, inference, C2, Quant-Trade ni changement de durée du bail. La panne physique de disque n’est pas assimilée à un SIGKILL.
