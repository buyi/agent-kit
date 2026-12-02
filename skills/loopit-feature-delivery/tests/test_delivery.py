import copy
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("validator", Path(__file__).resolve().parents[1]/"scripts/validate_delivery.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        # Explicit fixtures, not genuine Feishu or device records.
        (self.root/"fixture.txt").write_text("validator fixture only")
        ref = {"path":"fixture.txt","sha256":hashlib.sha256(b"validator fixture only").hexdigest()}
        self.contract = {"goal":"goal","requirements":["R1"],"platforms":["ios","android"],"cases":[{"id":"case","platform":p} for p in ["ios","android"]]}
        self.data = {"schema":"loopit-delivery/1","goal":"goal","build":"build1","platforms":["ios","android"],
            "requirements":[{"id":"R1","text":"behavior"}],
            "sources":[{"id":k,"kind":k,"url":"fixture://source","version":"1","ref":ref} for k in ["feishu","h5"]],
            "interactions":[{"id":"I1","requirements":["R1"],"ref":ref}],
            "specs":[{"id":"S1","requirements":["R1"],"interactions":["I1"],"ref":ref}],
            "implementation":[{"id":"C1","specs":["S1"],"ref":ref}],
            "cases":[{"id":"case","requirements":["R1"],"platform":p,"build":"build1","status":"pass","deviceKind":"physical","ref":ref} for p in ["ios","android"]],
            "reviews":[{"id":"review","verdict":"pass","rationale":"fixture","ref":ref}]}

    def test_complete_declared_coverage(self):
        self.assertEqual(v.validate(self.data,self.root,self.contract)["status"],"pass")

    def test_missing_case_scope_reduction_rejected(self):
        self.data["cases"].pop()
        with self.assertRaisesRegex(ValueError,"cases changed"):
            v.validate(self.data,self.root,self.contract)

    def test_changed_hash_and_path_escape_rejected(self):
        (self.root/"fixture.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError,"hash changed"):
            v.validate(self.data,self.root,self.contract)
        self.data["sources"][0]["ref"]["path"] = "../outside"
        with self.assertRaises((ValueError,OSError)):
            v.validate(self.data,self.root,self.contract)

    def test_failed_case_old_build_simulator_and_missing_semantics_rejected(self):
        for field, value in [("status","fail"),("build","old"),("deviceKind","simulator")]:
            data = copy.deepcopy(self.data)
            data["cases"][0][field] = value
            with self.subTest(field=field),self.assertRaises(ValueError):
                v.validate(data,self.root,self.contract)
        self.data["reviews"][0]["verdict"] = "fail"
        with self.assertRaisesRegex(ValueError,"semantic review"):
            v.validate(self.data,self.root,self.contract)

    def test_broken_provenance_and_original_requirement_rejected(self):
        data = copy.deepcopy(self.data)
        data["specs"][0]["interactions"] = ["unknown"]
        with self.assertRaises(ValueError):
            v.validate(data,self.root,self.contract)
        self.data["requirements"].append({"id":"R2","text":"another"})
        with self.assertRaisesRegex(ValueError,"requirements changed"):
            v.validate(self.data,self.root,self.contract)


if __name__ == "__main__":
    unittest.main()
