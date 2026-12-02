# Chroma explicit-vector lifecycle study

This study uses synthetic two-dimensional vectors with Chroma's embedded,
in-memory client. It checks add, read, update, delete, and collection cleanup.
It uses explicit vectors with the embedding function disabled. The study
covers a single process and a disposable collection.

## Run locally

Use x86-64 Ubuntu Linux, Python 3.10, Git, and libseccomp.so.2. Place a clean
checkout of [chroma-core/chroma](https://github.com/chroma-core/chroma) at
`../chroma-reference` relative to this repository. Check it out at
[`124a6cb7331cda1efc48a48390c25409fce22423`](https://github.com/chroma-core/chroma/commit/124a6cb7331cda1efc48a48390c25409fce22423).
The runner reads this external checkout for comparison.

Provision the locked PyPI dependencies into this study's local target. This
provisioning step can use the network.

```sh
python3 -m pip --isolated install --disable-pip-version-check --no-cache-dir \
  --index-url https://pypi.org/simple --target .deps -r requirements-lock.txt
python3 -S offline.py --gate-only
python3 -S offline.py
```

The runner uses a process-local Linux filter that denies network operations.
It checks both the parent and a child process before it imports Chroma. The
tests verify the installed package version and location, the reference
checkout's HEAD, and eight selected Python sources against the pinned
checkout. The installed Chroma 1.5.8 wheel contains release binaries. The
source comparison covers the eight selected Python files.

The lifecycle checks pair IDs with returned vectors, verify the final record
count and deletion, and confirm invalid inputs leave existing records intact.
The suite also checks that skipping deletion fails the expected-state
assertion. Each collection is deleted in cleanup and its absence is checked.

Chroma is an external Apache-2.0 dependency. See its
[pinned license](https://github.com/chroma-core/chroma/blob/124a6cb7331cda1efc48a48390c25409fce22423/LICENSE).
