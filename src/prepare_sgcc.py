"""
Download the public SGCC electricity-theft dataset and join its split zip into data.csv.

The dataset is split in three files (data.zip, data.z01, data.z02). Normal unzip tools
often fail on this kind of split zip, so this script joins the pieces itself.

Source: https://github.com/henryRDlab/ElectricityTheftDetection
Please cite: Zheng, Yang, Niu, Dai, Zhou, "Wide and Deep Convolutional Neural Networks
for Electricity-Theft Detection to Secure Smart Grids", IEEE Trans. Industrial
Informatics, vol. 14, no. 4, pp. 1606-1615, 2018.

Run from the project root:  python src/prepare_sgcc.py
"""
import os
import struct
import urllib.request
import zlib

FOLDER = "dataset/sgcc"
BASE = "https://raw.githubusercontent.com/henryRDlab/ElectricityTheftDetection/master/"
PARTS = ["data.z01", "data.z02", "data.zip"]   # order matters
OUT = os.path.join(FOLDER, "data.csv")

os.makedirs(FOLDER, exist_ok=True)

if os.path.exists(OUT):
    print(f"{OUT} already exists, nothing to do.")
    raise SystemExit

# 1. download the three pieces (about 52 MB in total)
for name in PARTS:
    path = os.path.join(FOLDER, name)
    if not os.path.exists(path):
        print(f"Downloading {name} ...")
        urllib.request.urlretrieve(BASE + name, path)

# 2. join the pieces in order
raw = b"".join(open(os.path.join(FOLDER, n), "rb").read() for n in PARTS)

# 3. the first 4 bytes are a split-archive marker, then a normal zip file header follows
assert raw[4:8] == b"PK\x03\x04", "Unexpected file format - did the download finish?"
name_len, extra_len = struct.unpack("<HH", raw[4 + 26: 4 + 30])
data_start = 4 + 30 + name_len + extra_len

# 4. decompress the raw deflate stream
decoder = zlib.decompressobj(-15)
csv_bytes = decoder.decompress(raw[data_start:])
assert decoder.eof, "Decompression ended early - a part may be damaged."

with open(OUT, "wb") as f:
    f.write(csv_bytes)
print(f"Saved {OUT} ({len(csv_bytes) / 1e6:.0f} MB). You can delete the .z01/.z02/.zip parts now.")
