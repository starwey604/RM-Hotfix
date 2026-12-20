"""Rebuild the complete 2027 dataset from the pinned PDF sources."""

from . import parse_books, pdf_assets, publish


def main():
    for code in pdf_assets.sources():
        pdf_assets.extract(code)
    parse_books.main()
    publish.publish()


if __name__ == "__main__":
    main()
