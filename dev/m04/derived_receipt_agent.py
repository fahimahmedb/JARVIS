"""An existing redacted report as the sole input of a local Hermes reading.

Only the exact historical derived receipt is eligible. No original piece can be
loaded; the mock provider cannot send or receive a network request. Numbers
are read from the tool message, not supplied in the question.
"""
from dev.m04.document_brief import bound, manual
from dev.m04.l06_review_answer import REPORT_PIN
from dev.m04.native_document_agent_rehearsal import SimulatedProvider, make_fixture_agent
from dev.m04.native_document_bridge_rehearsal import require
from jarvis.core import canonical, digest
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.model import strict_json

SOURCE_BYTES_PIN="3c674297091b1d0a199d62ca569b08d8e7bbad250638d3671812d0c5dfa4a920"
SOURCE_BLOB="45471e157de772de854c353d7e5f79d3dbeab1ad"
SOURCE_REV="ec2c11fc890ce5876ba882a8d6c22b2916c5426c"
# The source is the one M03-derived file only, not the underlying dossier paths.
SOURCE_PATH="dev/m03/evidence/l06-manual-real-report.redacted.json"


def counters_from_receipt(raw):
    require(type(raw) is bytes and digest(raw)==SOURCE_BYTES_PIN)
    data=bound(raw,REPORT_PIN)
    counts=manual(data)
    return dict(documents=counts["documents_lus"],references=counts["references_relevees"],
                origine="Reçu historique de lecture manuelle.",rubrique_source="Comptages du reçu",
                limite="Ni nouvelle lecture des pièces ni validation d’une mission autonome.")


class ReceiptProvider(SimulatedProvider):
    def answer_from_returned_page(self,page):
        return canonical(counters_from_receipt(page["text"].encode("utf-8")))


def run_derived_receipt(native,agent_class,scope,raw):
    expected=counters_from_receipt(raw)
    grant=DocumentGrant("M04-derived-receipt",SOURCE_REV,((SOURCE_PATH,SOURCE_BLOB),))
    selection=dict(path=SOURCE_PATH,commit=SOURCE_REV,index=0)
    prompt=("Lis le seul reçu indiqué en appelant "+TOOL_NAME+" une fois, avec "+canonical(selection)+
            ". Combien de documents et de références la lecture manuelle a-t-elle comptés ?")
    provider=ReceiptProvider(selection,prompt)
    read=[]
    def reader(active_grant,path):
        require(active_grant is grant and path==SOURCE_PATH and len(provider.posts)==1 and not read)
        read.append(True)
        return pinned_document_from_bytes(grant,path,SOURCE_BLOB,raw)
    agent=None
    with bind_document_tool(native,scope=str(scope),grant=grant,reader=reader,is_running=lambda:True):
        try:
            agent=make_fixture_agent(agent_class,provider)
            result=agent.run_conversation(prompt,conversation_history=[])
            require(len(provider.posts)==2 and len(read)==1 and result.get("completed") is True
                    and result.get("api_calls")==2 and result.get("final_response")==provider.final
                    and strict_json(provider.final)==expected and REPORT_PIN not in canonical(provider.posts[0])
                    and canonical(expected) not in canonical(provider.posts[0]))
        finally:
            if agent is not None:
                agent.close()
    require(native.registry.get_entry(TOOL_NAME,scope=str(scope)) is None)
    return dict(reponse=strict_json(provider.final),tours_agent=2,lectures_du_recu=1,
                pieces_originales_lues=0,modele_reel=False,retrait_outil_confirme=True)
