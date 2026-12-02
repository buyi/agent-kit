# Delivery evidence v1

Save artifacts privately in the task directory. The manifest is an index of evidence, not a semantic oracle. References below are relative to the manifest directory; every ref has the artifact's current SHA-256. The generic runtime additionally pins the original sources and captures accepted file hashes.

```json
{
  "schema":"loopit-delivery/1",
  "goal":"Original authorized goal",
  "build":"git SHA plus installed build ID",
  "platforms":["ios","android"],
  "requirements":[{"id":"R1","text":"Original acceptance requirement"}],
  "sources":[{"id":"doc","kind":"feishu","url":"original URL","version":"revision or observed timestamp","ref":{"path":"requirements.md","sha256":"..."}},{"id":"page","kind":"h5","url":"original H5 URL","version":"observed timestamp","ref":{"path":"h5-source.md","sha256":"..."}}],
  "interactions":[{"id":"I1","requirements":["R1"],"ref":{"path":"h5-observations.json","sha256":"..."}}],
  "specs":[{"id":"S1","requirements":["R1"],"interactions":["I1"],"ref":{"path":"spec.md","sha256":"..."}}],
  "implementation":[{"id":"C1","specs":["S1"],"ref":{"path":"implementation.diff","sha256":"..."}}],
  "cases":[{"id":"login","requirements":["R1"],"platform":"ios","build":"git SHA plus installed build ID","status":"pass","deviceKind":"physical","ref":{"path":"ios-login.json","sha256":"..."}}],
  "reviews":[{"id":"consistency","verdict":"pass","rationale":"Source semantics, interaction transitions, spec and implementation reviewed against the acceptance cases","ref":{"path":"review.md","sha256":"..."}}]
}
```

The original root contract must separately pin the expected requirement IDs, requested platform list and expected case matrix. Invoke validator with `--contract original-contract.json`; otherwise it cannot distinguish a deliberately reduced case list from the complete request. Contract:

```json
{"goal":"Original authorized goal","requirements":["R1"],"platforms":["ios","android"],"cases":[{"id":"login","platform":"ios"},{"id":"login","platform":"android"}]}
```

Root check example: `{"id":"delivery-coverage","kind":"command","argv":["python3","/Users/buyi/yongyue/skill/shared-skills/loopit-feature-delivery/scripts/validate_delivery.py","artifacts/feature/delivery.json","--contract","artifacts/feature/original-contract.json"],"inputs":["artifacts/feature/delivery.json","artifacts/feature/original-contract.json","all referenced local artifacts"]}`. Replace the illustrative final input with real paths; preserve the contract as a pinned root input. Do not omit the contract in production acceptance.

The validator deliberately cannot prove a Feishu document was actually read, an H5 action was performed, a diff meets semantics or a physical device was used. Review native tool receipts and device-harness traces, record judgement with refs, and disclose any unverified part. Fixture evidence exercises this validator only.
