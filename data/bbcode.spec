# World Anvil BBCode token specification, used by src/markdown.py to build Markdown.
#
# Same format as md.spec: keywords, a '%' line, then pairs of lines (an
# identifier, then its regex). Tokens are tried in the order listed.

# BBCode has no keywords
%

# World Anvil mention, e.g. @[Quen](Article:179a032f-...). Kept as it is, so a
# mention of an article called "Quote" isn't read as a [quote] tag.
MENTION
@\[[^\]\n]*\]\([^)\n]*\)

# Closing tag, e.g. [/b]
CLOSE_TAG
\[/[A-Za-z][A-Za-z0-9]*\]

# Opening tag, with an optional argument: [b], [url:address], [url=address], [h2|anchor]
OPEN_TAG
\[[A-Za-z][A-Za-z0-9]*(?:[:=|][^\]\n]*)?\]

# A run of plain text
TEXT
[^\[@\n]+

# Any other single character
CHAR
[^\n]
