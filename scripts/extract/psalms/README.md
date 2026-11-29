# How Spurgeon's Psalms 111–119 were cut from their source

`build_spurgeon5.py` made the Psalms 111–119 entries of
`library/comments/spurgeon-psalms/PSA.json` from Volume V of *The Treasury of
David* (archive.org `thetreasuryofdav00spuruoft`). The scan was saved with
`../romans/fetch_scan.py spurgeon-psalms thetreasuryofdav00spuruoft "PSALM    CXI. "`.
The script uses the helpers in `../romans/` (`scanclean.py` reads the OCR
text, `chunk.py` packs entries) and is run from the repository root. It
replaces only Psalms 111–119 and leaves the entries for the other psalms,
which were cut earlier, as they are. It is not part of the site build or CI.
