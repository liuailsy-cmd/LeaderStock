import re
from datetime import date
from urllib.parse import urlsplit

import httpx


def publication_day(value):
    match = re.match(r"^(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})(?:日|T|\s|$)", str(value))
    if match:
        try:
            return date(*map(int, match.groups())).isoformat()
        except ValueError:
            return None
    return None


class SearchResponseError(ValueError):
    """The upstream response cannot be used as search evidence."""


class Metaso:
    def __init__(self, url, key, transport=None):
        self.url = url
        self.client = httpx.Client(
            timeout=25, transport=transport, headers={"Authorization": "Bearer " + key}
        )

    def close(self):
        self.client.close()

    def search(self, query, day=None):
        try:
            response = self.client.post(
                self.url,
                json={
                    "q": query,
                    "scope": "webpage",
                    "size": "3",
                    "includeSummary": True,
                },
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as e:
            raise ValueError(f"秘塔搜索 HTTP {e.response.status_code}") from None
        except (httpx.HTTPError, ValueError):
            raise ValueError("秘塔搜索连接或响应异常") from None
        if not isinstance(payload, dict) or not isinstance(
            payload.get("webpages"), list
        ):
            raise SearchResponseError("秘塔未返回网页列表，请检查账户与接口")
        docs = []
        for row in payload["webpages"][:3]:
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("title"), str)
                or not isinstance(row.get("link"), str)
            ):
                continue
            link = row.get("link", "")
            site = urlsplit(link)
            if (
                site.scheme not in ("https", "http")
                or not site.hostname
                or not row.get("title")
            ):
                continue
            published = publication_day(row.get("date") or row.get("publishedDate"))
            if day and (not published or published > day):
                continue
            docs.append(
                {
                    "title": row["title"][:200],
                    "source": site.hostname,
                    "url": link,
                    "published": published,
                    "summary": str(row.get("summary") or row.get("snippet") or "")[
                        :450
                    ],
                }
            )
        return docs
