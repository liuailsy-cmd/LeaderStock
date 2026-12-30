from urllib.parse import urljoin
import pandas as pd
import requests
from bs4 import BeautifulSoup


def policies():
    url = "https://www.gov.cn/zhengce/"
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    soup = BeautifulSoup(response.content.decode("utf8"), "html.parser")
    links = {}
    for a in soup.select('a[href*="content_"]'):
        link = urljoin(url, a["href"])
        if link.startswith(url) and a.get_text(strip=True):
            links[link] = a.get_text(strip=True)
    return pd.DataFrame([dict(title=t, url=u) for u,t in links.items()])
