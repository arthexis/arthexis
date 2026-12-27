# Private destination lookup · review prototype

The selector is disabled by default. In isolated Django tests only, inject
`settings.ANNUAL_VISIBLE_INDEX = private_index(snapshot, terms, pointers)`
from apps.annual.selector. Use the actual SHA-256 of the supplied annual.json,
a mapping of visible IDs to lists of normalized clue roots and an iterable of
(triple of visible IDs, legacy record ID) pairs. Never load whole campaign files
or narrative annotations into the application. Keep the index outside source
control and browser storage. Tests use invented term assignments.

In a seeded lab sign in as the current owner and open a private campaign at
`/1967/mesa/<pk>`. Choose Consultar destinos. The three controls post repeated
card fields with CSRF protection. No public entry point or persistence.
Dismiss results with Sin destino. No write, draft or publication follows.
Do not enable in production until a separate approval and recovery rehearsal.

Legacy coordinates belong to one digest only. Require reviewed revision 1,
unchanged published pointer, seed, date, full text, place, category and ordered
citations, or an exact period, position and full listing. Month-only listings
never link to a made-up day. Corrections and missing targets drop out.
Each stable identifier includes the source batch and SHA-256 of canonical
JSON for kind, period and complete row. The 21 stories and 33 listings under
review in #871 have 54 distinct fingerprints. Nineteen bare positions collide
with #862. They are excluded until separately published and reindexed.

An exact reviewed pointer stands apart from up to three text suggestions.
Three different words must support the three clues. Maximize title (3) and
body or listing (2) points and order ties by frozen target ID. Flag tied
leaders or disagreement with the reviewed choice. A score is not a probability.
