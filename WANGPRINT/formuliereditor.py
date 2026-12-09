"""WANGprint formulier-editor - startbestand.

    python formuliereditor.py [pad\\naar\\formulieren.toml]

Zonder pad opent de editor wangprint/formulieren.toml naast dit bestand.
"""
import sys

from formuliereditor.venster import main

if __name__ == "__main__":
    sys.exit(main())
