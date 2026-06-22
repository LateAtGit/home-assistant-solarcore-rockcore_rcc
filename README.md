# Rockcore RC-C / RCC Solar for Home Assistant

Custom Home Assistant integration for Rockcore / RCC solar stations that are paired with the **RC-C** app rather than the older **RCMI** app.

This integration was created because the existing `home-assistant-solarcore-energy` integration targets the RCMI backend and does not work with Rockcore devices that are only visible in RC-C.

## Status

**Experimental / first implementation.**

The code is based on the provided `RC-OPENAPI-solarZ` API document. It has not yet been fully validated against multiple live RC-C accounts or all Rockcore inverter variants.

Confirmed from the API document:

- Base API URL: `https://platform.rc-ess.com/jowoiot-proxy/api/openapi`
- Login endpoint: `POST /v1/user/login`
- Station list endpoint: `GET /v1/station/queryUserStationList`
- Energy-by-date endpoint: `GET /v1/station/queryEnergyByStationIdAndDate`
- Chart endpoints are documented but not yet exposed as Home Assistant entities.

## What was implemented

### Version 0.1.1 unit-conversion fix

The first version exposed `currentPower` directly as W. A live RC-C account showed that the API can return current power as a decimal kW value, for example `0.11` when the inverter is producing 110 W. Version 0.1.1 normalises current power to W before exposing it to Home Assistant. Energy values are also normalised to kWh when the API reports Wh or MWh.

The integration currently implements:

- Home Assistant config flow
- Login with RC-C credentials
- Cloud polling via the RCC / RC-C OpenAPI endpoint
- Station discovery from the authenticated account
- One Home Assistant device per RC-C solar station
- Sensors for the station-level values returned by the API
- English and Portuguese translation files
- Basic token refresh retry: if a station update fails, the integration attempts to log in again and retry once

## Implemented API calls

### `POST /v1/user/login`

Used during setup and token refresh.

Request body:

```json
{
  "password": "<password>",
  "channelType": 2,
  "loginName": "<email-or-login-name>"
}
```

The value `channelType: 2` is used because the API document identifies it as the user app channel.

Expected response data includes:

```json
{
  "accessToken": "...",
  "expireTime": 1770271762522,
  "userId": "123"
}
```

### `GET /v1/station/queryUserStationList`

Used for polling live station values.

Request headers:

```http
Authorization: <accessToken>
accept-language: en-US,en;q=0.9
```

Expected station fields include:

```json
{
  "stationId": 0,
  "stationName": "",
  "totalEnergyUnit": "",
  "totalEnergy": "",
  "todayEnergy": "",
  "todayEnergyUnit": "",
  "currentPowerUnit": "",
  "currentPower": "",
  "lastReportTime": ""
}
```

### `GET /v1/station/queryEnergyByStationIdAndDate`

A client method exists in `api.py`, but this endpoint is not yet used by the Home Assistant sensors.

It can be used later for more accurate daily energy backfill or diagnostics.

## Sensors created

For each station returned by the RCC API, the integration creates these entities:

| Sensor | Home Assistant device class | State class | Unit |
|---|---:|---:|---:|
| Current power | `power` | `measurement` | `W` |
| Today energy | `energy` | `total` | `kWh` |
| Total energy | `energy` | `total_increasing` | `kWh` |
| Last report time | `timestamp` | n/a | n/a |

Each sensor also includes diagnostic attributes:

- `station_id`
- `station_name`
- `raw_last_report_time`
- `current_power_unit_from_api`
- `today_energy_unit_from_api`
- `total_energy_unit_from_api`

## Installation

### Manual installation

1. Download or copy the integration files.
2. Copy this directory:

```text
custom_components/rockcore_rcc
```

into your Home Assistant configuration directory:

```text
/config/custom_components/rockcore_rcc
```

The final path should look like this:

```text
/config/custom_components/rockcore_rcc/manifest.json
/config/custom_components/rockcore_rcc/__init__.py
/config/custom_components/rockcore_rcc/api.py
/config/custom_components/rockcore_rcc/config_flow.py
/config/custom_components/rockcore_rcc/const.py
/config/custom_components/rockcore_rcc/sensor.py
/config/custom_components/rockcore_rcc/translations/en.json
/config/custom_components/rockcore_rcc/translations/pt.json
```

3. Restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration**.
5. Search for **Rockcore RC-C / RCC Solar**.
6. Enter the same email / login name and password used in the RC-C app.
7. Choose an update interval. The default is 60 seconds.

## Configuration options

During setup, the integration asks for:

| Field | Description |
|---|---|
| Email / login name | The login used in the RC-C app |
| Password | The RC-C account password |
| Update interval | Polling interval in seconds; valid range is 30 to 3600 |

## Energy Dashboard setup

After the integration creates entities, use the total energy sensor for the Home Assistant Energy Dashboard.

Recommended entity:

```text
sensor.<station_name>_total_energy
```

Then configure it in:

```text
Settings -> Dashboards -> Energy -> Solar panels
```

The `total_energy` sensor is configured as `total_increasing`, which is the expected state class for a cumulative production meter.

## Important implementation notes

### Authorization header

The current implementation sends the token exactly as received:

```http
Authorization: <accessToken>
```

The API document only states that an `Authorization` header is required. It does not explicitly say whether the value must be raw token or `Bearer <token>`.

If authentication succeeds but station polling fails with a 401 / 403 response, try changing `_headers()` in `api.py` from:

```python
"Authorization": self._access_token or ""
```

to:

```python
"Authorization": f"Bearer {self._access_token}"
```

### Units

The API returns units as strings, while Home Assistant entities must expose native values in the units declared by the entity. The integration now normalises values before exposing them:

- current power is exposed in `W`; API values reported as `kW` are multiplied by `1000`
- energy values are exposed in `kWh`; API values reported as `Wh` are divided by `1000`, and `MWh` values are multiplied by `1000`

If the API omits `currentPowerUnit`, the integration applies a conservative RC-C fallback: small decimal `currentPower` values are treated as kW, because live testing showed `0.11` corresponds to 110 W. The original units returned by the API are preserved as attributes.

### Last report time

The API document defines `lastReportTime` only as a string. The integration exposes it as a timestamp sensor. If Home Assistant cannot parse the format returned by your account, this entity may become unavailable. The raw value is still included in the `raw_last_report_time` attribute.

### Dynamic station changes

Entities are created for the stations returned during initial setup / first refresh. If a new station is added later in the RC-C app, reload the integration or restart Home Assistant so new entities can be created.

## Troubleshooting

### Integration does not appear

Check that the folder structure is correct:

```text
/config/custom_components/rockcore_rcc/manifest.json
```

Then restart Home Assistant.

### Login fails

Verify that:

- the credentials work in the RC-C app;
- the account is not locked or protected by an additional verification step;
- the inverter/station is visible inside the RC-C app;
- Home Assistant can reach `https://platform.rc-ess.com`.

### Login succeeds but no station appears

Check Home Assistant logs for entries containing:

```text
rockcore_rcc
```

Possible causes:

- the RC-C account has no station associated with it;
- the API returns a slightly different response structure from the provided PDF;
- the `Authorization` header needs `Bearer <token>` rather than the raw token.

### Energy Dashboard does not accept the sensor

Use the `total_energy` entity, not `today_energy`.

The total energy sensor should have:

```text
device_class: energy
state_class: total_increasing
unit: kWh
```

If the API returns the total energy in another unit, add conversion logic before using it in the Energy Dashboard.

## Current limitations

- Cloud polling only; no local inverter API is implemented.
- No inverter-level metrics such as PV input voltage, PV input current, grid voltage, frequency, or temperature are exposed because those fields are not present in the provided station-list API response.
- Chart endpoints are defined in `const.py` but not exposed as Home Assistant entities.
- `queryEnergyByStationIdAndDate` is implemented in the API client but not yet used by sensors.
- The integration assumes one Home Assistant config entry per RC-C account.
- The integration has not yet been packaged as a HACS repository.

## File overview

```text
custom_components/rockcore_rcc/
├── __init__.py          # Home Assistant platform setup and unload
├── api.py               # Async RCC API client
├── config_flow.py       # UI-based configuration flow
├── const.py             # Domain, constants, endpoints
├── manifest.json        # Home Assistant integration manifest
├── sensor.py            # Sensor platform and coordinator
└── translations/
    ├── en.json          # English UI strings
    └── pt.json          # Portuguese UI strings
```

## Development notes

Useful next steps:

1. Validate the live API response with a real RC-C account.
2. Confirm whether `Authorization` must be raw token or bearer token.
3. Add unit conversion if the API returns `Wh` for any energy field.
4. Parse `lastReportTime` into a guaranteed ISO-8601 timestamp.
5. Use `queryEnergyByStationIdAndDate` for a more robust daily energy entity.
6. Implement chart endpoints for historical production graphs.
7. Add diagnostics and repair flows for expired sessions or empty station lists.
8. Prepare repository metadata for HACS.

## Version

Current custom integration version: `0.1.1`.
