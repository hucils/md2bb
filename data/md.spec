# Markdown token specification, used by src/bbcode.py to build World Anvil BBCode.
#
# Format: keywords (one per line), a '%' line, then tokens as pairs of lines:
# an identifier, then its regex. Tokens are tried in the order listed, so the
# first one that matches wins. ^ and $ match at the start and end of a line.
#
# A line starting with '#' is a comment. To start a regex with '#' or '%',
# write it as [#] or [%]. Spaces at the start and end of a line are ignored,
# so write a space there as [ ].

# Markdown has no keywords
%

# ---------------------------------------------------------------
# Block tokens: these only match at the start of a line
# ---------------------------------------------------------------

# Opening or closing line of a fenced code block, e.g. ``` or ```python
CODE_FENCE
^[ \t]*`{3,}[^\n`]*$

# Heading marker, e.g. "## "
HEADING
^#{1,6}(?:[ \t]+|$)

# Row between a table's header and body, e.g. |:---|:---:|---:|
TABLE_SEP
^(?=[^\n]*\|)[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$

# Separator line (a line of dashes under text makes that text a level 2 heading)
HR
^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$

# A line of ='s under text makes that text a level 1 heading
SETEXT
^=+[ \t]*$

# Unordered list item marker, including its indentation
ULIST
^[ \t]*[*+-][ \t]+

# Ordered list item marker, including its indentation
OLIST
^[ \t]*\d+[.)][ \t]+

# Block quote marker
BLOCKQUOTE
^[ \t]*>[ \t]?

# ---------------------------------------------------------------
# Inline tokens
# ---------------------------------------------------------------

# Backslash-escaped punctuation, e.g. \*
ESCAPE
\\[\\`*_{}\[\]()<>#+\-.!|~=]

# Pre-formatted text, e.g. `text`
CODE_SPAN
`[^`\n]+`

# Image, e.g. ![alt text](address)
IMAGE
!\[[^\]\n]*\]\([^)\s]+(?:[ \t]+"[^"\n]*")?\)

# Link, e.g. [text](address) or [text](address "title")
LINK
\[[^\]\n]+\]\([^)\s]+(?:[ \t]+"[^"\n]*")?\)

# Link in angle brackets, e.g. <https://example.com>
ANGLE_LINK
<https?://[^\s<>]+>

# Bare link, e.g. www.example.com (punctuation at the end is left out)
AUTOLINK
(?:https?://|www\.)[^\s<>\[\]]*[^\s<>\[\].,;:!?)'"*_~]

# Heading anchor at the end of a line, e.g. {#my-anchor}
HEADING_ID
[ \t]*\{#[A-Za-z][\w-]*\}[ \t]*$

# Emphasis delimiters: **bold**, __underline__, ~~strikethrough~~, *italic*, _italic_
DELIM
\*\*|__|~~|\*|_

# Table cell separator
PIPE
\|

SPACE
[ \t]+

# A run of plain text
TEXT
[^\s\\`*_~\[\]|!{(<]+

# Any other single character
CHAR
[^\n]
