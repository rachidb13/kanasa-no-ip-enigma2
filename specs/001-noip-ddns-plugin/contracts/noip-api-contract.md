# Contract: No-IP API Integration

**Provider**: No-IP Dynamic DNS Update API
**Endpoint**: `https://dynupdate.no-ip.com/nic/update`
**Method**: `GET`
**Spec reference**: FR-010, FR-011, R-001, R-003

---

## Request

### URL

```
https://dynupdate.no-ip.com/nic/update?hostname=<comma-separated-hostnames>
```

- `hostname` query parameter: URL-encoded comma-separated list of hostnames.
- The plugin does NOT send a `myip` parameter — No-IP defaults to the source
  IP of the request (the receiver's WAN IP), which is what we want.

### Headers

| Header          | Value                                                              | Required |
|-----------------|--------------------------------------------------------------------|----------|
| `Authorization` | `Basic <base64(username:password)>`                                | yes      |
| `User-Agent`    | configurable, default `Enigma2-NoIP-Plugin/<version> (<contact>)`  | yes      |
| `Host`          | `dynupdate.no-ip.com` (set by Twisted Agent automatically)         | yes      |

No-IP's policy requires a meaningful User-Agent identifying the client and a
contact e-mail; the default value meets that requirement.

### Timeouts (R-004)

| Phase   | Value |
|---------|-------|
| Connect | 10 s  |
| Read    | 15 s  |
| Total wall-clock cap for one update | 30 s |

---

## Response

### HTTP status

| Status | Meaning                                            | Mapping            |
|-------:|----------------------------------------------------|--------------------|
| 200    | Body contains one or more provider tokens          | parse body         |
| 401    | Authentication failure                             | `ERR_AUTH` for all |
| 429    | Rate-limited (treat as `911` semantics)            | `ERR_PROVIDER`     |
| 5xx    | Provider outage                                    | `ERR_PROVIDER`     |
| other  | Treat as transport error                           | `ERR_NETWORK`      |

### Body tokens

The body for a 200 response is whitespace-separated; for multi-hostname
requests there is one line per hostname, in input order. Each line begins
with one of:

| Token        | Meaning                                                     | UpdateOutcome     |
|--------------|-------------------------------------------------------------|-------------------|
| `good <ip>`  | Update accepted; new IP recorded                            | `OK_UPDATED`      |
| `nochg <ip>` | IP unchanged; no update applied (still a successful state)  | `OK_NOCHANGE`     |
| `nohost`     | Hostname does not exist on this account                     | `ERR_NOHOST`      |
| `badauth`    | Username/password rejected                                  | `ERR_AUTH`        |
| `badagent`   | User-Agent rejected (client must fix UA)                    | `ERR_BAD_AGENT`   |
| `!donator`   | Feature requires paid account                               | `ERR_NOHOST`      |
| `abuse`      | Account suspended for abuse                                 | `ERR_ABUSE`       |
| `911`        | Provider-side fatal error; back off ≥ 30 min                | `ERR_PROVIDER`    |
| `notfqdn`    | Hostname not a fully-qualified domain name                  | `ERR_NOHOST`      |
| *(anything)* | Unknown token                                               | `ERR_UNKNOWN`     |

`<ip>` is captured into `ProviderResult.detected_ip` when present and is
preferred over any locally-detected IP for status-screen display.

---

## Rate limiting

No-IP's published guidance:

1. Do not update more than once per **5 minutes** unless the IP actually
   changed — therefore the UI clamps the configured interval to ≥ 1 min but
   the updater short-circuits via `last_known_ip` (data-model.md) when
   appropriate.
2. After `911`, wait at least **30 minutes** before retrying (R-004).
3. After `abuse`, **do not retry automatically**; the user must re-enable.
4. After `badauth`, **do not retry automatically**; the user must fix
   credentials.

---

## Worked example

Request (3 hostnames, debug log):

```
GET /nic/update?hostname=a.ddns.net%2Cb.ddns.net%2Cc.ddns.net HTTP/1.1
Host: dynupdate.no-ip.com
Authorization: Basic ZXhhbXBsZTpQQVNTV09SRA==
User-Agent: Enigma2-NoIP-Plugin/1.0 (admin@example.com)
```

Response:

```
HTTP/1.1 200 OK
Content-Type: text/plain

good 203.0.113.42
nochg 203.0.113.42
nohost
```

Parsed `ProviderResult`:

```python
ProviderResult(
    per_hostname={
        "a.ddns.net": OK_UPDATED,
        "b.ddns.net": OK_NOCHANGE,
        "c.ddns.net": ERR_NOHOST,
    },
    detected_ip="203.0.113.42",
    retry_after_seconds=None,
    raw_truncated="good 203.0.113.42\nnochg 203.0.113.42\nnohost",
)
```

---

## Test fixtures (`tests/test_noip_provider_parser.py`)

The following canned responses MUST be parsed exactly:

| Fixture id | HTTP | Body              | Expected per-hostname outcome           |
|------------|-----:|-------------------|-----------------------------------------|
| `T-NIP-01` | 200  | `good 1.2.3.4`    | `OK_UPDATED`                            |
| `T-NIP-02` | 200  | `nochg 1.2.3.4`   | `OK_NOCHANGE`                           |
| `T-NIP-03` | 200  | `nohost`          | `ERR_NOHOST`                            |
| `T-NIP-04` | 200  | `badauth`         | `ERR_AUTH`                              |
| `T-NIP-05` | 200  | `911`             | `ERR_PROVIDER`                          |
| `T-NIP-06` | 200  | `abuse`           | `ERR_ABUSE`                             |
| `T-NIP-07` | 401  | (empty)           | `ERR_AUTH`                              |
| `T-NIP-08` | 500  | (empty)           | `ERR_PROVIDER`                          |
| `T-NIP-09` | 200  | `xyzzy`           | `ERR_UNKNOWN`                           |
| `T-NIP-10` | 200  | `good 1.2.3.4\nnochg 1.2.3.4\nnohost` | mixed (see worked example) |
| `T-NIP-11` | 200  | `badagent`        | `ERR_BAD_AGENT`                         |



