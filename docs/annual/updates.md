# Dating public articles

The date on an edition is always in 1967. The separate updates index shows
editorial incorporation or approval in Monterrey time. It makes no claim about
when a web server first exposed a page.

## Recording a new import before deployment

1. In commit A add a separately named batch and register it once in
   `apps/annual/management/commands/seed_annual.py` (`source()`). Keep prior
   batches immutable. Use stable, unique seeds. The database importer and the
   bundled edition both read this source. No date is required to read a story.
2. On the same branch inspect the committed copy with `git show HEAD`. Record
   the real incorporation commit and its committer date with offset using
   `git show -s --format='%H %cI' HEAD`. Preserve that commit in history.
   Obtain the batch fingerprint from that checkout, replacing the sample label:

   ```sh
   python manage.py shell -c 'from apps.annual.archive import bundled, digest; print(digest(bundled()[2]["Historical chronicles XXVI"]))'
   ```
3. In commit B add the label and tuple (ISO timestamp, full commit SHA,
   fingerprint) in `apps/annual/archive.py`. Update the expected counts and
   latest batch in tests. If the copy changes or a rebase rewrites A, repeat
   the evidence step for the final content commit. Do not predict a merge SHA.
4. Run `python -m pytest tests/apps/annual`. CI compares all imported seed and
   revision identities against dated records and checks fingerprints of the
   actual copy. The reviewer independently checks `git show -s --format='%H %cI' SHA`
   and the batch at that SHA against the candidate, including after rebase.
   Shallow CI and the deployed application need no Git access. The original
   27 entries use already verified main integration commits through batch XXV.
   The seven expanded revisions are part of batch I.

Missing or invalid evidence puts affected records last with a stable fragment
tie-breaker and “Sin fecha acreditada”. A seed run, Atlas-only change, test,
build or deployment cannot supply an editorial timestamp.

## Live edits

Only the latest approved public version is listed. Compare consecutive approved
versions by title, body, place, category, the ordered source list and the credit
actually shown in Fuentes. Reordering sources or removing a visible credit
changes what readers see. Internal provenance and review notes do not. Use the
approval time of the last visible change. Drafts and private campaigns are excluded.
