"""DEV only. Called AFTER the existing identity, length and source checks.
The line unit is LF as in M04 document_matches. No inference, no authority."""
def quote_context(text, quote, refusal=ValueError):
    if (type(text) is not str or type(quote) is not str or not quote
            or "\n" in quote or "\r" in quote or len(quote.splitlines()) != 1
            or quote != quote.splitlines()[0]):
        raise refusal("ONE_LINE_QUOTE_REQUIRED")
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) != -1:
        raise refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    lo = text.rfind("\n", 0, start) + 1
    end = text.find("\n", start)
    hi = len(text) if end < 0 else end - int(end > 0 and text[end - 1] == "\r")
    if hi - lo > 4096:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    context = text[lo:hi]
    if len(context.encode("utf-8")) > 4096:
        raise refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    return text.count("\n", 0, start) + 1, context
