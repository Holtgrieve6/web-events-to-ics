#!/usr/bin/env python3
"""Generate a bounded read-only iCalendar feed from explicit event declarations."""
import argparse
from collections import Counter
from datetime import date,datetime,timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from icalendar import Calendar,Event
from observations import load,valid_url


def event_time(raw,all_day):
    if not isinstance(raw,str) or not raw.strip():raise ValueError('missing_time')
    if all_day:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw):raise ValueError('all_day_requires_date')
        return date.fromisoformat(raw)
    stamp=datetime.fromisoformat(raw.replace('Z','+00:00'))
    if stamp.tzinfo is None or stamp.utcoffset() is None:raise ValueError('explicit_offset_required')
    if stamp.second or stamp.microsecond:raise ValueError('minute_precision_required')
    return stamp.astimezone(timezone.utc)


def extract(page):
    soup=BeautifulSoup(page['text'],'html.parser');cards=soup.select('article.event')
    if len(cards)>100:raise ValueError('at most100 event cards per page')
    rows=[];issues=[]
    for number,card in enumerate(cards,1):
        try:
            identity=(card.get('data-event-id') or '').strip();titles=card.select('h2');links=card.select('a.event-link[href]')
            starts=card.select('time.start[datetime]');ends=card.select('time.end[datetime]')
            if not identity or len(identity)>100 or len(titles)!=1 or not titles[0].get_text(' ',strip=True) or len(links)!=1 or len(starts)!=1 or len(ends)!=1:
                raise ValueError('missing_or_ambiguous_fields')
            if not isinstance(links[0].get('href'),str) or not links[0]['href'].strip():raise ValueError('missing_event_url')
            flag=card.get('data-all-day')
            if flag not in {'true','false'}:raise ValueError('explicit_all_day_flag_required')
            all_day=flag=='true';start=event_time(starts[0]['datetime'],all_day);end=event_time(ends[0]['datetime'],all_day)
            if end<=start:raise ValueError('end_must_follow_start')
            # Source adapter defines all-day end values as exclusive, matching DTEND.
            if all_day and card.get('data-end-exclusive')!='true':raise ValueError('explicit_exclusive_end_required')
            url=valid_url(urljoin(page['source_url'],links[0]['href']))
            title=' '.join(titles[0].get_text(' ',strip=True).split())
            rows.append(dict(event_id=identity,url=url,title=title,all_day=all_day,start=start.isoformat(),end=end.isoformat(),
                uid=hashlib.sha256((url+'\0'+identity).encode()).hexdigest()+'@web-events-to-ics',
                source_url=page['source_url'],captured_at=page['captured_at'],source_row=number))
        except (ValueError,TypeError,KeyError) as error:issues.append(dict(source_url=page['source_url'],source_row=number,reason=str(error)))
    if not cards:issues.append(dict(source_url=page['source_url'],reason='no_event_cards_observed'))
    return rows,issues


def build(manifest,out):
    mode,pages,issues=load(manifest,'html');by_uid={};conflicts=set();duplicates=0
    for page in pages:
        rows,gaps=extract(page);issues+=gaps
        for row in rows:
            key=row['uid'];value=tuple(row[k] for k in ('url','title','all_day','start','end'))
            if key in by_uid:
                old=by_uid[key]
                if tuple(old[k] for k in ('url','title','all_day','start','end'))!=value:
                    conflicts.add(key);issues.append({'uid':key,'reason':'conflicting_current_event'})
                else:
                    duplicates+=1
                    if datetime.fromisoformat(row['captured_at'].replace('Z','+00:00'))>datetime.fromisoformat(old['captured_at'].replace('Z','+00:00')):by_uid[key]=row
            else:by_uid[key]=row
    accepted=[row for key,row in by_uid.items() if key not in conflicts]
    calendar=Calendar();calendar.add('prodid','-//Original Web Events Example//EN');calendar.add('version','2.0');calendar.add('calscale','GREGORIAN')
    for row in sorted(accepted,key=lambda x:x['uid']):
        event=Event();event.add('uid',row['uid']);event.add('summary',row['title']);event.add('url',row['url'])
        parser=date.fromisoformat if row['all_day'] else datetime.fromisoformat
        event.add('dtstart',parser(row['start']));event.add('dtend',parser(row['end']))
        event.add('dtstamp',datetime.fromisoformat(row['captured_at'].replace('Z','+00:00')).astimezone(timezone.utc))
        calendar.add_component(event)
    encoded=calendar.to_ical();parsed=Calendar.from_ical(encoded)
    events=parsed.walk('VEVENT')
    if len(events)!=len(accepted) or any(item.errors for item in events):raise ValueError('calendar_roundtrip_failed')
    if any(len(line)>75 for line in encoded.split(b'\r\n')):raise ValueError('calendar_line_folding_failed')
    summary=dict(mode=mode,events=len(accepted),exact_duplicates=duplicates,conflicting_uids=len(conflicts),review_records=len(issues))
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'events.ics').write_bytes(encoded)
    for name,value in [('events.json',accepted),('review.json',issues),('report.json',summary)]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'report.md').write_text('# Event feed report\n\nMode: '+mode+'. Events: '+str(len(accepted))+'. Review records: '+str(len(issues))+'.\n\n'
        +'events.json retains source URLs, original declared event identities and observation times. Timed events use explicit offsets normalized to UTC; all-day end dates are explicitly exclusive.\n',encoding='utf-8')
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    for name in ('demo','build'):
        p=sub.add_parser(name);p.add_argument('--out',type=Path,required=True)
        if name=='build':p.add_argument('--manifest',type=Path,required=True)
    args=parser.parse_args()
    try:result=build(Path(__file__).parent/'fixtures/pages.json' if args.command=='demo' else args.manifest,args.out)
    except (ValueError,TypeError,KeyError,OSError) as error:parser.exit(1,str(error)+'\n')
    print(json.dumps(result));return 0 if args.command=='demo' else (2 if result['review_records'] else 0)
if __name__=='__main__':raise SystemExit(main())
