# M04 / M03 R3c guard-to-native-tool binding fixture

This fixture composes the pinned M03 strict_bound_read guard with the pinned M04 guarded_document_controller and the copied bind_document_tool function from the pinned M04 bridge. It is a synthetic component test only.

Run with Python 3.13 or newer:

    python3 -B test_bind_compose.py

The fixture includes exact source copies of the M03 guard and M04 controller. The jarvis modules for the bridge dependencies, transport, reader, grant and registry are explicit test doubles. The bind_document_tool function is copied from jarvis/hermes_document.py at blob e77afaed5b0722eb708af82a577d1851cda19d8b, lines 292–370; its _request, _checked_projection, and document_result dependencies are deliberately fixture doubles.

No network, credential, real process identity, real STOP, native Hermes registry, real project, model, or T03/T04 admission is used.
