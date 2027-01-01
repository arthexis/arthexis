# Public news geography

The opening figure at /1967/atlas is a modern orientation aid. The existing
61 resource cards, contextual anchors and dated return path are independent.
No third-party scripts, tiles, browser geocoding, tracking or new runtime
dependencies. With scripting disabled the city and article lists still work.

## Editorial contract

An optional immutable NewsFocus belongs to a single Revision, never to all
articles having a common Place. Canonical place and provenance are required.
City points use WGS84 latitude and longitude rounded to two decimal places,
constrained in the database. They describe a city, not an incident address.
Region/country rows have no coordinates. Unresolved datelines stay untouched.
The public projection uses the reader's reviewed published historical query,
same whole-year fallback and same date path and fragment. It ignores campaign
and Drift parameters. Provenance notes are not projected into the HTML.

The first review in apps/annual/focus_v1.py links 30 original stories,
including 29 within the frame across ten cities, one in London. At that snapshot the remaining
814 entries include ambiguous and unreviewed locations. Their paginated
index keeps the original place. The frame extends to northern South America
without implying a verified story in every region. City markers group by
screen distance on resize. Small dots retain the individual city positions.
The reading list remains available independently of the grouped counts.

The review sheet binds a seed, date, version, literal dateline and SHA-256 of
the UTF-8 title, LF and body. The original article and citations remain the
evidence for its location. Only the representative city coordinates come
from the gazetteer. A correction has no inherited point. Migration 0004
adds a separate table and inserts only exact reviewed imports. Replaying
seed_annual fills missing matches, leaving existing assignments untouched.
Keep v1 frozen. For later batches review the event against the cited copy,
resolve any homonyms, add an independent versioned sheet, migration, seed
and bundled lookup, and update parity tests. Never batch-match a country
name to its capital. No public write endpoint or geocoder is provided.

## Cartography

[Made with Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/).
Natural Earth vector data are public domain. No political boundaries are
drawn. These are modern generalized coastlines, not a survey of 1967.

- [Land 1:50m v4.1.0](https://naturalearth.s3.amazonaws.com/50m_physical/ne_50m_land.zip)
  SHA-256 0b8e670cf80dce9cbebe2a193bc44ba5602758c22e1fa603980553646d7ff162.
- [Populated Places Simple 1:50m v5.1.2](https://naturalearth.s3.amazonaws.com/50m_cultural/ne_50m_populated_places_simple.zip)
  SHA-256 a6ebb4be4672de4cd2b94b04cdc9a1bd5a5cb684d28c0e75f535152e5f07a296.

The catalogue retains each Natural Earth NAME. Check the country and point
geometry against the cited layer before rounding. Offline generation of
coast.html used pyshp 3.2.1 and Shapely 2.2.0. Intersect each land shape
with the longitude/latitude rectangle [-123,-55] × [0,39], simplify with
tolerance 0.077 degrees preserving topology, omit parts under 0.009 square
degrees and export exterior rings. Project with x = 16 × (longitude + 123),
y = 16 × (39 − latitude), rounding to integers in a 1088 × 624 view box.
Discard degenerate rings. The 71 retained paths omit small islands and
inland waters. Nothing is fetched at page load except local site resources.

Run scripts/check_annual_map.py against a local server with ATLAS_PORT and
CHROMIUM set. ATLAS_CAPTURE_DIR optionally records 320, 390 and 1366 px views.
