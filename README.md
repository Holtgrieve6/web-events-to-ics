### TL;DR

- Convert explicitly marked event cards into an iCalendar file with source links and stable event UIDs.
- Accept timed events only when their declarations contain an explicit UTC offset; keep naive local times for review.
- Preserve all-day dates as dates and require a source adapter that states the end date is exclusive.
- Re-parse the generated calendar and inspect its review records before importing or hosting it.

An event title and a date are often enough for a webpage, but a calendar entry needs a clear start, end and time interpretation. Guessing the visitor's timezone can put an otherwise accurate event into the wrong slot.

This project makes those assumptions explicit. A small HTML adapter produces candidate events; validation separates usable declarations from missing or uncertain times; the writer creates `events.ics` alongside a source ledger. The optional collector uses the [Nstdata Crawl Python SDK](https://docs.nstdata.io/docs/sdks/python/overview) to retrieve HTML. Event interpretation and calendar generation are local code.

## Generate the original event calendar

The offline example exports two fictional events and records three review items.

Use Python 3.10 or later and install the pinned requirements in an isolated environment. These setup commands are for macOS and Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Dependency installation, local generation and the tests were executed. The actual SDK was also exercised through an original loopback HTTP fixture, including a storage-reference download. Authenticated collection from the live service has not been executed for this article.

Run the demo from the repository root:

```bash
python events.py demo --out runs/demo
```

Its summary is:

```text
{"mode": "demo", "events": 2, "exact_duplicates": 0, "conflicting_uids": 0, "review_records": 3}
```

The committed [calendar file](examples/demo/events.ics), [event records](examples/demo/events.json) and [review records](examples/demo/review.json) show the same result. One event has an offset-aware start and end; the other is an explicitly all-day event. A naive local time, an unannounced time and a failed page observation remain review items. All names and pages are original fictional fixtures.

The demo returns `0` when that deliberate workflow finishes. Existing output directories are refused, so use a new path on a later run.

## Make the page adapter state its time semantics

The supplied adapter reads `article.event` cards with an explicit event ID, one heading, one event link and separate start and end declarations.

Each card needs `data-event-id`, exactly one `h2`, one `a.event-link[href]`, one `time.start[datetime]` and one `time.end[datetime]`. The `data-all-day` attribute must be exactly `true` or `false`. A missing link or identity is a review item rather than a fallback guess.

Timed values use ISO datetimes containing a UTC offset. The example accepts minute-precision declarations and normalizes them to UTC before writing. A bare local wall time is withheld even if the page informally names a city. A repeated daylight-saving hour can identify two instants; this adapter requires the source to disambiguate it with an offset.

All-day values use calendar dates. The adapter additionally requires `data-end-exclusive="true"`, because the end date has a specific meaning in the output. If a source presents an inclusive final date, adapt and review that mapping separately instead of passing it through unchanged.

The [iCalendar specification](https://www.rfc-editor.org/rfc/rfc5545) defines date values and the non-inclusive `DTEND` boundary. This repository implements a small event-export subset: it does not build recurrences, invitations, attendee lists, alarms or timezone-definition components.

## Keep observation evidence beside each event

The event ledger retains the source page, event link, declared ID and local observation time.

The [input manifest](fixtures/pages.json) links each observation to a saved HTML file. Downstream processing accepts only completed, explicitly successful tasks with known 2xx target status and an explicit false truncation flag. Unknown metadata remains a gap. The manifest and each content file are limited to 2 MiB, with at most 20 observations and 100 candidate cards per page.

File paths must resolve inside the manifest directory. Keep that input set together if you move it. Captured timestamps must include a timezone; they describe the local collection record rather than an independently attested time.

The parser reads returned HTML, not computed visibility or an entire event platform. Relative event links use the configured source URL. Supply user-verified final, direct-return sources or absolute event links: this adapter does not infer the document's final URL after redirects or interpret an HTML `base` element.

## Give each event a stable identity

The UID is derived from the event destination URL and explicit source event ID.

Changing the title or schedule while those identity fields stay the same preserves the intended UID. A changed source identity produces a new UID. The tool does not infer that two differently identified listings describe the same real event.

Identical current candidates with one UID are collapsed. If their title, schedule, all-day state or link conflicts, that UID is withheld and recorded for review. The exporter does not choose whichever card happened to appear last.

`DTSTAMP` comes from the accepted observation time. Timed starts and ends are emitted in UTC, while all-day boundaries remain date values. The [icalendar usage guide](https://icalendar.readthedocs.io/en/stable/how-to/usage.html) describes typed date/datetime properties, serialization and parsing used by the pinned library.

A stable UID helps retain identity, but different calendar applications can handle later imports differently. This project writes files; it does not coordinate client-side synchronization or send meeting messages.

## Rebuild from saved observations

Saved-input mode regenerates the calendar without making another service request.

This command uses the intentional review cases and returns exit code `2` while preserving the resulting calendar and reports:

```bash
python events.py build --manifest fixtures/pages.json --out runs/recheck
```

The report distinguishes exported events, exact duplicates, conflicting identities and review records. A calendar containing fewer events than a page appeared to show deserves inspection: review records may explain a missing time or an unaccepted page.

The writer uses `icalendar` 7.3.3, serializes the calendar, then parses the exact bytes again. It checks event counts, parser errors and physical line lengths. UTF-8 line folding and punctuation escaping are handled by the library and exercised by the long original sample title. A parser check does not establish that every consumer will display an event identically.

## Collect a small approved event list

The online step requires your own Crawl API access and available credits.

Edit [urls.txt](urls.txt) with pages you are permitted to collect and reuse. Adapt the card selectors and time mapping to those pages first. Export `NSTDATA_API_TOKEN` in the same terminal; merely creating `.env` does not load it into this script.

The following commands call the live service on the collection step and use account credits. That authenticated path remains unverified; start with one approved source and inspect its saved observation before generating a feed:

```bash
python collect.py --urls urls.txt --out captures/events-001
python events.py build --manifest captures/events-001/pages.json --out runs/events-001
```

Collection processes explicit URLs sequentially. Saving an HTML response is separate from passing downstream acceptance checks. The [SDK content guide](https://github.com/nstdata-ai/crawl-py/blob/main/docs/guide.md) explains typed task results and referenced HTML; content is read while the client remains open.

## Check the feed before sharing it

The local suite tests time interpretation, identity conflicts and the file that a calendar reader will parse.

```bash
python -m unittest discover -s tests -v
```

The SDK checks use a temporary loopback HTTP server and a fictional token, so they need local-port permission but no production key. Other tests cover invalid identities, empty links, date boundaries, title changes, overwrite preservation and UTF-8 folding.

Open the event ledger and review list before importing the file. Only publish authorized public event information, retain its source context and keep uncertain dates out of the feed until verified.

## FAQ

**Q: Does the demo need a service account?**

No. It reads original local fixtures after the dependencies are installed. Only online collection needs service access.

**Q: Can the tool guess a timezone from the venue?**

No. Timed events require explicit offsets. Local wall times remain review items.

**Q: Why is an all-day end date exclusive?**

That is the boundary represented by `DTEND`. The adapter requires an explicit mapping rather than guessing how a source's date range should be interpreted.

**Q: Does this send invitations or add attendees?**

No. It creates an iCalendar file and local reports. It does not send calendar messages.

**Q: Can a schedule edit retain the event UID?**

Yes, when its event destination URL and declared ID stay the same. Import and update behavior still depends on the calendar application.

**Q: Does a parsed file prove that every event was captured?**

No. The parser checks the generated file. The source inventory, accepted observations and review records define its collection scope.
