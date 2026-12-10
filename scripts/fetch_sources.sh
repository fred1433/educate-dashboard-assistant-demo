#!/usr/bin/env bash
# Download the two public sources once and check the PDF hash.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw/codab
curl -sSL -o data/raw/PLE2020_SUMMARY_STATISTICS.pdf https://uneb.ac.ug/wp-content/uploads/2021/07/PLE2020_SUMMARY_STATISTICS.pdf
echo "9ebf8bff17c4d3fb473d9614aac9e0ca529a21397d6cc9e0ffcdb1c002a05951  data/raw/PLE2020_SUMMARY_STATISTICS.pdf" | shasum -a 256 -c -
curl -sSL -o data/raw/codab/geo.zip "https://data.humdata.org/dataset/6d6d1495-196b-49d0-86b9-dc9022cde8e7/resource/fa822898-42f6-4fb4-96fe-3443b2d1eb87/download/uga_admin_boundaries.geojson.zip"
(cd data/raw/codab && unzip -o -q geo.zip uga_admin1.geojson uga_admin2.geojson)
