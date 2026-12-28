"""Retain operational diagnostics without source lines, raw exception text or host paths."""
from collections import Counter
from pathlib import PurePosixPath

LIMIT = 500
MESSAGES = {
    'PartialParsing': 'The parser could only read part of the file. Check the indicated syntax and file format.',
    'ParseError': 'The parser could not interpret the input. Check the syntax and file format.',
    'LexicalError': 'The parser could not read a token. Check the encoding and syntax.',
    'SyntaxError': 'The input contains syntax the parser could not interpret.',
    'Timeout': 'Processing exceeded a time limit. Review the recorded resource settings.',
    'TimeoutError': 'Processing exceeded a time limit. Review the recorded resource settings.',
    'OutOfMemory': 'Processing ran out of memory. Check available server memory.',
    'InvalidRuleSchemaError': 'The rule configuration was rejected. Check compatibility with the installed runtime.',
    'RuleParseError': 'The runtime could not parse a rule definition.',
    'PatternParseError': 'The runtime could not parse a rule pattern.',
    'SemgrepCoreError': 'The scanner reported an internal processing error.',
    'Other': 'The scanner did not provide a recognized error type.',
}


def summarize_errors(errors, copied):
    known = set(copied)
    counts, items = Counter(), []
    for entry in errors:
        error = entry if isinstance(entry, dict) else {}
        kind = error.get('type')
        if isinstance(kind, list):
            kind = kind[0] if kind else None
        if not isinstance(kind, str) or kind not in MESSAGES:
            kind = 'Other'
        counts[kind] += 1
        if len(items) >= LIMIT:
            continue
        spans = error.get('spans')
        span = spans[0] if isinstance(spans, list) and spans and isinstance(spans[0], dict) else {}
        path = error.get('path') or span.get('file') or span.get('path')
        path = str(PurePosixPath(path)) if isinstance(path, str) else None
        start = error.get('start') or span.get('start')
        start = start if isinstance(start, dict) else {}
        position = {k: v for k, v in start.items() if k in ('line', 'col') and type(v) is int and v > 0}
        items.append({'category': kind, 'message': MESSAGES[kind],
                      'path': path if path in known else None, **position})
    return {'counts': dict(counts), 'items': items, 'truncated': len(errors) > LIMIT}
