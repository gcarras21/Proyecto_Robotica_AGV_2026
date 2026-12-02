"""Main GUI launcher for the AGV 7-DOF Teach Pendant."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from main_qt import main

if __name__ == '__main__':
    main()
