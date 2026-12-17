"""An invented acceptance dossier, with independent baseline and counterfactual cases."""
from jarvis.core import canonical, digest

NOW="2026-12-17T15:00:00Z"
PRIOR="2026-12-16T10:18:00Z"

def canonical_bytes(x):
    return canonical(x).encode("utf-8")


def plan(topic,label,criterion,critical=True):
    return dict(topic=topic,label=label,criterion=criterion,critical=critical)


def observation(topic,execution,result,receipt,*,env="PILOTE",at=PRIOR):
    return dict(topic=topic,execution=execution,result=result,environment=env,
                observation_sha256=digest(receipt.encode("utf-8")),observed_at=at)


def exact_inputs(change=None):
    exports=observation("export","export_1","PASS","SYNTH-ATLAS-EXPORT-1")
    recovery=observation("reprise","reprise_1","PASS","SYNTH-ATLAS-REPRISE-1")
    exhibits={
        "E01":("PLAN",[
           plan("export","Exporter un dossier","L’archive doit s’ouvrir sans erreur."),
           plan("reprise","Reprendre après une coupure","Une demande ne doit pas être rejouée deux fois."),
           plan("isolement","Isoler les équipes","Un lecteur ne voit que son dossier."),
           plan("controle","Relire le reçu","Un relecteur retrouve la bonne exécution.",False),
           plan("validation","Signer le procès-verbal","La recette est visée par le responsable."),
        ]),
        "E02":("TEST",[exports.copy(),recovery]),
        "E03":("TEST",[exports | {"execution":"export_recopie"}]),
        "E04":("TEST",[
            observation("reprise","reprise_2","FAIL","SYNTH-ATLAS-REPRISE-2"),
            observation("isolement","isolement_dev","PASS","SYNTH-ATLAS-ISOLEMENT-DEV",env="DEV"),
        ]),
        "E05":("USAGE",[observation("controle","controle_1","PASS","SYNTH-ATLAS-CONTROLE-1")]),
    }
    if change=="run_drift":
        exhibits["E03"][1][0].update(execution="export_1",observation_sha256="b"*64)
    elif change=="cross_topic_replay":
        exhibits["E03"][1][0].update(topic="controle")
    elif change=="same_hash_disagrees":
        exhibits["E03"][1][0].update(result="FAIL")
    elif change=="future":
        exhibits["E03"][1][0].update(observed_at="2026-12-18T15:00:00Z")
    elif change=="required_pass":
        exhibits["E05"][1].append(observation("export","export_usage_1","PASS","SYNTH-ATLAS-USAGE-1"))
    elif change=="archive_reclassified_as_usage":
        exhibits["E05"][1].append(exports | {"execution":"export_usage_1"})
    elif change=="archive_execution_rebranded":
        exhibits["E05"][1].append(exports | {"observation_sha256":digest(b"relabelled-test")})
    files={eid:b"\n".join(canonical_bytes(row) for row in rows)+b"\n"
           for eid,(_,rows) in exhibits.items()}
    manifest={"schema":"JARVIS-M04-ACCEPTANCE-DOSSIER/1","case":"atlas_fixture","checked_at":NOW,"target":"PILOTE",
              "exhibits":[dict(id=eid,role=role,sha256=digest(files[eid])) for eid,(role,_) in exhibits.items()]}
    raw=canonical_bytes(manifest)
    return raw,digest(raw),files
