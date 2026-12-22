"""Essai hors production : les communiqués (GlobeNewswire, Business Wire) répondent-ils à GitHub ? Codes, nombre d'articles et fraîcheur seulement."""
import re, time, urllib.request, urllib.error, email.utils, datetime as dt
UAS = {"navigateur": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
       "lecteur": "Mozilla/5.0 (compatible; FeedFetcher; +https://github.com/cgform-source/perps-collector)", "python": "python-requests/2.32"}
U = {
 "gnw-public": "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
 "gnw-nasdaq": "https://www.globenewswire.com/RssFeed/exchange/NASDAQ",
 "gnw-fusions": "https://www.globenewswire.com/RssFeed/subjectcode/27-Mergers%20And%20Acquisitions/feedTitle/GlobeNewswire%20-%20Mergers%20And%20Acquisitions",
 "gnw-atom": "https://www.globenewswire.com/AtomFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
 "gnw-notifie": "https://rss.globenewswire.com/rssfeed/orgclass/1",
 "bw-tout": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFpRWw==",
 "bw-accueil": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGVtRXw==",
 "bw-site": "https://www.businesswire.com/newsroom",
 "bw-portail": "https://www.businesswire.com/portal/site/home/news/",
 "prn-tout": "https://www.prnewswire.com/rss/news-releases-list.rss",
 "yahoo-nvda": "https://finance.yahoo.com/rss/headline?s=NVDA",
 "nasdaq-pr": "https://www.nasdaq.com/feed/rssoutbound?symbol=NVDA",
 "accesswire": "https://www.accessnewswire.com/newsroom/rss",
}
for k, u in U.items():
    for n, ua in UAS.items():
        t = time.time()
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": ua, "Accept": "application/rss+xml,application/xml,text/html;q=0.8,*/*;q=0.5", "Accept-Language": "en-US,en;q=0.9"}), timeout=20)
            b = r.read(3_000_000).decode("utf-8", "replace")
            I = re.findall(r"<(?:item|entry)[\s>]", b)
            D = []
            for x in re.findall(r"<(?:pubDate|updated|dc:date)>([^<]+)<", b):
                try:
                    d = email.utils.parsedate_to_datetime(x) if "," in x else dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
                    D.append((dt.datetime.now(dt.timezone.utc) - (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc))).total_seconds() / 60)
                except Exception:
                    pass
            print(f"{k:12} {n:10} {r.status} {time.time() - t:.1f}s {len(b)} octets · {len(I)} articles · plus récent {min(D):.0f} min" if D else f"{k:12} {n:10} {r.status} {len(b)} octets · {len(I)} articles · début {b[:80]!r}")
        except urllib.error.HTTPError as e:
            print(f"{k:12} {n:10} refus {e.code} {dict(e.headers).get('Server')} {e.read()[:90]!r}")
        except Exception as e:
            print(f"{k:12} {n:10} {type(e).__name__} {str(e)[:80]}")
        time.sleep(.5)
