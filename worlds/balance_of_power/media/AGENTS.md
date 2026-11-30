# Binary assets here are adjudicated

The four advisor portraits are Chris Crawford's 64x64 1-bit faces from *Balance
of Power: The 1990 Edition*, MIT licensed (see `../content/CRAWFORD_LICENSE.txt`),
taken unchanged from the [bop1990 port](https://github.com/bentlartson/bop1990).
They are under 1 KB each, so they are ordinary git blobs rather than LFS objects
(`../.gitattributes`); `manifest.json` records their size, mode and sha256.
Nothing in CI reads their bytes. Add further art from the same source the same
way, and pause before this set grows past a few dozen files.
