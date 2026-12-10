"""Lets you run `python -m stos_toolkit <tool> ...`."""
import sys

from .cli import main

sys.exit(main())
