# Daily-DNS

A compact information board you can read with a DNS TXT query. GitHub Actions fetches weather and exchange rates, picks a random TODO, and updates Cloudflare DNS. No always-on application server is required.

```text
2026-12-31 | Seoul Clear -2C / Yeosu Clear 4C / Jindo Cloudy 5C | 1USD=1450KRW | TODO: Let's go TFT, today!!!
```

These values are illustrative, not live data.

## Read the board

```sh
nslookup -type=TXT today.movieverse.cloud
```

PowerShell:

```powershell
Resolve-DnsName today.movieverse.cloud -Type TXT
```

A DNS tool may display one TXT record as several quoted strings. Concatenate those strings to read the message. A "non-authoritative answer" is normal when querying a recursive resolver.

## Board contents

- Date in Korea Standard Time (UTC+9), without a live clock.
- Current weather for Seoul, Yeosu, and Jindo, with whole-degree Celsius temperatures.
- USD/KRW reference rate, rounded to the nearest won. If its reference date differs from the board date, the output adds `(as of YYYY-MM-DD)`.
- A random TODO from 32 hardcoded English prompts about TFT, daily activities, friends, and coding.

A TODO is selected on **every publisher run**, approximately every 15 minutes. Repeats are possible. Customize `TODOS` in [publish_info.py](publish_info.py), or edit `LOCATIONS` to change the cities.

## GitHub Actions setup

1. Add your domain to Cloudflare and confirm that its authoritative nameservers point to Cloudflare.
2. Create a Cloudflare API token with DNS Edit/Write permission scoped to your specific zone. Use a token rather than the Global API Key. Revoke old tokens you no longer control.
3. Copy the Zone ID from your domain's Overview page.
4. Open your GitHub repository's **Settings → Secrets and variables → Actions** and add:

| Type | Name | Value |
| --- | --- | --- |
| Repository secret | `CLOUDFLARE_API_TOKEN` | Your DNS editing token |
| Repository variable | `CLOUDFLARE_ZONE_ID` | Your domain's Zone ID |
| Repository variable | `INFO_RECORD_NAME` | Full record name, e.g. `today.movieverse.cloud` |

5. Keep [.github/workflows/update-info.yml](.github/workflows/update-info.yml) on the default branch.
6. Open **Actions → Update DNS information board → Run workflow** for the first update.

The workflow runs tests before publishing. It is scheduled at minutes **7, 22, 37, and 52 of every hour (UTC)**. Scheduled jobs can be delayed or dropped. GitHub may disable scheduled workflows in public repositories after 60 days without repository activity.

The TXT TTL is **60 seconds**. This controls caching, not the publishing interval. If the workflow stops or DNS writes fail, the record keeps its last published value.

### Existing records and migration

The publisher identifies its compact record using the Cloudflare record comment `Daily-DNS information board v2`. Keep that comment so future runs update the same record.

Records beginning with `DNS-INFO v1 | ` are automatically migrated in place to the compact format. Unrelated TXT records, such as SPF and ownership verification, are preserved. Multiple managed information records cause the publisher to stop.

Manually created old weather records without the managed comment are preserved. If a lookup shows an extra obsolete board, remove only that old TXT in Cloudflare.

## Sources and freshness

- **[Open-Meteo](https://open-meteo.com/)** provides weather data, attributed under CC BY 4.0. See its [API documentation](https://open-meteo.com/en/docs) and [license](https://open-meteo.com/en/license). The free hosted API is for non-commercial use; check the provider's terms for commercial projects.
- **[Frankfurter](https://frankfurter.dev/)** provides reference exchange rates from official sources. These are not live trading quotes or retail bank buy/sell rates. Weekends and holidays may use an earlier reference date.

Weather timestamps and the FX reference date are printed in the Actions logs. Attribution is kept in this README rather than the compact TXT.

Source failures appear as `N/A`; other fields still update. A failed lookup for one city does not hide the others. TODO prompts are stored in code and need no external API.

## Run locally

Actions uses Python 3.13. No third-party Python packages are required.

Preview without credentials or DNS writes:

```sh
python publish_info.py --dry-run
```

To publish locally, set `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ZONE_ID`, and `INFO_RECORD_NAME` in your environment, then run:

```sh
python publish_info.py
```

Run tests:

```sh
python -m unittest -v
```

On Windows, replace `python` with your installation's `python.exe` path if necessary.

## Experimental TXT chat

[dns_chat.py](dns_chat.py) retains the original terminal chat. It is separate from the information board; Actions does not publish chat messages.

Copy `config.example.json` to `config.json`. Configure your Zone ID and two dedicated TXT names. Each person writes their own record and reads their peer's. Swap `own_record` and `peer_record` for the other participant. Separate domains can use separate zones and tokens.

```sh
python dns_chat.py chat
python dns_chat.py read
python dns_chat.py web
```

`chat` asks for a hidden API-token input unless `CLOUDFLARE_API_TOKEN` is set. `read` performs one peer lookup. `web` serves a read-only viewer at `http://127.0.0.1:8765`; it does not create a public website.

The chat keeps up to five recent messages within a size limit, accepts up to 600 UTF-8 bytes per message, and limits sends to once per TTL in each process. Use one writer per record. There is no permanent history or delivery guarantee.

**TXT records are public. Base64 encoding in the chat is not encryption.** Keep API tokens out of source files and commits. Local `config.json` and Python caches are excluded by `.gitignore`.

## References

- [Create a Cloudflare API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/)
- [Cloudflare DNS record API](https://developers.cloudflare.com/api/dns/records/methods/edit/)
- [GitHub scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [Google DNS JSON API](https://developers.google.com/speed/public-dns/docs/doh/json), used by the chat reader
