#!/usr/bin/env python3
"""Rewrite files to strict ASCII, replacing mojibake-prone typographic Unicode
with ASCII equivalents (per the no-mojibake rule). Run after refreshing any
vendored copy under vendor/skills/ so the whole bundle stays ASCII-only.

Usage:
    python3 scripts/sanitize_ascii.py $(find vendor/skills -name '*.md')

This script is itself pure ASCII: it names codepoints with chr(0xXXXX) rather
than embedding literal glyphs, so it never trips the bundle's own ASCII check.
"""
import sys
import pathlib
import unicodedata

# Banned codepoint -> ASCII replacement.
REPL = {
    chr(0x00A0): ' ',     # non-breaking space
    chr(0x2013): '-',     # en dash
    chr(0x2192): '->',    # right arrow
    chr(0x2190): '<-',    # left arrow
    chr(0x2194): '<->',   # left-right arrow
    chr(0x2191): '^',     # up arrow
    chr(0x2193): 'v',     # down arrow
    chr(0x21D2): '=>',    # double right arrow
    chr(0x21D0): '<=',    # double left arrow
    chr(0x21D4): '<=>',   # double left-right arrow
    chr(0x2260): '!=',    # not equal
    chr(0x2264): '<=',    # less-or-equal
    chr(0x2265): '>=',    # greater-or-equal
    chr(0x2248): '~=',    # approximately
    chr(0x00D7): 'x',     # multiplication sign
    chr(0x00F7): '/',     # division sign
    chr(0x00B1): '+/-',   # plus-minus
    chr(0x2705): '[OK]',  # white heavy check mark
    chr(0x274C): '[X]',   # cross mark
    chr(0x2318): 'Cmd',   # place of interest / command key
    chr(0x00E9): 'e',     # e-acute (transliterate for strict ASCII)
    chr(0x201C): '"',     # left double quotation mark
    chr(0x201D): '"',     # right double quotation mark
    chr(0x2018): "'",     # left single quotation mark
    chr(0x2019): "'",     # right single quotation mark / apostrophe
    chr(0x2026): '...',   # horizontal ellipsis
    chr(0x2022): '*',     # bullet
    chr(0x00B0): ' deg',  # degree sign
    chr(0x221E): 'inf',   # infinity
    chr(0x2502): '|',     # box drawing vertical
    chr(0x2500): '-',     # box drawing horizontal
    chr(0x251C): '|',     # box drawing vertical-and-right (tree branch)
    chr(0x2514): '\\',    # box drawing up-and-right (tree last branch)
    chr(0x2715): 'x',     # multiplication x (close glyph)
    chr(0x26A0): '(!)',   # warning sign
    chr(0x26A1): '*',     # high voltage
    chr(0xFE0F): '',      # variation selector-16 (emoji presentation, drop)
    chr(0x300A): '<',     # CJK left double angle bracket
    chr(0x300B): '>',     # CJK right double angle bracket
    chr(0x00A7): 'section ',  # section sign
    chr(0x00B7): '.',     # middle dot (used as separator)
    chr(0x00AE): '(R)',   # registered trademark
    chr(0x00A9): '(C)',   # copyright
    chr(0x2122): '(TM)',  # trademark
    chr(0x20AC): 'EUR ',  # euro sign
    chr(0x00A3): 'GBP ',  # pound sign
    chr(0x2197): '->',    # north-east arrow
    chr(0x2198): '->',    # south-east arrow
    chr(0x2196): '<-',    # north-west arrow
    chr(0x2199): '<-',    # south-west arrow
    chr(0x00DF): 'ss',    # eszett
    chr(0x00E6): 'ae', chr(0x00C6): 'AE',  # ae ligature
    chr(0x0153): 'oe', chr(0x0152): 'OE',  # oe ligature
    chr(0x00F8): 'o', chr(0x00D8): 'O',    # o-slash (no NFKD decomposition)
}

EM_DASH = chr(0x2014)

def sanitize(text):
    # Handle space-em-space first so we get " - " instead of "  -  ".
    text = text.replace(' ' + EM_DASH + ' ', ' - ')
    text = text.replace(EM_DASH, ' - ')
    for bad, good in REPL.items():
        text = text.replace(bad, good)
    # Fallback: strip diacritics from any remaining accented Latin letters
    # (e-acute -> e, u-umlaut -> u, o-umlaut -> o). Anything that does NOT
    # reduce to clean ASCII letters/digits is left untouched on purpose, so
    # the bundle's ASCII gate still fails loud on a genuinely unknown glyph
    # (emoji, CJK, unmapped symbol) rather than silently mangling it.
    out = []
    for ch in text:
        if ord(ch) < 0x80:
            out.append(ch)
            continue
        ascii_eq = ''.join(c for c in unicodedata.normalize('NFKD', ch)
                           if 0x20 <= ord(c) < 0x7F)
        out.append(ascii_eq if ascii_eq and all(c.isalnum() for c in ascii_eq) else ch)
    return ''.join(out)

def main(paths):
    for f in paths:
        p = pathlib.Path(f)
        p.write_text(sanitize(p.read_text(encoding='utf-8')), encoding='utf-8')
        print("sanitized", f)

if __name__ == '__main__':
    main(sys.argv[1:])
