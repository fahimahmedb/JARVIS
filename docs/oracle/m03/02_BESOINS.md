# Besoins
H01 : fonctionnement indépendant de SSH/chat, réveils systemd naturels, code/version exacts, état séparé du code.
H02 : droits système limités, aucun secret GitHub, réseau autorisé uniquement vers le modèle loopback ; vérifier restrictions sur Linux réel.
H03 : une tâche max par réveil, verrou et reçu transactionnels réutilisés ; idle honnête, pas de fallback modèle caché.
H04 : STOP persistant, erreur modèle ou abstention sur canari explicite, pas de retries indéfinis du même échec.
H05 : isoler le timer Quant sans effacer modèle ou données ; rollback réversible ; absence de double service sur même workspace.
H06 : démontrer deux réveils naturels au moins, traitement puis idle, interruption contrôlée et restauration d'état ; endurance distincte.
