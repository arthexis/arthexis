# Daily historical reference desk

The day selector, query, references and events always use Gregorian 1967.
The button toggles only the masthead for the public. This is the International
Fixed Calendar, following Android FixedCalendar.kt at dea13117daa70db2a2ec5dc7d9e75867be322f6c,
with Sol after June and a final day outside the week. No NIFC conventions.
The Gregorian year has no leap day. Reloading resets the display.

Only the private owner desk can request a reviewed campaign day. A new request
checks the current owner and campaign epoch. No campaign copy travels in the
initial HTML. Stale replies are ignored. The independent historical sidebar
uses inclusive Gregorian dates and day-level links, with an empty update when
there is no report. An open end stays open within this calendar. No daily
article is created by the sidebar. The start and closing reports document
the range. Wikipedia chronology contributors are credited under CC BY-SA 4.0
in the newspaper. The June 6 and June 23 reports link to official records.

The approximate lunar fraction follows Meeus, Astronomical Algorithms, second
edition, ch. 48, with mean arguments truncated after quadratic terms and UT
as an approximation for dynamical time. Rounded to whole percent at 18 UTC
(noon Mexico City in 1967). It is neither weather nor local visibility.
No horoscope archive with verified reuse rights or station data was included.

Use scripts/check_annual_switch.py with Django, Playwright and CHROMIUM.
Its campaign is synthetic and only exists in the isolated browser fixture.
