# M5 — Kraken HTR: rights, dataset, and evaluation protocol

## Purpose

M5 introduces a reproducible handwritten-text-recognition workflow for Christian
Palestinian Aramaic (CPA). It does not assume that a generic Syriac model is a CPA
model, and it does not label a model as CPA-capable until a held-out CPA evaluation
supports that claim.

Kraken is selected because it supports historical/non-Latin material, right-to-left
text, PAGE XML/ALTO, trainable segmentation and recognition, and line-level evaluation.
The HTR runtime is isolated from the FastAPI service.

## Rights gate

A line enters a supervised dataset only if all conditions hold at snapshot time and
again at export time:

1. The manuscript page is published.
2. Both the manuscript image license and the transcription-text license are verified and explicitly grant model-training permission.
3. The line geometry has an explicit independent expert review in M4.
4. The transcription revision is independently reviewed.
5. A separate authenticated expert explicitly approves that exact revision for HTR.
6. The approved revision is the latest revision for its line.
7. No `uncertain` or `restored` reading annotation is present. Such readings are held
   until an explicit scholarly transcription policy is established.

Display, download, redistribution, and training are separate permissions. A dataset
export is a private training copy, not a public download or redistribution grant.
Training approvals can be revoked. Revocation invalidates dependent dataset snapshots
and marks models trained from those snapshots as revoked. When an approval is revoked
through the API, the corresponding private export directory is purged immediately when
the shared HTR volume is available. If license rights are withdrawn directly through
rights administration, the database marks affected exports/models revoked; run
`purge-revoked` to remove their files. Dataset export rechecks current eligibility.

## Dataset construction

An expert/admin creates a named, versioned dataset snapshot through:

- `GET /api/v1/expert/htr/training-licenses`\n- `POST /api/v1/expert/transcriptions/{revision_id}/training-approval`
- `POST /api/v1/expert/htr/datasets`
- `GET /api/v1/expert/htr/datasets/{export_id}`

An admin can revoke a snapshot. Training approvals can be revoked by experts/admins.

The snapshot records the exact revision, page-image license, transcription-text license, training approval, image SHA-256, and split for
each line. Splits are assigned deterministically by manuscript identity (80/10/10
buckets), never by individual line, to prevent pages from the same manuscript from
leaking across train, validation, and test partitions. For a small corpus, some splits
may be empty; this is reported rather than silently moving lines across partitions.

Export is performed in the isolated HTR environment:

```bash
cd backend
pip install -r requirements-htr.txt
python -m app.htr_dataset export <export_id> --output /secure/private/path/cpa-htr-v1
```

The exporter runs in the optional Docker Compose `htr` profile, which shares the
private manuscript volume read-only and writes dataset copies to a separate private
HTR volume. Build and run it with:

```bash
docker compose --profile htr build htr
docker compose --profile htr run --rm htr export <export_id>
docker compose --profile htr run --rm htr purge-revoked
```

The exporter produces PAGE XML 2019-07-15 files and source page images in separate
train/validation/test folders, plus a manifest and SHA-256 digest. It verifies source
image hashes, validates geometry against image bounds, and checks eligibility again.
If permissions changed after snapshot creation, export fails closed. Export directories
are constrained to the private HTR volume; their relative storage keys are recorded
privately, never returned by the API.

The exporter preserves the reviewed Syriac Unicode text exactly. It does not silently
normalize, transliterate, expand abbreviations, or infer restored characters.

## Kraken runtime

The API container does not install Kraken or PyTorch. The separate
`backend/requirements-htr.txt` pins Kraken 7.3.0 and the
`backend/Dockerfile.htr` builds a separate worker image.

Kraken's PAGE XML workflow is compatible with line baselines, polygons, and Unicode
transcriptions. The generated XML is intended for inspection and compilation with
Kraken's `ketos compile`; do not start training until a non-empty and reviewed dataset
exists in the relevant split.

Typical workflow after a rights-approved export:

```bash
ketos compile -f xml -o train.arrow train/*.xml
ketos compile -f xml -o validation.arrow validation/*.xml
ketos compile -f xml -o test.arrow test/*.xml
ketos train -f binary --base-dir R -u NFC --no-normalize-whitespace \
  -t train.arrow -e validation.arrow -o checkpoints
ketos test -f binary --base-dir R -u NFC --no-normalize-whitespace \
  -m checkpoints/model_best.safetensors -e test.arrow
```

The example uses right-to-left base direction and NFC as an explicit model-training
normalization choice. The exported PAGE XML and stored scholarly transcription remain
unchanged; the chosen normalization must be recorded with the model/evaluation. Before
adopting NFC as the project's standard, compare it against NFD and no-normalization
metrics on a reviewed pilot set, especially for Syriac combining marks and diacritics.

Training/evaluation parameters and model artifacts must be recorded in a model card
and the HTR model registry before any model can be marked validated. Kraken accepts
PAGE XML as a source for segmentation and recognition training, and its test command
reports CER, WER, and character-confusion information.

## Evaluation protocol

Report at minimum:

- Character Error Rate (CER), with the exact Unicode normalization policy stated.
- Word Error Rate (WER), with the tokenization/whitespace policy stated.
- Test line count, character count, word count, and manuscript count.
- Per-manuscript and per-hand/script subgroup results when sample size permits.
- Confidence calibration and error examples, not only a single aggregate score.
- Baseline segmentation quality separately from recognition quality.

The test set is held out by manuscript and must not be used for training, fine-tuning,
hyperparameter selection, or early stopping. A model is not considered validated if
the test split is empty or if the corpus is too small to support a meaningful estimate.

## Current limitations

- No real CPA corpus has yet been ingested, exported, or used for a training run.
- No pretrained Syriac model is assumed to be suitable for CPA.
- Confidence calibration remains future research work: raw Kraken decoder scores are
  uncalibrated and must not be interpreted as scholarly certainty.
- HTR predictions enter Tirs as unreviewed suggestions; they do not become scholarly
  transcriptions until a human expert reviews them.


## M5 phase 2 — model registry and held-out evaluation

The registry records model metadata, artifact SHA-256, the artifact's declared
license, engine/version, and the exact exported training snapshot. Model files
are not uploaded to or served by the API in this phase; operators must keep
artifacts in controlled private storage and verify the digest before use.

Endpoints:

- `POST /api/v1/expert/htr/models` — register a candidate model.
- `GET /api/v1/expert/htr/models` and `GET /api/v1/expert/htr/models/{id}` — list
  model provenance and evaluation history.
- `POST /api/v1/expert/htr/models/{id}/evaluations` — record a held-out test
  evaluation, including CER, WER, counts, report SHA-256, Unicode normalization,
  whitespace policy, and evaluation method.
- `POST /api/v1/admin/htr/models/{id}/validate` — an administrator other than
  the model registrant records an explicit validation decision and rationale.

A model can be registered only against an exported snapshot with non-empty
training and validation partitions. Evaluation uses only the snapshot's test
partition and verifies that its manuscript IDs do not overlap with the model's
training or validation manuscripts. The submitted line count must match the
test partition. The API records reported metrics and provenance; it does not
recompute CER/WER from raw predictions in this phase.

No arbitrary CER/WER acceptance threshold is imposed. Validation is an explicit
administrative scholarly decision based on the recorded report, corpus size,
normalization policy, manuscript diversity, and error analysis. This is not
equivalent to declaring a generally accurate CPA model. A revoked training
snapshot continues to revoke dependent model records through the migration
009 trigger.

This phase established model registration and held-out evaluation metadata. The later
phases below add private artifact handling, inference, isolated training, and automated
evaluation workers. Their implementation does not mean that real CPA training has run.


## M5 phase 3 — private inference jobs

Processing permission is a separate license field (`allows_processing`), denied
by default for all existing licenses. It is not inferred from display, download,
redistribution, or training rights. An expert/admin can queue inference only for
a published page whose license is verified and explicitly permits processing,
and only with a validated model whose private artifact has been uploaded and
matched to its registered SHA-256 digest.

The artifact endpoint accepts only `.safetensors` files up to 512 MiB, verifies
the file's safetensors header and registered SHA-256, and stores it under the
private HTR volume. The worker re-checks the page's processing permission and
model validation state before and after inference, verifies both source-image
and model checksums, and only uses expert-reviewed line geometry.

Kraken inference uses the 7.3 Python API with existing reviewed baselines and
polygons. It does not silently create segmentation geometry. Every prediction
becomes a new `origin='htr'`, `review_status='unreviewed'` transcription
revision linked to its model and optional confidence. It is never exposed by
public reviewed-transcription endpoints. An independent expert must review it
through the existing transcription review workflow.

Run the worker with:

```bash
docker compose --profile htr run --rm htr-worker
```

No model or manuscript content is seeded. No real inference has been run in
this phase because no CPA model or manuscript images have been supplied.


Inference outputs are also subject to the transcription's own display rights.
A verified page-image display license does not automatically authorize public
display of recognized text. Public transcription and annotation reads require a
separate verified text license with `allows_display = true`; legacy text rows
without a text license remain hidden from public reads.


## M5 phase 4 — bilingual HTR workspace

The authenticated expert/admin HTR workspace lists dataset snapshots, registers
model metadata, computes a selected safetensors file's SHA-256 in the browser,
uploads it privately, records held-out evaluations, and allows an independent
administrator to validate a candidate. It lists only pages whose processing
permission is currently verified and queues inference against validated models.
Job status and generated draft revision IDs are visible for follow-up review.
The interface is available in English and Arabic. It does not expose model
artifacts or unreviewed predictions publicly.


## M5 phase 5 — raw confidence provenance

Inference revisions now preserve Kraken's raw decoder-output confidence sequence,
the associated cut geometry, and the method used to compute a simple mean summary.
The UI labels these values as raw and uncalibrated. Kraken's output units are not
assumed to align one-to-one with Unicode code points, particularly for scripts
with combining marks. No calibration curve, confidence threshold, or scholarly
certainty label is inferred from these raw values. A separate calibration study
requires a representative, independently reviewed CPA test corpus.


## M5 phase 6 — isolated recognition training jobs

Experts/admins can queue a recognition training job against an exported snapshot.
The isolated trainer verifies the snapshot manifest and current training rights,
requires non-empty train/validation/test splits with no manuscript overlap, and
compiles each split separately. Kraken's training command receives only the
train and validation datasets. The held-out test split is compiled separately
and used only by `ketos test` after training.

Supported architectures are VGSL and PP-OCRv6. Training parameters are bounded
and the experiment configuration is generated by the worker, not accepted as
arbitrary shell commands or YAML from the client. The trainer stores candidate
weights privately, registers the artifact checksum and user-supplied artifact
license declaration, and preserves a private test report hash. A candidate
model is not validated or made public by completing training.

Run the worker with:

```bash
docker compose --profile htr run --rm htr-trainer
```

No training job has been run because no reviewed CPA corpus with all three
manuscript-level splits has been supplied. Kraken 7.3 documentation specifies
PAGE XML compilation, binary manifests, recognition training, and a separate
held-out `ketos test` step.


## M5 phase 7 — verified held-out evaluation

Model evaluation is now a server-executed job rather than user-entered CER/WER.
The expert queues a candidate model and an exported, rights-eligible dataset.
The isolated evaluator checks the model checksum, immutable manifest, every PAGE
XML and image hash, current training eligibility, and manuscript-level separation
from the model's training and validation manuscripts.

Only the dataset's `test` split is evaluated. Kraken recognition predictions
are compared with the exact reviewed Unicode text embedded in PAGE XML. Tirs
computes micro-aggregated CER and WER over Unicode code points and
Unicode-whitespace words, with normalization explicitly set to `none`.
The private JSON report records the dataset manifest hash, test manuscript IDs,
line/page counts, method, metrics, and its own SHA-256. It contains no copied
manuscript text or page images.

Manual CER/WER submission is disabled. Administrator model validation accepts
only a completed evaluation created by the isolated evaluator. The report is
available through an authenticated, checksum-verified endpoint.

Run the evaluation worker with:

```bash
docker compose --profile htr run --rm htr-evaluator
```

The worker is not a calibration procedure: raw Kraken decoder scores remain
uncalibrated and must not be interpreted as scholarly certainty. Statistical
calibration requires a representative, independently reviewed calibration set
and is a separate research task.


## Rights revocation and private derivative cleanup

Administrators can revoke a candidate or validated model through the audited
model-revocation endpoint. Revoking a source training approval or license
invalidates its dataset snapshots and dependent models/jobs. File deletion is
performed by the private maintenance task, not by a database trigger:

```bash
docker compose --profile htr run --rm htr-maintenance
```

The task purges revoked dataset exports, model artifacts, training run
directories derived from revoked datasets/jobs, and revoked evaluation reports.
It is safe to rerun after partial failures; database object keys are cleared only
after the corresponding private files are removed.

Worker jobs also expire abandoned running leases: six hours for inference,
48 hours for evaluation, and 72 hours for training. Expired jobs are marked
failed and are not silently restarted, preventing duplicate inference/training.


Processing permission is administered separately from display, download, redistribution,
and training rights. The bilingual HTR workspace exposes the license register to
administrators and records a reason for every grant or revocation. Enabling processing
is rejected unless the license record is already verified. Revocation invalidates
queued/running inference jobs through the database trigger.


## CPA source register

See [CPA manuscript source catalogue](cpa-manuscript-source-register.md) for verified
catalogue references, image-source licenses, transcription references, and the
separate rights checks required before a page can enter a training snapshot.
