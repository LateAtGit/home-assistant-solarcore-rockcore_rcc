from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from typing import Any

import aiohttp

from .const import (
    ENERGY_BY_DATE_ENDPOINT,
    LOGIN_ENDPOINT,
    REQUEST_TIMEOUT,
    STATION_LIST_ENDPOINT,
)

TIMEOUT = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)


def _api_ok(payload: dict[str, Any]) -> bool:
    # The PDF shows both code 200 and code 0 examples depending on endpoint.
    return payload.get("code") in (0, 200)


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _normalise_unit(unit: Any) -> str:
    return str(unit or "").strip().lower().replace(" ", "")


def _power_to_watt(value: Any, unit: Any) -> float | None:
    """Return a power value normalised to W.

    The RCC station endpoint returns both ``currentPower`` and
    ``currentPowerUnit``. In live RC-C accounts observed so far the value can be
    returned as a decimal kW value, for example ``0.11`` for 110 W. Home
    Assistant, however, expects the native value to match the entity unit.
    """
    number = _as_float(value)
    if number is None:
        return None

    normalised_unit = _normalise_unit(unit)
    if normalised_unit in {"kw", "kilowatt", "kilowatts"}:
        return number * 1000
    if normalised_unit in {"mw", "megawatt", "megawatts"}:
        return number * 1_000_000
    if normalised_unit in {"w", "watt", "watts"}:
        return number

    # Fallback for accounts where the API omits the unit. For this RC-C station
    # API, small decimal currentPower values usually mean kW. Large values are
    # already likely to be W.
    if abs(number) <= 20:
        return number * 1000
    return number


def _energy_to_kwh(value: Any, unit: Any) -> float | None:
    """Return an energy value normalised to kWh."""
    number = _as_float(value)
    if number is None:
        return None

    normalised_unit = _normalise_unit(unit)
    if normalised_unit in {"wh", "watthour", "watthours", "w·h", "w.h"}:
        return number / 1000
    if normalised_unit in {"mwh", "megawatthour", "megawatthours", "mw·h", "mw.h"}:
        return number * 1000
    # The Home Assistant entity uses kWh. kWh is also the most common unit for
    # the RC-C energy fields, and the API examples leave the unit blank.
    return number


@dataclass(slots=True)
class RccStation:
    station_id: int
    name: str
    current_power: float | None
    current_power_unit: str | None
    total_energy: float | None
    total_energy_unit: str | None
    today_energy: float | None
    today_energy_unit: str | None
    last_report_time: str | None


class RccApiError(Exception):
    """Raised when the RCC API returns an invalid response."""


class RccClient:
    def __init__(self, session: aiohttp.ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._access_token: str | None = None
        self._user_id: str | None = None
        self._expire_time: int | None = None

    @property
    def access_token(self) -> str | None:
        return self._access_token

    async def login(self) -> str:
        payload = {
            "password": self._password,
            "channelType": 2,
            "loginName": self._username,
        }
        headers = {
            "accept-language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
        }
        try:
            async with self._session.post(
                LOGIN_ENDPOINT, json=payload, headers=headers, timeout=TIMEOUT
            ) as response:
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise RccApiError(f"Login request failed: {err}") from err

        if not isinstance(data, dict) or not _api_ok(data):
            raise RccApiError(f"Login rejected by API: {data}")
        login_data = data.get("data") or {}
        token = login_data.get("accessToken")
        if not token:
            raise RccApiError(f"Login response missing accessToken: {data}")
        self._access_token = token
        self._user_id = login_data.get("userId")
        self._expire_time = login_data.get("expireTime")
        return token

    async def _headers(self) -> dict[str, str]:
        if not self._access_token:
            await self.login()
        return {
            "Authorization": self._access_token or "",
            "accept-language": "en-US,en;q=0.9",
        }

    async def query_user_station_list(self) -> list[RccStation]:
        headers = await self._headers()
        try:
            async with self._session.get(
                STATION_LIST_ENDPOINT, headers=headers, timeout=TIMEOUT
            ) as response:
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise RccApiError(f"Station list request failed: {err}") from err

        if not isinstance(data, dict) or not _api_ok(data):
            raise RccApiError(f"Station list rejected by API: {data}")
        stations = data.get("data") or []
        if not isinstance(stations, list):
            raise RccApiError(f"Station list data is not a list: {data}")
        return [self._parse_station(item) for item in stations]

    async def query_energy_by_station_and_date(
        self, station_id: int, target_date: date
    ) -> dict[str, Any]:
        headers = await self._headers()
        params = {"stationId": station_id, "date": target_date.isoformat()}
        try:
            async with self._session.get(
                ENERGY_BY_DATE_ENDPOINT, headers=headers, params=params, timeout=TIMEOUT
            ) as response:
                response.raise_for_status()
                data = await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise RccApiError(f"Energy request failed: {err}") from err

        if not isinstance(data, dict) or not _api_ok(data):
            raise RccApiError(f"Energy request rejected by API: {data}")
        return data.get("data") or {}

    @staticmethod
    def _parse_station(item: dict[str, Any]) -> RccStation:
        return RccStation(
            station_id=int(item.get("stationId")),
            name=item.get("stationName") or f"Station {item.get('stationId')}",
            current_power=_power_to_watt(item.get("currentPower"), item.get("currentPowerUnit")),
            current_power_unit=item.get("currentPowerUnit"),
            total_energy=_energy_to_kwh(item.get("totalEnergy"), item.get("totalEnergyUnit")),
            total_energy_unit=item.get("totalEnergyUnit"),
            today_energy=_energy_to_kwh(item.get("todayEnergy"), item.get("todayEnergyUnit")),
            today_energy_unit=item.get("todayEnergyUnit"),
            last_report_time=item.get("lastReportTime"),
        )
