export const mutations = [
      (d: typeof sample) => { d.document.searches[0].matching_lines = 3; d.document.searches[0].omitted = 2 },
      (d: typeof sample) => { d.document.searches[0].matches[0].excerpt = 'x'.repeat(70) },
      (d: typeof sample) => { d.document.searches[0].matches[0].end_byte-- },
      (d: typeof sample) => { d.document.searches[0].matches[0].pages = [0] },
      (d: typeof sample) => { d.document.searches[0].matches[0].excerpt_truncated = false },
      (d: typeof sample) => {
        // A complete first line begins at byte zero, not at an arbitrary offset.
        d.document.source_bytes = 22; d.document.segment_count = 1
        const hit = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'Q', excerpt_truncated: false, start_byte: 5, end_byte: 6, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }]
      },
      (d: typeof sample) => {
        // A later visible literal is not the first occurrence of this LF line.
        d.document.source_bytes = 3; d.document.segment_count = 1
        const hit = { line: 1, column: 3, excerpt_start_column: 1, excerpt: 'Q Q', excerpt_truncated: false, start_byte: 0, end_byte: 3, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }]
      },
      (d: typeof sample) => {
        // Two separate LF lines must leave at least one byte between their excerpts.
        d.document.source_bytes = 3; d.document.segment_count = 1
        const first = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'Q', excerpt_truncated: false, start_byte: 0, end_byte: 1, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 2, shown: 2, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first, { ...first, line: 2, start_byte: 1, end_byte: 2 }] }]
      },
      (d: typeof sample) => {
        // Two queries cannot report different visible bytes at the same coordinates.
        const existing = d.document.searches[1], hit = existing.matches[0]
        d.document.searches.push({ ...existing, query: 'FINAL', matches: [{ ...hit, column: 1, excerpt: hit.excerpt.replace('PASS_FIXTURE', 'PUSS_FIXTURE') }] })
      },
      (d: typeof sample) => {
        // Identical visible coordinates cannot refer to shifted byte intervals.
        const existing = d.document.searches[1], hit = existing.matches[0]
        d.document.searches.push({ ...existing, query: 'FINAL', matches: [{ ...hit, column: 1, start_byte: hit.start_byte - 1, end_byte: hit.end_byte - 1 }] })
      },
      (d: typeof sample) => {
        // Different queries on LF lines need the minimum number of separator bytes.
        d.document.source_bytes = 100; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A', excerpt_truncated: false, start_byte: 10, end_byte: 11, pages: [0] }
        const second = { ...first, line: 4, excerpt: 'B', start_byte: 12, end_byte: 13 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // Adjacent scalar windows on one line must have adjacent UTF-8 byte intervals.
        d.document.source_bytes = 4000; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A' + '😀'.repeat(239), excerpt_truncated: true, start_byte: 1000, end_byte: 1957, pages: [0] }
        const second = { ...first, column: 301, excerpt_start_column: 241, excerpt: 'x'.repeat(60) + 'B', start_byte: 1958, end_byte: 2019 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // A known complete line cannot have a disjoint continuation in another search.
        d.document.source_bytes = 1000; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A', excerpt_truncated: false, start_byte: 10, end_byte: 11, pages: [0] }
        const second = { ...first, column: 100, excerpt_start_column: 40, excerpt: 'x'.repeat(60) + 'B', excerpt_truncated: true, start_byte: 49, end_byte: 110 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // A visible literal cannot coexist with an absent-search claim.
        d.document.source_bytes = 1000; d.document.segment_count = 1
        const hit = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A B', excerpt_truncated: false, start_byte: 10, end_byte: 13, pages: [0] }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }, { query: 'B', matching_lines: 0, shown: 0, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [] }]
      },
      (d: typeof sample) => {
        // A visible literal can cross two adjacent excerpts of one LF line.
        d.document.source_bytes = 600; d.document.segment_count = 1
        const first = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'A' + 'x'.repeat(238) + 'X', excerpt_truncated: true, start_byte: 0, end_byte: 240, pages: [0] }
        const second = { ...first, column: 301, excerpt_start_column: 241, excerpt: 'Y' + 'x'.repeat(59) + 'B' + 'x'.repeat(179), start_byte: 240, end_byte: 480 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }, { query: 'XY', matching_lines: 0, shown: 0, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [] }]
      },
      (d: typeof sample) => {
        // Every line matching AB also matches A, including omitted lines.
        d.document.source_bytes = 17; d.document.segment_count = 1
        const hits = [4, 5, 6].map(line => ({ line, column: 1, excerpt_start_column: 1, excerpt: 'AB', excerpt_truncated: false, start_byte: (line - 1) * 3, end_byte: (line - 1) * 3 + 2, pages: [0] }))
        d.document.searches = [{ query: 'A', matching_lines: 3, shown: 3, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: hits }, { query: 'AB', matching_lines: 6, shown: 3, omitted: 3, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: hits }]
      },
      (d: typeof sample) => {
        // Two individually possible page claims cannot assign the same byte to different pages.
        d.document.source_bytes = 16484; d.document.segment_count = 2
        const first = { line: 1, column: 16204, excerpt_start_column: 16144, excerpt: 'x'.repeat(60) + 'A' + 'x'.repeat(179), excerpt_truncated: true, start_byte: 16143, end_byte: 16383, pages: [0] }
        const second = { ...first, column: 16443, excerpt_start_column: 16383, excerpt: 'x'.repeat(60) + 'B' + 'x'.repeat(41), start_byte: 16382, end_byte: 16484, pages: [1] }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => { d.document.source_bytes = 32769; d.document.segment_count = 3; d.document.searches[0].matches[0].pages = [0, 2] },
      (d: typeof sample) => { d.document.path = 'docs/file.md\u202e' },
    ]
