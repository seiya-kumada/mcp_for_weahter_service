#!/usr/bin/env python
# weather_server.py
import logging
import os
from datetime import datetime
from typing import Any, Dict

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

# 環境変数の読み込み
load_dotenv()

# ログファイルの絶対パス設定
log_directory = os.path.dirname(os.path.abspath(__file__))
log_filepath = os.path.join(log_directory, "weather_service.log")

# ログの準備
logging.basicConfig(
    level=logging.INFO,
    filename=log_filepath,
    filemode="a",
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
# logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("weather-server")

# APIキーの準備
API_KEY = os.getenv("OPENWEATHER_API_KEY")
if not API_KEY:
    raise ValueError("OPENWEATHER_API_KEY environment variable required")

# 定数の準備
API_BASE_URL = "http://api.openweathermap.org/data/2.5"
DEFAULT_CITY = "Tokyo"
CURRENT_WEATHER_ENDPOINT = "weather"
FORECAST_ENDPOINT = "forecast"

# MCPサーバーの作成
mcp = FastMCP("weather_service")


# OpenWeatherで天気情報を取得
async def fetch_weather(city: str) -> Dict[str, Any]:
    """OpenWeather APIから現在の天気情報を取得する"""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{API_BASE_URL}/{CURRENT_WEATHER_ENDPOINT}",
            params={"q": city, "appid": API_KEY, "units": "metric"},  # 摂氏温度を使用
        )
        response.raise_for_status()
        return response.json()


# OpenWeatherで天気予報を取得
async def fetch_forecast(city: str, days: int = 3) -> Dict[str, Any]:
    """OpenWeather APIから天気予報を取得する"""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{API_BASE_URL}/{FORECAST_ENDPOINT}",
            params={
                "q": city,
                "appid": API_KEY,
                "units": "metric",  # 摂氏温度を使用
                "cnt": min(days * 8, 40),  # 3時間ごとのデータ、1日8回
            },
        )
        response.raise_for_status()
        return response.json()


# 天気データの整形
def format_weather_data(data: Dict[str, Any]) -> str:
    """天気データを読みやすいテキスト形式にフォーマットする"""
    city_name = data.get("name", "Unknown")
    temp = data["main"]["temp"]
    conditions = data["weather"][0]["description"]
    humidity = data["main"]["humidity"]
    wind_speed = data["wind"]["speed"]

    return (
        f"Current weather in {city_name}:\n"
        f"Temperature: {temp}°C\n"
        f"Conditions: {conditions}\n"
        f"Humidity: {humidity}%\n"
        f"Wind Speed: {wind_speed} m/s"
    )


# 天気予報データの整形
def format_forecast_data(data: Dict[str, Any]) -> str:
    """天気予報データを読みやすいテキスト形式にフォーマットする"""
    city_name = data.get("city", {}).get("name", "Unknown")

    # 日付ごとにデータをグループ化
    daily_forecasts = {}
    for item in data["list"]:
        date = datetime.fromtimestamp(item["dt"]).date().isoformat()

        if date not in daily_forecasts:
            daily_forecasts[date] = {"temp_sum": 0, "temp_count": 0, "conditions": []}

        daily_forecasts[date]["temp_sum"] += item["main"]["temp"]
        daily_forecasts[date]["temp_count"] += 1
        daily_forecasts[date]["conditions"].append(item["weather"][0]["description"])

    # 結果のフォーマット
    result = f"Weather forecast for {city_name}:\n\n"
    for date, info in daily_forecasts.items():
        avg_temp = info["temp_sum"] / info["temp_count"]
        # 最も頻度の高い天気状態を選択
        from collections import Counter

        most_common_condition = Counter(info["conditions"]).most_common(1)[0][0]

        result += f"Date: {date}\n"
        result += f"Temperature: {avg_temp:.1f}°C\n"
        result += f"Conditions: {most_common_condition}\n\n"

    return result.strip()


@mcp.tool()
async def get_weather(city: str = DEFAULT_CITY) -> str:
    """Get current weather conditions for a specified city.

    Args:
        city: The name of the city to get weather for. Defaults to Tokyo.
    """
    try:
        data = await fetch_weather(city)
        return format_weather_data(data)
    except Exception as e:
        logger.error(f"Error fetching weather for {city}: {e}")
        return f"Sorry, I couldn't get weather data for {city}. Error: {str(e)}"


@mcp.tool()
async def get_forecast(city: str = DEFAULT_CITY, days: int = 3) -> str:
    """Get weather forecast for the next few days for a specified city.

    Args:
        city: The name of the city to get forecast for. Defaults to Tokyo.
        days: Number of days to forecast. Defaults to 3, max is 5.
    """
    try:
        # 日数を制限
        days = min(max(days, 1), 5)

        data = await fetch_forecast(city, days)
        return format_forecast_data(data)
    except Exception as e:
        logger.error(f"Error fetching forecast for {city}: {e}")
        return f"Sorry, I couldn't get forecast data for {city}. Error: {str(e)}"


if __name__ == "__main__":
    logger.info("Starting MCP weather server...")
    mcp.run()
