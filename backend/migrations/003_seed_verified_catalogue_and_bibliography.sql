-- Seed verified catalogue metadata and an openly licensed CPA bibliography item.
-- These records do not grant image rights to the underlying manuscripts.

CREATE UNIQUE INDEX IF NOT EXISTS archival_sources_catalog_uri_uidx
    ON archival_sources (catalog_uri)
    WHERE catalog_uri IS NOT NULL;

CREATE TABLE IF NOT EXISTS research_bibliography (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    citation_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    creators TEXT NOT NULL,
    publisher TEXT NOT NULL,
    publication_date DATE,
    doi TEXT,
    source_uri TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT 'book',
    language_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    license_id BIGINT REFERENCES licenses(id) ON DELETE RESTRICT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS research_bibliography_title_idx
    ON research_bibliography (title);

INSERT INTO archival_sources (
    institution, collection_name, shelfmark, title, catalog_uri,
    bibliographic_citation, notes
)
VALUES
(
    'Vatican Apostolic Library',
    'Vat.sir.',
    'Vat. sir. 19',
    'Gospel Lectionary (Christian Palestinian Aramaic sections)',
    'https://www.syri.ac/vat-sir-19',
    'syri.ac, “Vat. sir. 19” manuscript catalogue record.',
    'Catalogue metadata only. syri.ac reports an approximate date of 1030 CE and CPA language identification. This record does not assert permission to reproduce manuscript images.'
),
(
    'Vatican Apostolic Library',
    'Vat.sir.',
    'Vat. sir. 628',
    'Fragment of the Life of Abraham Qidunaya',
    'https://www.syri.ac/vat-sir-628',
    'syri.ac, “Vat. sir. 628” manuscript catalogue record.',
    'Catalogue metadata only. syri.ac reports an approximate date of 600 CE and CPA language identification. This record does not assert permission to reproduce manuscript images.'
),
(
    'St. Catherine''s Monastery',
    'Sinai Syriac collection',
    'Sinai Syr. 8',
    'Old Testament Lectionary (Prophetologion), including CPA leaves',
    'https://www.syri.ac/sinai-syr-8',
    'syri.ac, “Sinai Syr. 8” manuscript catalogue record.',
    'Catalogue metadata only. syri.ac reports an approximate date of 1000 CE and identifies CPA and Syriac content; it notes that the Library of Congress catalogue labels this item Syriac Manuscripts 7. No image rights are asserted.'
),
(
    'The National Library of Israel',
    'Sinai Syriac collection',
    'Sinai Syr. 243',
    'Pentekostarion',
    'https://www.syri.ac/sinai-syr-243',
    'syri.ac, “Sinai Syr. 243” manuscript catalogue record.',
    'Catalogue metadata only. syri.ac reports an approximate date of 1300 CE and identifies CPA and Syriac content. No image rights are asserted.'
)
ON CONFLICT (catalog_uri) WHERE catalog_uri IS NOT NULL DO NOTHING;

INSERT INTO licenses (
    license_code, name, rights_holder, license_uri, terms_note,
    allows_display, allows_download, allows_redistribution,
    allows_training, attribution_required, review_status, reviewed_by, reviewed_at
)
VALUES (
    'CC-BY-4.0-ECF-CPA-2026',
    'Creative Commons Attribution 4.0 International (CC BY 4.0)',
    'Emiliano Fiori and Mara Nicosia; Edizioni Ca’ Foscari',
    'https://creativecommons.org/licenses/by/4.0/',
    'Verified for the 2026 open-access edited volume “Christian Palestinian Aramaic. New Perspectives on Language and Texts” only. This permission does not extend to manuscript images or third-party material discussed in the volume. Attribution and citation are required. Training permission is not enabled in Tirs.',
    TRUE, TRUE, TRUE, FALSE, TRUE,
    'verified', 'Tirs rights review: publisher license statement', NOW()
)
ON CONFLICT (license_code) DO NOTHING;

INSERT INTO research_bibliography (
    citation_key, title, creators, publisher, publication_date, doi,
    source_uri, resource_type, language_codes, license_id, notes
)
SELECT
    'fiori-nicosia-2026-cpa',
    'Christian Palestinian Aramaic. New Perspectives on Language and Texts',
    'Emiliano Fiori and Mara Nicosia (eds.)',
    'Edizioni Ca’ Foscari - Venice University Press',
    DATE '2026-05-13',
    '10.30687/979-12-5742-018-5',
    'https://edizionicafoscari.unive.it/en/edizioni/libri/979-12-5742-018-5/',
    'edited_book',
    ARRAY['en', 'fr'],
    l.id,
    'Peer-reviewed open-access volume. Publisher states CC BY 4.0. Tirs stores bibliographic metadata only; full text and third-party images are not copied into this database.'
FROM licenses AS l
WHERE l.license_code = 'CC-BY-4.0-ECF-CPA-2026'
ON CONFLICT (citation_key) DO NOTHING;
