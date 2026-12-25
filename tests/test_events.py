from datetime import date,datetime,timezone
import json
from pathlib import Path
import tempfile
import unittest
from icalendar import Calendar
from events import event_time,extract,build

ROOT=Path(__file__).parent.parent
def page(html):return dict(text=html,source_url='https://events.example.test/list',captured_at='2026-12-25T12:00:00Z')
def card(identity='one',title='An event',start='2027-01-14T18:00+01:00',end='2027-01-14T19:00+01:00',flags='data-all-day="false"',href='/one'):
    return f'<article class="event" data-event-id="{identity}" {flags}><h2>{title}</h2><a class="event-link" href="{href}">Details</a><time class="start" datetime="{start}"></time><time class="end" datetime="{end}"></time></article>'

class EventTests(unittest.TestCase):
    def test_offset_normalizes_to_utc(self):
        self.assertEqual(event_time('2027-01-14T18:00+01:00',False).hour,17)
    def test_naive_dst_walltime_is_reviewed(self):
        rows,issues=extract(page(card(start='2027-11-07T01:30',end='2027-11-07T02:30')))
        self.assertFalse(rows);self.assertEqual(issues[0]['reason'],'explicit_offset_required')
    def test_all_day_requires_explicit_exclusive_end(self):
        rows,issues=extract(page(card(start='2027-01-01',end='2027-01-02',flags='data-all-day="true"')))
        self.assertFalse(rows);self.assertEqual(issues[0]['reason'],'explicit_exclusive_end_required')
    def test_all_day_returns_date(self):self.assertEqual(type(event_time('2027-01-01',True)),date)
    def test_end_before_start_reviewed(self):
        rows,issues=extract(page(card(end='2027-01-14T17:00+01:00')))
        self.assertFalse(rows);self.assertEqual(issues[0]['reason'],'end_must_follow_start')
    def test_missing_identity_reviewed(self):
        self.assertEqual(extract(page(card(identity='')))[1][0]['reason'],'missing_or_ambiguous_fields')
    def test_valueless_identity_reviewed(self):
        self.assertFalse(extract(page(card().replace('data-event-id="one"','data-event-id')))[0])
    def test_empty_event_link_is_not_source_fallback(self):
        self.assertEqual(extract(page(card(href='')))[1][0]['reason'],'missing_event_url')
    def test_changed_title_keeps_uid(self):
        first=extract(page(card()))[0][0];second=extract(page(card(title='New title')))[0][0]
        self.assertEqual(first['uid'],second['uid'])
    def test_actual_calendar_roundtrip_and_utf8_folding(self):
        with tempfile.TemporaryDirectory() as folder:
            result=build(ROOT/'fixtures/pages.json',Path(folder)/'out');raw=(Path(folder)/'out/events.ics').read_bytes()
            events=Calendar.from_ical(raw).walk('VEVENT')
            self.assertEqual(result['events'],2);self.assertEqual(len(events),2)
            self.assertTrue(all(len(line)<=75 for line in raw.split(b'\r\n')))
            self.assertTrue(any('café' in str(item['summary']) for item in events))
            self.assertTrue(any(type(item.decoded('dtstart')) is date for item in events))
    def test_output_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/'out';out.mkdir();(out/'keep').write_text('original')
            with self.assertRaises(FileExistsError):build(ROOT/'fixtures/pages.json',out)
            self.assertEqual((out/'keep').read_text(),'original')
    def test_duplicate_conflicts_withheld(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'page.html').write_text(card()+card(title='Different title'))
            row=dict(source_url='https://events.example.test/list',captured_at='2026-12-25T12:00:00Z',status='completed',success=True,http_status=200,truncated=False,format='html',path='page.html')
            (root/'pages.json').write_text(json.dumps(dict(mode='manual',pages=[row])))
            result=build(root/'pages.json',root/'out');self.assertEqual(result['events'],0);self.assertEqual(result['conflicting_uids'],1)
if __name__=='__main__':unittest.main()
