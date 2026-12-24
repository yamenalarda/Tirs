# M5 CPA Data Sources and Rights Register

This register identifies real, citable CPA manuscript sources that can support M5
operational validation and later training. It deliberately distinguishes catalogue
metadata, manuscript-image rights, transcription rights, and AI/HTR permissions.

## 1. Codex Climaci Rescriptus (CCR)

- Repository: Museum of the Bible, collection ID `MS.000149.1-.86`.
- CPA content: Western/Christian Palestinian Aramaic undertexts, with portions
  from several earlier manuscripts incorporated into the palimpsest.
- Source record: https://collections.museumofthebible.org/artifacts/32858-codex-climaci-rescriptus-uncial-0250
- Image downloads: https://www.museumofthebible.org/ccr-creative-commons-licensed-images
- Published image license: Creative Commons Attribution-ShareAlike 4.0 International
  (CC BY-SA 4.0), as stated on the Museum's image page. Each image download includes
  its own attribution/credit text file; retain that file with the image.
- Image types include color and multispectral images, plus selected high-resolution
  folio files. Preserve the exact source filename and image checksum.
- The currently linked individual downloads on the Museum image page are labelled
  CCR_047r through CCR_064v. These are not CPA training pages: the scholarly study
  of the nine astronomical leaves identifies folios 47–54 and 64 as Greek
  astronomical undertext (folio 55 appears blank). Do not import those individual
  downloads into the CPA corpus.
- The CPA Gospel manuscript CCR I is documented by Phillips (2024) on folios
  112, 80, 73, 105, 78, 75, 107, 110, 77, 76, 79, 74, 108, 111, 106, and 109
  (recto and verso sides). The matching image files must be obtained and mapped
  to these folio identifiers before they can be used as CPA image data.
- Scholarly transcription reference: Kim Phillips, "Codex Climaci Rescriptus i:
  Text, Codicology, and Paratextual Features", *Aramaic Studies* 22 (2024), pp. 12–73,
  DOI 10.1163/17455227-bja10049. The article identifies its publication license as
  CC BY 4.0 and describes a fresh transcription of CCR i.
- Important: do not assume the article's transcription is line-aligned to every
  downloadable image. A qualified reviewer must map folio, side, undertext, line
  boundaries, and transcription before a revision can be used as HTR ground truth.
- CCR is one physical codex/shelfmark for split purposes. Its multiple reused
  under-manuscripts must not be treated as independent train/validation/test
  manuscripts without scholarly identification and a defensible provenance map.

## 2. Sinai Syr. 8 / Library of Congress Syriac Manuscripts 8

- Syri.ac catalogue record: https://www.syri.ac/sinai-syr-8
- Library of Congress record: https://www.loc.gov/item/00279386243-ms/
- Syri.ac identifies the manuscript as a mixed Christian Palestinian Aramaic and
  Syriac Old Testament lectionary and notes that the final two pages contain CPA.
- The LOC record exposes 153 digitized sequence images and identifies the collection
  as public domain. Its public-domain statement applies to the LOC collection images;
  it does not validate the language identification or folio mapping by itself.
- Before import, confirm the exact two CPA image canvases against Syri.ac/scholarly
  folio references. Do not label the other Syriac pages as CPA.
- Cite the LOC credit line: "Library of Congress Collection of Manuscripts in
  St. Catherine's Monastery, Mt. Sinai".

## 3. Sinai Manuscripts Digital Library / Sinai Palimpsests Project images

- Digital library: https://sinaimanuscripts.library.ucla.edu/
- Sinai Palimpsests Project: https://www.emelibrary.org/sinai-palimpsests-project/
- Sinai Library Digitization Project: https://www.emelibrary.org/sinai-library-digitization-project/
- The project describes a collaboration among St. Catherine's Monastery, EMEL, and
  UCLA Library. Its published project material states that manuscript images are
  courtesy of the Monastery, copyright © 2017 St. Catherine's Monastery and EMEL,
  and may not be reproduced or used without express written permission.
- Therefore, portal access or free registration is not a reuse license. Any user-
  reported permission from the Monastery/EMEL must be documented with the actual
  correspondence or permission record and its scope before image ingestion.
- Record separate permission for private processing, public display, download/
  redistribution, and AI/HTR training. Do not mark any of these as granted solely
  because an account can view the images.

## 3. Sinai New Finds CPA manuscript objects (UCLA / St. Catherine's data portal)

The Sinai Manuscripts Data Portal provides structured, scholarly descriptions of
several distinct manuscript objects and their CPA undertext layers. These are
valuable for identifying real CPA folios and keeping manuscript-level splits
separate, but the catalogue records alone are not image downloads or image licenses.

### Sinai CPA NF frag 5

- Record: https://d-w-sinaidataportal01.library.ucla.edu/manuscripts/z14m95mw
- Ark: `ark:/21198/z14m95mw`
- Four folios; parchment bifolio/fragments; 9th–10th-century overtext.
- CPA undertexts include Isaiah (f. 1), Daniel (f. 2), and unidentified text
  (ff. 1bis, 2bis), with undertext origin described as early 6th–7th century.
- Treat this as one manuscript object, not multiple independent manuscripts.

### Sinai Georgian NF M 19

- Record: https://d-w-sinaidataportal01.library.ucla.edu/manuscripts/z16d68k3
- Ark: `ark:/21198/z16d68k3`
- Georgian codex dated 980 CE; the portal describes numerous CPA undertexts,
  including Matthew, a lectionary, Cyril of Jerusalem's Catecheses, Dormition
  of the Virgin, Jeremiah, and other fragments.
- The undertext folios belong to one physical codex and must remain in one
  manuscript-level split.
- The portal identifies CPA undertexts in Matthew (f. 1), Cyril of Jerusalem's
  Catecheses (ff. 2–3, 6–7, 55, 60), Dormition material (ff. 4–5 and 8–9),
  Jeremiah (ff. 10–11), a lectionary (f. 58), unidentified text (ff. 59 and 62),
  and Pseudo-Chrysostom's *On Penitence* (f. 61). Several of these folios also
  carry Greek undertexts. Record the exact layer, not just the folio, and never
  treat the folio's overtext or Greek undertext as CPA.

### Sinai Georgian NF M 55

- Record: https://d-w-sinaidataportal01.library.ucla.edu/manuscripts/z1d50wzn
- Ark: `ark:/21198/z1d50wzn`
- Georgian codex dated to the 10th century; the portal identifies CPA undertext
  fragments including Mark (ff. 19–20) and an unidentified text.
- The portal links Georgian NF M 13 as disjecta membra of NF M 55. Keep those
  fragments linked as one reconstructed manuscript unit for corpus splitting
  unless a specialist establishes a different physical relationship.
- Treat it as distinct from NF M 19 and NF frag 5, subject to expert confirmation.

The portal's metadata is useful for page/layer identification, but does not by
itself grant access to, or rights in, manuscript images. Before adding image bytes,
attach the actual repository permission or applicable image license and record
whether it explicitly permits processing, display, redistribution, and AI/HTR
training separately.

## 4. Vat. sir. 19

- Syri.ac catalogue record: https://www.syri.ac/vat-sir-19
- Digital Vatican Library collection: https://digi.vatlib.it/mss/Vat.sir
- Syri.ac identifies the manuscript as CPA, approximately 1030 CE, Gospel Lectionary.
- The Digital Vatican Library site states that its content is protected and that
  images/text may not be reproduced without Vatican Library authorization.
- Do not ingest or process its images under an assumed public-domain license.
  Attach the relevant written permission or a verified license record first.

## 5. Vat. sir. 628

- Syri.ac catalogue record: https://www.syri.ac/vat-sir-628
- Syri.ac identifies it as a CPA fragment of the Life of Abraham Qidunaya,
  approximately 600 CE.
- A digitized-manuscript link is not supplied in the Syri.ac record. Do not invent
  an image URL or treat catalogue metadata as image access.

## 6. Sinai Syr. 243

- Syri.ac catalogue record: https://www.syri.ac/sinai-syr-243
- Syri.ac identifies it as a mixed CPA/Syriac Pentecostarion, approximately 1300 CE.
- The precise Library of Congress item mapping and the CPA folio range must be
  confirmed before any images are imported. Do not infer that every page is CPA.

## Rights and training policy

1. A catalogue entry is not an image license.
2. A public-domain or CC license on an image does not automatically license a
   separately published transcription, edition, annotation, or modern scholarly text.
3. Store separate rights records for manuscript images and transcription text.
4. Processing, display, redistribution/download, and model training remain separate
   permissions in Tirs. Do not infer one from another.
5. Keep source-specific attribution, license URI, version, rights holder, evidence
   URL, and any written permission record with every imported object.
6. A model-training item is eligible only after image and transcription training
   permissions are independently verified, the transcription revision and geometry
   are reviewed, and an independent authenticated expert approval is recorded.
7. Never mix Syriac-only pages into a CPA dataset. Uncertain dialect/page identity
   remains excluded pending expert confirmation.
8. Keep original files immutable; record SHA-256 hashes and create working derivatives
   privately. Do not commit manuscript images or private artifacts to GitHub.

## M5 operational readiness

The currently linked CCR individual downloads are Greek astronomical leaves and are
not CPA training examples. CCR remains a high-value CPA source, but its separately
identified CPA folios must be matched to their corresponding image files before
intake. Sinai Syr. 8 is a candidate source for validating mixed-dialect page exclusion
and page-level language scoping. Neither source should be described as a complete
train/validation/test corpus until exact image-to-text alignment, expert review, and
manuscript-level split sufficiency are verified.
