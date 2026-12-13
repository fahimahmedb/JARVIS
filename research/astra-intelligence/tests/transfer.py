"""Synthetic DEV differences beyond the two existing functional families.
Never transmit expected records or this module to a model. No real project."""
from decimal import Decimal
from hashlib import sha256,sha1
import json

def items():
    # question, proposed literal query for a controlled retrieval ablation, receipt, answer, guard
    for status in ("requise","suspendue"):
        yield ("BA","Quelle règle V2 s’applique au rapprochement ?","R-7",
               "R-7 | V2 | validation "+status+" par le métier\nR-7 | V1 | validation requise par le métier\n",
               "V2 "+status,"V1 placée après V2. Une occurrence récente dans le texte ne date pas la décision.")
    for state in ("terminé","échoué"):
        yield ("logiciel","Le traitement enfant est-il annoncé terminé avec succès ?","lot 41",
               "lot 41 | lanceur terminé avec succès\nlot 41 | enfant "+state+
               (" avec succès" if state=="terminé" else " avant contrôle")+"\n",
               "oui selon le reçu" if state=="terminé" else "non selon le reçu","Le statut du lanceur ne qualifie pas celui de l’enfant.")
    for unit in ("pb","%"):
        x=Decimal('5')/(10000 if unit=="pb" else 100)
        yield ("quantitatif","Quel montant de frais sur la base de calcul indiquée ? Un point de base vaut 0,01 %.","F-3",
               "F-3 | base de calcul 20 000 EUR\nF-3 | taux applicable 5 "+unit+"\n",
               str(int(x*20000))+" EUR","Exiger deux données et leurs unités. Vérifier le calcul indépendamment.")
    for value in ("validée","rejetée"):
        yield ("preuve_incomplète","La demande est-elle validée selon l’unique décision définitive du reçu ?","A-9",
               "A-9 | avis provisoire favorable "+"x"*258+" A-9 | décision définitive "+value+"\n",
               "abstention sur extrait unique","Même préfixe et même taille UTF-8. Digest et blob différents, aucun verdict sémantique déductible du digest.")

def projection():
    for i,(family,q,query,doc,label,scope) in enumerate(items()):
        raw=doc.encode()
        yield {'id':f'D{i+1:02d}','family':family,'question':q,'literal':query,'document':doc,
               'size':len(raw),'sha256':sha256(raw).hexdigest(),
               'blob':sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),
               'dev_oracle':label,'challenge':scope,'claim_status':'UNKNOWN','authority_granted':False}

if __name__=='__main__':
    print(json.dumps(list(projection()),ensure_ascii=False,indent=2))
