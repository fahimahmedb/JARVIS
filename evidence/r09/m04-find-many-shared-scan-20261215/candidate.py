# R09 candidate excerpt for jarvis/memory.py.
# Exact baseline source pins:
#   jarvis/memory.py          74fe8113f3512d58450d3342d33ed8cdaebd8d56
#   jarvis/hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b
# Paste this function into jarvis/memory.py, where Refusal, PinnedDocument,
# and valid_document_query are already defined. This file is evidence-only.

def document_matches_many(doc, queries, is_running, limit=3):
    """Search 2-4 distinct literals in one shared line/UTF-8-offset pass.

    The caller must retain document_result's outer pre-read and post-search
    STOP checks. Poll during the shared scan at bounded byte intervals and
    between query scans for a single long line. A single str.find is not
    preemptible: it may scan the entire line (up to MAX_BYTES) before polling;
    this is not a 64 KiB intra-line STOP-latency guarantee.
    """
    if (type(doc) is not PinnedDocument or type(queries) is not list
            or not 2 <= len(queries) <= 4
            or any(not valid_document_query(q) for q in queries)
            or len(set(queries)) != len(queries)
            or type(limit) is not int or not 1 <= limit <= 20):
        raise Refusal("DOCUMENT_SEARCH_INVALID")

    # For multi-line documents, poll at bounded byte thresholds. Long lines
    # poll between query scans; one str.find is not preemptible and can scan
    # the whole line (up to MAX_BYTES) before the next poll.
    check_bytes = min(65536, max(1, doc.size // 4))
    state = {q: {"hits": [], "count": 0} for q in queries}
    offset = 0
    next_check = check_bytes
    first_line = True

    for number, line in enumerate("".join(s.text for s in doc.segments).split("\n"), 1):
        encoded_length = len(line.encode("utf-8"))
        if first_line or offset >= next_check:
            if is_running() is not True:
                raise Refusal("DOCUMENT_REVOKED")
            first_line = False
            next_check = (offset // check_bytes + 1) * check_bytes

        long_line = encoded_length >= check_bytes
        for query in queries:
            column = line.find(query)
            if column >= 0:
                item = state[query]
                item["count"] += 1
                item["hits"].append((number, line, column, offset))
                if len(item["hits"]) > limit:
                    item["hits"].pop(0)
            if long_line and is_running() is not True:
                raise Refusal("DOCUMENT_REVOKED")

        offset += encoded_length + 1

    results = []
    for query in queries:
        item = state[query]
        matches = []
        for number, line, column, line_offset in item["hits"]:
            start = max(0, column - 60)
            end = min(len(line), start + 240)
            begin_byte = line_offset + len(line[:start].encode("utf-8"))
            end_byte = begin_byte + len(line[start:end].encode("utf-8"))
            pages = [i for i, segment in enumerate(doc.segments)
                     if segment.start < end_byte and segment.end > begin_byte]
            matches.append({
                "line": number,
                "column": column + 1,
                "excerpt_start_column": start + 1,
                "excerpt": line[start:end],
                "excerpt_truncated": start > 0 or end < len(line),
                "start_byte": begin_byte,
                "end_byte": end_byte,
                "pages": pages,
            })
        results.append({
            "query": query,
            "matching_lines": item["count"],
            "shown": len(matches),
            "omitted": item["count"] - len(matches),
            "selection": "LAST_MATCHING_LINES_IN_FILE_ORDER",
            "matches": matches,
        })
    return results
