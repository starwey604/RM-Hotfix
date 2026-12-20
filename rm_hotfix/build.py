"""Rebuild the complete 2027 dataset from the pinned PDF sources."""

from . import parse_books, pdf_assets


def main():
    for code in pdf_assets.sources():
        pdf_assets.extract(code)
    parse_books.main()


if __name__ == "__main__":
    main()
