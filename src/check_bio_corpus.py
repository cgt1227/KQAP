"""Check the shared five-fold BIO corpus; invalid annotations report the source line."""
import sys

from data import *  # Compatibility with the original diagnostic script.
from train import main


if __name__ == "__main__":
    main(["--split-only", *sys.argv[1:]])
