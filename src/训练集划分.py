"""Generate the BERT five-fold validation manifest using the training entry point."""
import sys

from train import main


if __name__ == "__main__":
    main(["--split-only", *sys.argv[1:]])
