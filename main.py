from src.bbcode import BBCodeConverter
from src.parser import Tokenizer
from src.spec import SpecBuilder, SpecError
from pathlib import Path
import argparse
import sys


DEFAULT_SPEC = Path(__file__).resolve().parent / 'data' / 'md.spec'


# Parse arguments
# -------------------------------------

parser = argparse.ArgumentParser(
    description='Convert a Markdown file into World Anvil BBCode')

parser.add_argument('input_file', type=str, nargs='?', default='-',
    help='Path to Markdown file to convert, or - to read from stdin (default: -)')

parser.add_argument('--output', '-o', type=str, default=None, metavar='FILE',
    help='Path to text file to save the BBCode to, or - to only print it '
         '(default: the input file with a .txt extension)')

parser.add_argument('--spec', type=str, default=str(DEFAULT_SPEC),
    help='Path to language specification file (default: data/md.spec)')

parser.add_argument('--show-spec', '-s', action='store_true', dest='show_spec',
    help='Show parsed language specification')

parser.add_argument('--tokens', '-t', action='store_true',
    help='Print the tokens of the input instead of converting it to BBCode')

args = parser.parse_args()


# Build language spec and input data
# -------------------------------------

try:
    spec = SpecBuilder(args.spec).get_spec()
except (SpecError, OSError) as error:
    sys.exit(f'Error in language specification: {error}')

if args.show_spec:
    print(spec)

try:
    if args.input_file == '-':
        statements = sys.stdin.read()
    else:
        with open(args.input_file, 'r', encoding='utf-8') as fin:
            statements = fin.read()
except OSError as error:
    sys.exit(f'Error reading input: {error}')


# Parse input into Tokens
# -------------------------------------

tokenizer = Tokenizer(spec)

if args.tokens:
    try:
        for token in tokenizer.tokenize(statements):
            print(token)
    except RuntimeError as error:
        sys.exit(f'Error: {error}')
    sys.exit()


# Convert Tokens into BBCode
# -------------------------------------

try:
    bbcode = BBCodeConverter(tokenizer).convert(statements)
except RuntimeError as error:
    sys.exit(f'Error: {error}')

sys.stdout.write(bbcode)


# Save BBCode as a text file
# -------------------------------------

# By default the text file goes next to the input file: character.md -> character.txt
output = args.output
if output is None and args.input_file != '-':
    input_path = Path(args.input_file)
    output_path = input_path.with_suffix('.txt')
    if output_path == input_path:
        # Never overwrite the input file
        output_path = input_path.with_suffix('.bbcode.txt')
    output = str(output_path)

if output is not None and output != '-':
    try:
        with open(output, 'w', encoding='utf-8') as fout:
            fout.write(bbcode)
    except OSError as error:
        sys.exit(f'Error saving output: {error}')

    print(f'Saved to {output}', file=sys.stderr)
