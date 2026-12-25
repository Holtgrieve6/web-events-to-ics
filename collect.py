#!/usr/bin/env python3
"""Collect a short explicit URL list; keep task evidence separate from page text."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from observations import valid_url

DEFAULT_FORMAT='html'


def collect(urls,out,client,format_name=DEFAULT_FORMAT):
    from nstdata_ai_crawl import NstDataApiError, ScrapeRequestDto
    if format_name not in {'markdown','html'} or not 1 <= len(urls) <= 20 or len(set(urls))!=len(urls):
        raise ValueError('provide 1 to 20 distinct URLs and a supported format')
    for url in urls:valid_url(url)
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'pages').mkdir()
    pages=[]
    try:
        for number,url in enumerate(urls,1):
            page={'source_url':url,'captured_at':datetime.now(timezone.utc).isoformat(),'status':'error',
                  'success':False,'http_status':None,'truncated':None,'format':format_name}
            try:
                result=client.submit_scrape_task_sync(ScrapeRequestDto(url=url,formats=[format_name],
                    onlyMainContent=format_name=='markdown',timeout=60000))
                data=result.data
                page.update(status=result.status,success=result.success,task_id=result.id)
                if data is not None:
                    status=data.metadata.statusCode if data.metadata else None
                    page.update(http_status=status,truncated=data.truncated)
                    if result.status=='completed' and result.success is True:
                        content=data.get_markdown() if format_name=='markdown' else data.get_html()
                        if content is not None:
                            relative=f'pages/{number:03d}.'+('md' if format_name=='markdown' else 'html')
                            (out/relative).write_text(content,encoding='utf-8');page['path']=relative
            except NstDataApiError as error:
                page['error_kind']=error.kind
            pages.append(page)
    finally:
        (out/'pages.json').write_text(json.dumps({'mode':'capture','pages':pages},indent=2)+'\n',encoding='utf-8')
    return pages


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--urls',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    token=os.environ.get('NSTDATA_API_TOKEN')
    if not token:parser.exit(1,'Set NSTDATA_API_TOKEN in your environment.\n')
    from nstdata_ai_crawl import NstDataClient
    try:
        urls=[line.strip() for line in args.urls.read_text().splitlines() if line.strip() and not line.lstrip().startswith('#')]
        with NstDataClient(token,max_response_bytes=4*1024*1024) as client:
            pages=collect(urls,args.out,client)
    except (OSError,ValueError) as error:parser.exit(1,str(error)+'\n')
    print(f'Wrote {len(pages)} observations to {args.out}/pages.json; downstream processing applies acceptance checks.')
    return 0 if all(p.get('path') for p in pages) else 2


if __name__=='__main__':raise SystemExit(main())
