# Navigation QA gate (user journey acceptance)

A change is not accepted merely because its service returns the expected data.
The user must be able to reach and use the feature through the supported entry
point. This gate is reusable across products with human-facing interfaces.
Select only the cases relevant to the story and its quality/risk policy; do not
require a browser farm or exhaustive combinations for an ordinary link fix.

## Gate contract

For each affected journey, record the product, story, entry point (actual link,
menu, deep link or form), actor/role, relevant inputs and expected visible
outcome. Include the exact candidate revision and environment in the result.

1. Follow an emitted link via the real router and request middleware, not a
   direct call to the handler. Test canonical and externally shared entry URLs,
   including recognized inert attribution metadata when appropriate.
2. Assert the expected screen title, content/control or state, not only HTTP
   200. Check the real filter/form state and meaningful data with an appropriate
   fixture; cover the empty state when applicable.
3. Verify functional parameters survive navigation, sorting and pagination.
   Invalid, duplicated or unauthorized functional inputs must fail safely.
   Never silently discard permission, redirect, command or approval inputs.
4. Check role boundaries and expected login/redirect behavior. Verify private
   pages have no-store and do not expose protected content to other roles.
5. Run the relevant tests on the exact PR head in existing CI. After deployment,
   repeat the bounded smoke journey on the installed revision, verifying
   canonical data and service health. Use the real authenticated browser for
   changes that depend on clicks, rendering, JavaScript or mobile layout.
   Record unavailable browser checks as not run, not as pass.

Evidence: case ID, expected and observed outcome, revision, environment,
timestamp and test/run or receipt reference; no credentials, session cookies,
raw private records or sensitive query values. Record failure, fix and repeat
the failed case before accepting the story. Distinguish automated request-level
acceptance from visual/browser acceptance. A failed required case blocks
acceptance; a nonapplicable case has an explicit reason.

## Arthexis first application

tests/arthexis/test_navigation_qa.py follows actual Workbench links with an
authenticated Django client. It checks clean and externally decorated URLs,
page identity, rendered controls, no-store and authority boundaries; verifies
catalog filtering and search results; and rejects maliciously named/duplicated
functional query fields. The existing Python compatibility CI runs this test.

The shared navigation_query helper is restricted to human-facing read-only
GET handlers that opt in. It ignores only explicitly enumerated tracking keys,
preserves actual filters and rejects unknown or duplicate functional fields.
It must not be used for mutation requests or typed MCP/API contracts.

This gate complements, rather than replaces, story acceptance and exact
deployment/receipt verification. Start with this lightweight regression pattern;
expand browser scenarios only for material interaction or presentation risk.
