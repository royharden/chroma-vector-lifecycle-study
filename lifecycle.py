"""Explicit-vector synthetic lifecycle. No model, query, or persistence claims."""
import math
import uuid


def validate(ids, vectors):
    if not ids or len(ids) != len(set(ids)) or len(ids) != len(vectors):
        raise ValueError("unique IDs and one vector per ID required")
    if any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("nonempty string IDs required")
    for vector in vectors:
        if len(vector) != 2 or any(isinstance(x, bool) or
                                 not isinstance(x, (int, float)) or
                                 not math.isfinite(x) for x in vector):
            raise ValueError("finite two-dimensional numeric vectors required")


def snapshot(collection):
    result = collection.get(ids=["a", "b"], include=["embeddings"])
    embeddings = result["embeddings"]
    if embeddings is None or len(result["ids"]) != len(embeddings):
        raise ValueError("unaligned response")
    return sorted((key, [float(x) for x in vector])
                  for key, vector in zip(result["ids"], embeddings))


def change(collection, ids, vectors, delete_ids, *, omit_delete=False):
    validate(ids, vectors)
    if len(delete_ids) != len(set(delete_ids)) or set(ids) & set(delete_ids):
        raise ValueError("delete IDs must be unique and disjoint from updates")
    requested = ids + delete_ids
    found = collection.get(ids=requested, include=[])["ids"]
    if set(found) != set(requested):
        raise ValueError("missing record; no mutation performed")
    collection.update(ids=ids, embeddings=vectors)
    if delete_ids and not omit_delete:
        collection.delete(ids=delete_ids)


def assert_report(report):
    assert report["before"] == [("a", [1.0, 0.0]), ("b", [0.0, 1.0])]
    assert [key for key, _ in report["after"]] == ["a"]
    assert len(report["after"][0][1]) == 2
    assert all(math.isclose(x, y, abs_tol=1e-6)
               for x, y in zip(report["after"][0][1], [0.5, 0.5]))
    assert report["count"] == 1
    assert report["deleted_absent"] is True


def audit(client, *, omit_delete=False):
    name = "osi50-" + uuid.uuid4().hex
    collection = client.create_collection(name, embedding_function=None)
    try:
        assert collection._embedding_function is None
        ids, vectors = ["a", "b"], [[1, 0], [0, 1]]
        validate(ids, vectors)
        collection.add(ids=ids, embeddings=vectors)
        before = snapshot(collection)
        change(collection, ["a"], [[0.5, 0.5]], ["b"], omit_delete=omit_delete)
        report = {"before": before, "after": snapshot(collection),
                  "count": collection.count(),
                  "deleted_absent": collection.get(ids=["b"], include=[])["ids"] == []}
        assert_report(report)
        return report
    finally:
        client.delete_collection(name)
        assert name not in [c.name for c in client.list_collections()]
