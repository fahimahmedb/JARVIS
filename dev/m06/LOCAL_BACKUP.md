# M06 · Lire une sauvegarde sans preuve indépendante

Le lecteur distingue une tâche seulement réservée, un reçu documentaire cohérent dans la copie et un reçu incohérent. Cela permet d'avancer sur le diagnostic sans référence externe. Il n'atteste ni l'origine ni la fraîcheur de la copie, ni les droits actuels : le STOP affiché est celui de la copie, jamais celui du service actif.

Dans une copie isolée du [candidat M03 140a8675](https://github.com/fahimahmedb/JARVIS/tree/140a8675c4dabe33fc54e55e479613f9bb9f902d), ajouter [le lecteur](local_backup.py) et [l'essai](test_local_backup.py) aux mêmes chemins :

```sh
python3 -B -S -m dev.m06.local_backup /chemin/de/la/copie.sqlite --project PROJET
python3 -B -S -m dev.m06.test_local_backup
```

Utiliser une **copie fermée et isolée**, jamais un fichier en cours d'écriture. Le lecteur ouvre en lecture seule et refuse les fichiers auxiliaires WAL/SHM/journal. Aucun contenu documentaire n'est affiché. Aucune reprise, écriture de tâche ou autorisation n'en découle.

Essai local exécuté sur deux sauvegardes fictives d'un lot M03, dont une après interruption avant bail. Les octets n'ont pas changé pendant la lecture. Un reçu altéré dans une copie jetable a été détecté :

```
RESERVED_NOT_LEASED copy_unchanged=True
DOCUMENT_RECORDS_LOCALLY_CONSISTENT_UNATTESTED copy_unchanged=True
DOCUMENT_RECORDS_INCONSISTENT
```

Aucun Oracle, modèle ni déploiement.
