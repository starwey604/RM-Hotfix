"""Rebuild the active and historical datasets from the pinned PDF sources."""

from . import history, parse_books, pdf_assets, publish


def main():
    for code in pdf_assets.sources():
        pdf_assets.extract(code)
    parse_books.main()
    for manifest in history.manifests():
        history.prepare(manifest)
    publish.publish()


if __name__ == "__main__":
    main()
