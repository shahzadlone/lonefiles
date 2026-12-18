#!/usr/bin/env -S python3 -IB
"""Compatibility entry point for personal harnesses and audited vault operations."""
from pathlib import Path
import sys

project = Path.home() / '~~' / 'lonevault'
if not (project / 'lonevault_core.py').is_file():
    sys.exit('Install the trusted Lonevault checkout at ~/~~/lonevault first.')
sys.path.insert(0, str(project))
import lonevault_core as core

# Retain the old adapter until the owner verifies the encrypted replacement.
core.GATEWAY_FILE = Path.home() / '.config/source-llm/key'
ROOT, visit, lookup, main = core.ROOT, core.visit, core.lookup, core.main

if __name__ == '__main__':
    core.run()
