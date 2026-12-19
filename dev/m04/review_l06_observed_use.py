"""Reproduce the dated L06 fact check from exact, sanitized Git artifacts.

Offline review only. The inputs are repository-pinned records, not an
authority, the current status of the service, or new runtime observations.
"""
from __future__ import annotations

import argparse
import ast
from hashlib import sha1
import json
from pathlib import Path


PINS = Path(__file__).with_name("evidence") / "l06-observed-use-pins.json"
RECEIPT = "7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a"
FRAME = "596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"
TOOLS = ("git.manifest", "git.source", "python.syntax", "task.verify", "project.status")


def must(test, why):
    if not test:
        raise ValueError(why)


def blob_sha(raw):
    return sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def read_pinned(directory):
    inputs = {}
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    must(len(pins) == 6, "unexpected manifest")
    for name, metadata in pins.items():
        file = directory / name
        with file.open("rb") as source:
            raw = source.read(16385)
        must(len(raw) <= 16384 and blob_sha(raw) == metadata["git_blob"], f"wrong input blob: {name}")
        inputs[name] = raw if name.endswith(".py") else json.loads(raw)
    return inputs


def summarize(w, a, r, m, h, catalog):
    # A source declaration is not evidence that a running service called it.
    module = ast.parse(catalog)
    constants = [node.value for node in module.body if isinstance(node, ast.Assign)
                 and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id == "TOOL_NAMES"]
    must(len(constants) == 1 and isinstance(constants[0], ast.Call)
         and isinstance(constants[0].func, ast.Name) and constants[0].func.id == "frozenset"
         and len(constants[0].args) == 1 and not constants[0].keywords
         and ast.literal_eval(constants[0].args[0]) == set(TOOLS), "unexpected tool catalog")
    must(w["schema"] == "JARVIS-M01-ORACLE-CORRECTED-TRANSIENT-TRIAL-RECEIPT/1"
         and w["corrected_attempts"] == 1 and w["script_exit_code"] == 0
         and w["qualifies"]["temporary_user_manager_wake_after_producer_pty_disconnect"] is True
         and w["qualifies"]["exact_synthetic_receipt_signed_readback"] is True
         and w["qualifies"]["full_gateway_or_real_document"] is False
         and w["qualifies"]["independence_from_last_login_or_reboot"] is False
         and w["no_model_nor_route_nor_permission_change"] is True, "worker scope changed")
    native = w["native_result"]
    must(native["producer_exit"] == "SIGHUP" and native["dispatched_after_producer_exited"] is True
         and native["manual_worker_command_after_producer_exit"] is False
         and native["verified_same_native_receipt_sha256"] == RECEIPT
         and native["fixture_results"] == [7, 19, 3], "not the same detached worker proof")
    must(a["schema"] == "JARVIS-M05-ORACLE-ARM-SINGLE-RESULT-LOOPBACK/1"
         and a["executed_on_oracle_arm"] is True and a["loopback_real_socket"] is True
         and a["only_localhost_used"] is True and a["private_route_opened"] is False
         and a["iphone_exercised"] is False and a["native_login_returned_to_same_link"] is True
         and a["listener_closed_at_simulated_deadline"] is True
         and a["verified_wake_receipt"]["exact_m03_receipt"] is True
         and a["result_sha256"] == FRAME, "ARM loopback gave a different scope or result")
    reviewed = r["verified_wake_receipt"]
    must(reviewed["verified_signed_exact_receipt"] == RECEIPT
         and reviewed["attempts"] == reviewed["leases"] == reviewed["receipt_count"] == 1
         and reviewed["source_removed_before_read"] is True
         and r["matching_citation"] == "E04:1 TEST/FAIL" and r["result_sha256"] == FRAME
         and r["real_private_ingress_or_device_proven"] is False, "independent receipt or frame mismatch")
    must(m["schema"] == "JARVIS-M02-ORACLE-ARM-PURE-TOOL-REPLAY/1"
         and m["verdict"] == "PASS" and m["model_used"] is True and m["native_actual_hermes"] is True
         and m["native_tool_evidence"]["scope"] == "tool canary observations only"
         and m["native_tool_evidence"]["tool_calls"] == 1
         and m["boundaries"]["documentary_scenario"] == "NOT_RUN", "model result is not the isolated canary")
    archive = h["historique"]
    must(archive["origine"] == "NOTE_HISTORIQUE_RELUE"
         and archive["journaux_archives_independants"] == 1
         and tuple(x["outil"] for x in archive["outils"]) == TOOLS, "unexpected historical note")
    historical = []
    for row in archive["outils"]:
        must(row["test"]["refs"] == ["R02"] and row["test"]["etat"] == "POSITIF_ARCHIVE"
             and row["usage_prouve"]["etat"] == "NON_ETABLI", "historical scope changed")
        historical.append({
            "outil": row["outil"],
            "exigence": row["exigence"]["etat"],
            "livraison": row["livraison"]["etat"],
            "recette_historique": row["test"]["etat"],
            "renvoi_note_historique": row["test"]["refs"][0],
        })
    return {
        "nature": "REVUE_DE_PREUVES_ARCHIVEES_PAS_ETAT_COURANT",
        "date_des_preuves": w["date"],
        "dossier_fictif": {
            "lecture_oracle_apres_coupure_du_producteur": True,
            "relecture_signee_du_recu": True,
            "avis": "Suspendre la conclusion sur git.source : les résultats de test consignés ne concordent pas.",
            "vue_https_authentifiee_en_boucle_locale": True,
            "note": "La citation est un fait de la fixture, pas un échec observé de git.source sur Oracle.",
        },
        "canari_modele_independant": "Un outil de test en mémoire, hors mission documentaire.",
        "note_historique_distincte": historical,
        "usage_natif_sur_une_demande_reelle": {tool: "NON_ETABLI" for tool in TOOLS},
        "independance_apres_derniere_deconnexion_ou_redemarrage": "NON_ETABLIE",
        "remise_iphone": "NON_OBSERVEE_DANS_CES_PREUVES",
        "prochaine_observation": (
            "Sur l’essai déjà convenu, constater que le destinataire retrouve le même avis sous droit "
            "sur son iPhone. Cela vérifierait la remise, pas l’usage des cinq outils sur des pièces réelles."
        ),
    }


def review(directory):
    p = read_pinned(directory)
    return summarize(p["arm-worker.json"], p["arm-loopback.json"], p["reviewed-loopback.json"],
                     p["model-canary.json"], p["archived-advice.json"], p["tool-catalog.py"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input_dir", type=Path)
    args = cli.parse_args()
    print(json.dumps(review(args.input_dir), ensure_ascii=False, indent=2))
