# md2bb
A continued fork of a script (now a script collection) to transform .md files into World Anvil BBCode and vice versa.

The original repo didn't work and even this one barely works.

## Usage

> python3 main.py character.md 

Markdown -> World Anvil BBCode. Saves character.txt next to the input.

> python3 bb2md.py "my-stuff/"

World Anvil BBCode -> Markdown. Takes files or folders (every .txt in them),
and saves a .md next to each one. Existing .md files are skipped unless you
pass --force. Use --out-dir FOLDER to save them elsewhere, or -p to only print.

Run the tests with: python3 -m unittest discover tests
