# Dalily Lookup API

HTTP API wrapping the Dalily number/name search engine (extracted from the
user's Telegram bot code). Two search APIs:

- **Search by number:** `GET /lookup-number?number=...&country=967`
- **Search by name:** `GET /lookup-name?name=...&country=967&offset=0`

Both also accept `POST` with a JSON body. Auth: `X-Api-Key` header or
`?key=` query param. The API key is set via the `API_KEY` environment
variable (never committed to the repo).

## Examples

```bash
API=https://dalily-lookup-api.vercel.app
KEY=<your API key>

# search by number (Yemen)
curl -H "X-Api-Key: $KEY" "$API/lookup-number?number=737958704&country=967"

# search by name (Yemen)
curl -H "X-Api-Key: $KEY" "$API/lookup-name?name=%D9%85%D8%AD%D9%85%D8%AF&country=967"

# search by number (Saudi)
curl -H "X-Api-Key: $KEY" "$API/lookup-number?number=552032016&country=966"

# POST version
curl -X POST -H "X-Api-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"name": "محمد", "country": "967"}' "$API/lookup-name"
```

`country` is the dial code (967 Yemen, 966 Saudi, 968 Oman, ...). It
defaults to 967 when omitted. Name search pages with `offset` (page size 40).
