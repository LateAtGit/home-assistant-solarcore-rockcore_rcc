DOMAIN = "rockcore_rcc"

CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_STATION_ID = "station_id"

DEFAULT_UPDATE_INTERVAL = 60
REQUEST_TIMEOUT = 15

BASE_URL = "https://platform.rc-ess.com/jowoiot-proxy/api/openapi"
LOGIN_ENDPOINT = f"{BASE_URL}/v1/user/login"
STATION_LIST_ENDPOINT = f"{BASE_URL}/v1/station/queryUserStationList"
ENERGY_BY_DATE_ENDPOINT = f"{BASE_URL}/v1/station/queryEnergyByStationIdAndDate"
SINGLE_STATION_CHART_ENDPOINT = f"{BASE_URL}/v1/station/querySingleStationChart"
STATION_CHART_RANGE_ENDPOINT = f"{BASE_URL}/v1/station/queryStationChartByDateRange"
