import re, base64, zlib, urllib.request
UA = {"User-Agent": "perps-flash/1.0 (+https://github.com/cgform-source/perps-collector)"}
for n, u in (("gnw", "https://rss.globenewswire.com/rssfeed/orgclass/1"), ("bw", "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeEFtRWA=="), ("prn", "https://www.prnewswire.com/rss/news-releases-list.rss")):
    x = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20).read()
    print("XML", n, len(x), re.findall(rb"<pubDate[^>]*>[^<]*<", x)[:6])
    b = base64.b64encode(zlib.compress(x, 9)).decode()
    for k in range(0, len(b), 900): print("B64", n, b[k:k + 900])
