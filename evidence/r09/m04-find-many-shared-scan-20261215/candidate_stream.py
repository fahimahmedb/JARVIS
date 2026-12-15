# PARKED R09 alternative: streaming segments instead of joined-document materialization.
# Paste into jarvis/memory.py only if measured memory pressure justifies the CPU tradeoff.
# Dependencies already defined in jarvis.memory: Refusal, PinnedDocument,
# TextSegment, valid_document_query.

def _iter_document_lines_stream(doc, is_running):
    """Yield (line number, text, UTF-8 byte start) without joining the whole document."""
    if type(doc) is not PinnedDocument:
        raise Refusal("DOCUMENT_SEARCH_INVALID")
    line_number = 1
    line_start = 0
    buffered = []
    if not doc.segments:
        if is_running() is not True:
            raise Refusal("DOCUMENT_REVOKED")
        yield line_number, "", 0
        return
    for segment in doc.segments:
        if is_running() is not True:
            raise Refusal("DOCUMENT_REVOKED")
        pieces = segment.text.split("\n")
        if len(pieces) == 1:
            buffered.append(pieces[0])
            continue
        buffered.append(pieces[0])
        line = "".join(buffered)
        yield line_number, line, line_start
        line_start += len(line.encode("utf-8")) + 1
        line_number += 1
        buffered = []
        for middle in pieces[1:-1]:
            yield line_number, middle, line_start
            line_start += len(middle.encode("utf-8")) + 1
            line_number += 1
        buffered.append(pieces[-1])
    final_line = "".join(buffered)
    yield line_number, final_line, line_start


def document_matches_many_stream(doc, queries, is_running, limit=3):
    """PARKED memory-oriented alternative; slower in scratch than shared join/split.

    A single str.find is not preemptible and can scan a whole line (up to
    MAX_BYTES) before the next callback; no 64 KiB intra-line guarantee.
    """
    if (type(doc) is not PinnedDocument or type(queries) is not list
            or not 2 <= len(queries) <= 4
            or any(not valid_document_query(q) for q in queries)
            or len(set(queries)) != len(queries)
            or type(limit) is not int or not 1 <= limit <= 20):
        raise Refusal("DOCUMENT_SEARCH_INVALID")
    check_bytes = min(65536, max(1, doc.size // 4))
    state = {q: {"hits": [], "count": 0} for q in queries}
    next_check = check_bytes
    first_line = True
    for number, line, line_offset in _iter_document_lines_stream(doc, is_running):
        if first_line or line_offset >= next_check:
            if is_running() is not True:
                raise Refusal("DOCUMENT_REVOKED")
            first_line = False
            next_check = (line_offset // check_bytes + 1) * check_bytes
        encoded_length = len(line.encode("utf-8"))
        long_line = encoded_length >= check_bytes
        for query in queries:
            column = line.find(query)
            if column >= 0:
                item = state[query]
                item["count"] += 1
                item["hits"].append((number, line, column, line_offset))
                if len(item["hits"]) > limit:
                    item["hits"].pop(0)
            if long_line and is_running() is not True:
                raise Refusal("DOCUMENT_REVOKED")
    results = []
    for query in queries:
        item = state[query]
        matches = []
        for number, line, column, offset in item["hits"]:
            start = max(0, column - 60)
            end = min(len(line), start + 240)
            begin_byte = offset + len(line[:start].encode("utf-8"))
            end_byte = begin_byte + len(line[start:end].encode("utf-8"))
            pages = [i for i, segment in enumerate(doc.segments)
                     if segment.start < end_byte and segment.end > begin_byte]
            matches.append({
                "line": number, "column": column + 1,
                "excerpt_start_column": start + 1, "excerpt": line[start:end],
                "excerpt_truncated": start > 0 or end < len(line),
                "start_byte": begin_byte, "end_byte": end_byte, "pages": pages,
            })
        results.append({
            "query": query, "matching_lines": item["count"],
            "shown": len(matches), "omitted": item["count"] - len(matches),
            "selection": "LAST_MATCHING_LINES_IN_FILE_ORDER", "matches": matches,
        })
    return results
