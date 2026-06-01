# YouTube RSS URL 패턴

## 기본 형식

```
https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}
```

Channel ID는 `UC`로 시작하는 24자리 문자열.

## 채널 ID 찾는 법

**방법 1**: URL이 `youtube.com/channel/UCxxxxx` 형식이면 `UCxxxxx`가 ID.

**방법 2**: `@핸들` URL인 경우 브라우저 콘솔에서:
```js
document.querySelector('meta[itemprop="channelId"]').content
```

**방법 3**: yt-dlp 사용:
```bash
yt-dlp --print channel_id "https://www.youtube.com/@handle"
```

## 주요 채널 목록

| 채널 | Channel ID |
|------|-----------|
| Andrej Karpathy | UCXUPKJO5MZQN11PqgIvyuvQ |
| Y Combinator | UCcefcZRL2oaA_uBNeo5UOWg |
| Lex Fridman | UCSHZKyawb77ixDdsGog4iWA |
| Two Minute Papers | UCbfYPyITQ-7l4upoX8nvctg |
| TED | UCAuUUnT6oDeKwE6v1NGQxug |
| a16z | UC9-y-6csu5WGm29I7JiwpnA |

## 유용한 RSS 소스

| 서비스 | RSS URL |
|--------|---------|
| Hacker News (키워드) | `https://hnrss.org/newest?q=KEYWORD&count=20` |
| Hacker News (최신) | `https://hnrss.org/frontpage` |
| TechCrunch | `https://techcrunch.com/feed/` |
| The Verge | `https://www.theverge.com/rss/index.xml` |
| Wired | `https://www.wired.com/feed/rss` |
| MIT Technology Review | `https://www.technologyreview.com/feed/` |
| ArXiv (cs.AI) | `https://export.arxiv.org/rss/cs.AI` |

## RSS 동작 확인

```bash
python -c "import feedparser,requests; f=feedparser.parse(requests.get('URL',headers={'User-Agent':'Mozilla/5.0'}).content); print(len(f.entries),'건')"
```
