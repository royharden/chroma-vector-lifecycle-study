import hashlib
import importlib.metadata
from pathlib import Path
import subprocess
import unittest
import uuid
import sys

from lifecycle import audit, change, snapshot, validate


class LifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert importlib.metadata.version("chromadb") == "1.5.8"
        root = Path(__file__).resolve().parent
        installed = root / ".deps" / "chromadb"
        reference = root.parent / "chroma-reference"
        pin = "124a6cb7331cda1efc48a48390c25409fce22423"
        git_prefix = ["git", "--no-optional-locks", "-C", str(reference)]
        head = subprocess.check_output(
            [*git_prefix, "rev-parse", "HEAD"], text=True, timeout=10
        ).strip()
        if head != pin:
            raise RuntimeError(f"Chroma reference HEAD is {head}, expected {pin}")
        upstream = reference / "chromadb"
        # Gate source/API origin before creating the client.
        for relative in ("__init__.py", "config.py", "api/client.py",
                         "api/models/Collection.py", "api/models/CollectionCommon.py",
                         "api/rust.py", "telemetry/product/posthog.py",
                         "telemetry/opentelemetry/__init__.py"):
            actual = (installed / relative).read_bytes().replace(b"\r\n", b"\n")
            expected = (upstream / relative).read_bytes().replace(b"\r\n", b"\n")
            assert hashlib.sha256(actual).digest() == hashlib.sha256(expected).digest(), relative
        import chromadb
        from chromadb.config import Settings
        cls.chroma = chromadb
        assert chromadb.__version__ == "1.5.8"
        assert Path(chromadb.__file__).resolve().parent == installed
        cls.settings = Settings(anonymized_telemetry=False,
                                chroma_otel_granularity="none",
                                chroma_otel_collection_endpoint="")
        assert cls.settings.anonymized_telemetry is False
        assert cls.settings.chroma_otel_granularity == "none"
        assert "onnxruntime" not in sys.modules, "model runtime initialized"
        print("package/API origin and telemetry configuration verified", flush=True)

    def setUp(self):
        self.client = self.chroma.EphemeralClient(settings=self.settings)
        self.addCleanup(self.client.close)

    def tearDown(self):
        self.assertNotIn("onnxruntime", sys.modules)

    def test_repeatable_lifecycle(self):
        first = audit(self.client)
        self.assertEqual(first, audit(self.client))
        print(first, flush=True)

    def test_delete_mutation_is_killed(self):
        with self.assertRaises(AssertionError):
            audit(self.client, omit_delete=True)

    def test_invalid_inputs_leave_existing_records_unchanged(self):
        name = "osi50-" + uuid.uuid4().hex
        col = self.client.create_collection(name, embedding_function=None)
        try:
            col.add(ids=["a", "b"], embeddings=[[1, 0], [0, 1]])
            before = snapshot(col)
            for ids, vectors, deletes in (
                (["a", "a"], [[1, 0], [0, 1]], []),
                (["a"], [[1, 2, 3]], []),
                (["a"], [[float("nan"), 0]], []),
                (["a"], [[0, float("inf")]], []),
                (["missing"], [[1, 0]], []),
                (["a"], [[1, 0]], ["missing"]),
            ):
                with self.subTest(ids=ids, vectors=vectors, deletes=deletes):
                    with self.assertRaises(ValueError):
                        change(col, ids, vectors, deletes)
                    self.assertEqual(before, snapshot(col))
                    self.assertEqual(2, col.count())
        finally:
            self.client.delete_collection(name)
            self.assertNotIn(name, [c.name for c in self.client.list_collections()])

    def test_add_prevalidation(self):
        for ids, vectors in ((["a", "a"], [[1, 0], [0, 1]]),
                             (["a"], [[1]]), (["a"], [[float("-inf"), 0]])):
            with self.assertRaises(ValueError):
                validate(ids, vectors)


if __name__ == "__main__":
    unittest.main()
