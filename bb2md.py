from src.markdown import MarkdownConverter
from src.parser import Tokenizer
from src.spec import SpecBuilder, SpecError
from pathlib import Path
import argparse
import sys


SPEC = Path(__file__).resolve().parent / 'data' / 'bbcode.spec'


# Parse arguments
# -------------------------------------

parser = argparse.ArgumentParser(
    description='Convert World Anvil BBCode into Markdown (the opposite of main.py)')

parser.add_argument('inputs', type=str, nargs='*', default=['-'], metavar='INPUT',
    help='BBCode files, folders (every .txt file in them is converted), '
         'or - to read from stdin and print the Markdown (default: -)')

parser.add_argument('--out-dir', '-o', type=str, default=None, metavar='FOLDER',
    help='Folder to save the Markdown files in (default: next to each input file)')

parser.add_argument('--print', '-p', action='store_true', dest='print_only',
    help='Print the Markdown instead of saving it')

parser.add_argument('--force', '-f', action='store_true',
    help='Overwrite Markdown files that already exist')

args = parser.parse_args()


# Build the converter
# -------------------------------------

try:
    converter = MarkdownConverter(Tokenizer(SpecBuilder(str(SPEC)).get_spec()))
except (SpecError, OSError) as error:
    sys.exit(f'Error in language specification: {error}')


def convert(bbcode: str, name: str) -> str:
    markdown = converter.convert(bbcode)
    if converter.unknown_tags:
        tags = ', '.join(sorted(converter.unknown_tags))
        print(f'{name}: kept as text: {tags}', file=sys.stderr)
    return markdown


# Read from stdin
# -------------------------------------

if args.inputs == ['-']:
    sys.stdout.write(convert(sys.stdin.read(), 'stdin'))
    sys.exit()


# Find the files to convert
# -------------------------------------

files = []
failed = False

for name in args.inputs:
    path = Path(name)
    if path.is_dir():
        found = sorted(path.glob('*.txt'))
        if not found:
            print(f'{path}: no .txt files in this folder', file=sys.stderr)
            failed = True
        files.extend(found)
    elif path.is_file():
        files.append(path)
    else:
        print(f'{path}: no such file or folder', file=sys.stderr)
        failed = True

out_dir = Path(args.out_dir) if args.out_dir else None
if out_dir and not args.print_only:
    out_dir.mkdir(parents=True, exist_ok=True)


# Convert and save each file
# -------------------------------------

saved = 0

for path in files:
    output = (out_dir or path.parent) / (path.stem + '.md')

    if not args.print_only:
        if output.resolve() == path.resolve():
            print(f'{path}: skipped, the Markdown would overwrite it', file=sys.stderr)
            failed = True
            continue
        if output.exists() and not args.force:
            print(f'{path}: skipped, {output} already exists (use --force to overwrite)',
                  file=sys.stderr)
            failed = True
            continue

    try:
        markdown = convert(path.read_text(encoding='utf-8'), str(path))
    except (OSError, UnicodeDecodeError, RuntimeError) as error:
        print(f'{path}: {error}', file=sys.stderr)
        failed = True
        continue

    if args.print_only:
        if len(files) > 1:
            print(f'<!-- {path} -->')
        sys.stdout.write(markdown)
        continue

    try:
        output.write_text(markdown, encoding='utf-8')
    except OSError as error:
        print(f'{output}: {error}', file=sys.stderr)
        failed = True
        continue

    saved += 1

if not args.print_only:
    print(f'Saved {saved} Markdown file(s)', file=sys.stderr)

sys.exit(1 if failed else 0)
