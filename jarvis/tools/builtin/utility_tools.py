"""
Jarvis OS — Real Safe Utility Tools (Calculator, Weather, Unit Converter).

Deterministic, schema-validated, zero-key-required tools suitable for
function-calling demonstrations across all deployment profiles including public_demo.
"""

from __future__ import annotations

import ast
import math
import operator
from typing import Any

from jarvis.security.network import fetch_public_url
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult

_SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "ceil": math.ceil,
    "floor": math.floor,
    "min": min,
    "max": max,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}


def _eval_math_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return float(_SAFE_CONSTS[node.id])
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return float(_SAFE_UNARY_OPS[type(node.op)](_eval_math_node(node.operand)))
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BIN_OPS:
        left = _eval_math_node(node.left)
        right = _eval_math_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent magnitude exceeds safety limit (1000)")
        return float(_SAFE_BIN_OPS[type(node.op)](left, right))
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _SAFE_FUNCS
    ):
        args = [_eval_math_node(arg) for arg in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise ValueError(f"Unsupported expression element: {type(node).__name__}")


class CalculatorTool(Tool):
    """AST-based safe mathematical calculator (no eval)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="calculator",
            description=(
                "Safely evaluate mathematical expressions (arithmetic, sqrt, log, trig, pi, e)."
            ),
            category=ToolCategory.ANALYTICS,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="expression",
                    type="string",
                    description=(
                        "Mathematical expression to evaluate, e.g. '(1250 * 0.18) + sqrt(144)'."
                    ),
                )
            ],
            output_schema={
                "type": "object",
                "properties": {"expression": {"type": "string"}, "result": {"type": "number"}},
            },
        )

    async def execute(self, **params: Any) -> ToolResult:
        validated = self.metadata.validate_params(params)
        expr = validated["expression"].strip()
        if len(expr) > 256:
            return ToolResult(success=False, error="Expression exceeds 256-character limit")
        try:
            tree = ast.parse(expr, mode="eval")
            value = _eval_math_node(tree)
            formatted = int(value) if value.is_integer() else round(value, 10)
            return ToolResult(
                success=True,
                output={"expression": expr, "result": formatted},
                untrusted_data=False,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Calculation failed: {exc}")


class WeatherTool(Tool):
    """Fetch real current weather via Open-Meteo (free, no API key, SSRF-guarded)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_weather",
            description="Retrieve real-time weather conditions for a city using Open-Meteo.",
            category=ToolCategory.WEB,
            risk_level=RiskLevel.LOW,
            side_effects="read_external",
            idempotent=True,
            timeout_s=15.0,
            parameters=[
                ToolParameter(
                    name="city",
                    type="string",
                    description="City name, e.g. 'Bengaluru', 'London', 'New York'.",
                )
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        validated = self.metadata.validate_params(params)
        city = validated["city"].strip()
        try:
            geo_resp = await fetch_public_url(
                f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&format=json",
                timeout=10.0,
            )
            geo = geo_resp.json()
            results = geo.get("results") or []
            if not results:
                return ToolResult(success=False, error=f"City not found: {city}")
            place = results[0]
            lat, lon = place["latitude"], place["longitude"]
            wx_resp = await fetch_public_url(
                f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
                timeout=10.0,
            )
            wx = wx_resp.json()
            current = wx.get("current") or {}
            return ToolResult(
                success=True,
                output={
                    "location": f"{place.get('name')}, {place.get('country', '')}".strip(", "),
                    "latitude": lat,
                    "longitude": lon,
                    "temperature_c": current.get("temperature_2m"),
                    "humidity_pct": current.get("relative_humidity_2m"),
                    "wind_kmh": current.get("wind_speed_10m"),
                    "weather_code": current.get("weather_code"),
                    "source": "open-meteo.com",
                },
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"Weather lookup failed: {exc}")


class UnitConverterTool(Tool):
    """Deterministic unit conversion tool (length, weight, temperature, data)."""

    _FACTORS = {
        ("km", "mi"): 0.621371,
        ("mi", "km"): 1.60934,
        ("m", "km"): 0.001,
        ("km", "m"): 1000.0,
        ("m", "ft"): 3.28084,
        ("ft", "m"): 0.3048,
        ("kg", "lb"): 2.20462,
        ("lb", "kg"): 0.453592,
        ("mb", "gb"): 1 / 1024,
        ("gb", "mb"): 1024.0,
    }

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="unit_converter",
            description="Convert values between standard units (c/f, km/mi, m/ft, kg/lb, mb/gb).",
            category=ToolCategory.ANALYTICS,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            idempotent=True,
            parameters=[
                ToolParameter(name="value", type="number", description="Numeric value to convert."),
                ToolParameter(
                    name="from_unit", type="string", description="Source unit (e.g. km, c, kg)."
                ),
                ToolParameter(
                    name="to_unit", type="string", description="Target unit (e.g. mi, f, lb)."
                ),
            ],
        )

    async def execute(self, **params: Any) -> ToolResult:
        validated = self.metadata.validate_params(params)
        val = float(validated["value"])
        src = validated["from_unit"].strip().lower()
        dst = validated["to_unit"].strip().lower()
        if src == dst:
            return ToolResult(
                success=True, output={"value": val, "unit": dst}, untrusted_data=False
            )
        if (src, dst) == ("c", "f"):
            out = round((val * 9 / 5) + 32, 4)
        elif (src, dst) == ("f", "c"):
            out = round((val - 32) * 5 / 9, 4)
        elif (src, dst) in self._FACTORS:
            out = round(val * self._FACTORS[(src, dst)], 6)
        else:
            return ToolResult(success=False, error=f"Unsupported conversion: {src} -> {dst}")
        return ToolResult(
            success=True,
            output={"input": val, "from_unit": src, "to_unit": dst, "result": out},
            untrusted_data=False,
        )


def get_utility_tools() -> list[Tool]:
    return [CalculatorTool(), WeatherTool(), UnitConverterTool()]
