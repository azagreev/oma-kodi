"""Повторная загрузка фотографий в build/downloads. Основная сборка работает без сети."""

import argparse
import re
from io import BytesIO

import requests
from PIL import Image

if __package__:
    from .output_paths import ROOT, checked_file, prepare_outputs
else:
    from output_paths import ROOT, checked_file, prepare_outputs

MANIFEST = ROOT / "assets" / "photos" / "sutochno" / "pics.txt"
OUTPUT = ROOT / "build" / "downloads"
URL_PATTERN = re.compile(
    r"https://static\.sutochno\.ru/doc/files/objects/0/989/983/820x553/[0-9a-f]+\.jpg"
)


def source_urls() -> list[str]:
    urls = MANIFEST.read_text(encoding="utf-8-sig").splitlines()
    if not urls or not all(URL_PATTERN.fullmatch(url) for url in urls):
        raise ValueError("Unexpected image address in pics.txt")
    return urls


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Скачать копии изображений")
    args = parser.parse_args()
    urls = source_urls()
    if not args.download:
        print(f"{len(urls)} URLs verified locally. Use --download for network access.")
        return
    targets = prepare_outputs(OUTPUT, (f"{index}.jpg" for index in range(len(urls))))
    with requests.Session() as session:
        for index, url in enumerate(urls):
            result = session.get(url, timeout=20, allow_redirects=False)
            if result.status_code != 200:
                raise RuntimeError(f"Photo {index}: HTTP {result.status_code}")
            with Image.open(BytesIO(result.content), formats=("JPEG",)) as image:
                image.verify()
            checked_file(targets[f"{index}.jpg"]).write_bytes(result.content)
            print(f"{index + 1}/{len(urls)}")


if __name__ == "__main__":
    main()
