"""Provider-switchable air-quality assistant with a transparent local fallback."""

from __future__ import annotations

import html
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Providers that speak the OpenAI chat-completions protocol. Values are
# (base URL variable, default base URL, API key variable, model variable).
OPENAI_COMPATIBLE_PROVIDERS: dict[str, tuple[str, str, str, str]] = {
    "huggingface": ("HF_BASE_URL", "https://router.huggingface.co/v1", "HF_TOKEN", "HF_MODEL"),
    "grok": ("XAI_BASE_URL", "https://api.x.ai/v1", "XAI_API_KEY", "XAI_MODEL"),
    "groq": ("GROQ_BASE_URL", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL"),
    "nvidia": ("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY", "NVIDIA_MODEL"),
    "openai_compatible": ("OPENAI_COMPATIBLE_BASE_URL", "", "OPENAI_COMPATIBLE_API_KEY", "OPENAI_COMPATIBLE_MODEL"),
}

CLOUD_PROVIDERS = {"gemini", *OPENAI_COMPATIBLE_PROVIDERS}


def _env_value(name: str, default: str = "") -> str:
    """Read an env setting, treating a blank value as absent."""
    value = os.getenv(name)
    return default if value is None or not value.strip() else value.strip()


def assistant_status() -> dict[str, Any]:
    """Return provider-neutral AI configuration details for the settings screen."""
    load_dotenv()
    provider = _env_value("LLM_PROVIDER", "ollama").casefold() or "ollama"
    if provider == "gemini":
        model = _env_value("GEMINI_MODEL", "gemini-3.8-flash")
        configured = bool(os.getenv("GEMINI_API_KEY", "").strip())
    elif provider in OPENAI_COMPATIBLE_PROVIDERS:
        url_key, default_url, key_key, model_key = OPENAI_COMPATIBLE_PROVIDERS[provider]
        base_url = _env_value(url_key, default_url).rstrip("/")
        api_key = os.getenv(key_key, "").strip()
        model = _env_value(model_key, "")
        configured = bool(base_url and api_key and model)
    else:
        model = _env_value("OLLAMA_MODEL", "gpt-oss:20b")
        base_url = _env_value("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        parsed = urlparse(base_url)
        cloud = parsed.scheme == "https" and parsed.netloc.casefold() in {"ollama.com", "www.ollama.com"}
        configured = bool(os.getenv("OLLAMA_API_KEY", "").strip()) if cloud else True
    return {"provider": provider, "configured": configured, "model": model, "local_fallback": True}


def is_self_profile(profile: dict[str, Any] | None) -> bool:
    """Return True when the profile is the signed-in account owner's primary profile."""
    if not profile:
        return False
    return bool(profile.get("is_primary"))


def _humanize_label(value: str) -> str:
    """Turn XML/JSON field names into natural sentence-case labels."""
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = value.replace("_", " ").replace("-", " ")
    words = value.split()
    if not words:
        return ""
    rendered = []
    for index, word in enumerate(words):
        if len(word) > 1 and word.isupper():
            rendered.append(word)
        elif index == 0:
            rendered.append(word.capitalize())
        else:
            rendered.append(word.lower())
    return " ".join(rendered)


SECTION_LABELS = {
    "summary",
    "assessment",
    "current situation",
    "air quality",
    "air quality context",
    "how to check",
    "what to check",
    "where to check",
    "when to check",
    "practical next steps",
    "recommendations",
    "precautions",
    "why this matters",
    "suggested alternatives",
    "important limitations",
    "conclusion",
    "explanation",
    "source information",
    "data source",
    "health guidance",
    "additional information",
    "short assessment",
    "remember",
    "key takeaways",
}


def _is_section_label(label: str | None) -> bool:
    return str(label or "").strip().rstrip(":").casefold() in SECTION_LABELS


def _json_value_to_text(value: Any, label: str | None = None, depth: int = 0) -> str:
    """Convert nested JSON data into readable labels and bullet points."""
    indent = "  " * min(depth, 3)
    if isinstance(value, dict):
        parts: list[str] = []
        for key, item in value.items():
            key_text = _humanize_label(str(key))
            rendered = _json_value_to_text(item, key_text, depth + 1)
            if rendered:
                parts.append(rendered)
        if label and parts:
            return f"{indent}{label}\n" + "\n".join(parts)
        return "\n".join(parts)

    if isinstance(value, list):
        parts = []
        for item in value:
            rendered = _json_value_to_text(item, None, depth + 1).strip()
            if rendered:
                parts.append(f"{'  ' * min(depth, 3)}• {rendered}")
        if label and parts:
            return f"{indent}{label}\n" + "\n".join(parts)
        return "\n".join(parts)

    if value is None:
        return f"{indent}{label}: Not provided" if label else ""

    if isinstance(value, bool):
        text_value = "Yes" if value else "No"
    else:
        text_value = str(value).strip()

    if not text_value:
        return ""
    if label:
        if _is_section_label(label):
            return f"{indent}{label}\n{indent}{text_value}"
        return f"{indent}{label}: {text_value}"
    return f"{indent}{text_value}"


def _xml_element_to_text(element: ET.Element, depth: int = 0) -> str:
    """Convert an XML element tree into readable plain text."""
    tag = str(element.tag).split("}")[-1]
    label = _humanize_label(tag)
    root_tags = {
        "response",
        "answer",
        "result",
        "output",
        "root",
        "message",
        "data",
        "ul",
        "ol",
        "div",
        "section",
        "article",
        "p",
    }
    list_tags = {"item", "step", "recommendation", "action", "point", "bullet", "li"}
    inline_tags = {"strong", "em", "b", "i", "span", "a", "code", "small"}

    own_text = (element.text or "").strip()
    child_parts = [_xml_element_to_text(child, depth + 1) for child in list(element)]
    child_parts = [part for part in child_parts if part]
    tail_parts = [(child.tail or "").strip() for child in list(element) if (child.tail or "").strip()]

    if tag.casefold() in root_tags:
        parts = ([own_text] if own_text else []) + child_parts + tail_parts
        return "\n".join(part for part in parts if part)

    if tag.casefold() in list_tags:
        body = " ".join(part.strip() for part in ([own_text, *child_parts, *tail_parts]) if part)
        return f"{'  ' * min(depth - 1, 2)}• {body}" if body else ""

    if tag.casefold() in inline_tags or re.fullmatch(r"h[1-6]", tag.casefold()):
        return own_text

    if not child_parts:
        body = own_text
        if not body:
            return ""
        if _is_section_label(label):
            return f"{'  ' * min(depth, 2)}{label}\n{'  ' * min(depth, 2)}{body}"
        return f"{'  ' * min(depth, 2)}{label}: {body}"

    heading = label
    body_parts = ([own_text] if own_text else []) + child_parts + tail_parts
    body = "\n".join(part for part in body_parts if part)
    if not heading or heading.casefold() in {"item", "text", "content"}:
        return body
    return f"{'  ' * min(depth, 2)}{heading}\n{body}"


def _strip_model_control_sections(text: str) -> str:
    """Remove model control tokens and private reasoning sections."""
    # If a model emits channel markers, show only its final answer channel.
    channel_pattern = re.compile(r"<\|channel\|>\s*([a-zA-Z_]+)")
    matches = list(channel_pattern.finditer(text))
    if matches:
        final_parts: list[str] = []
        for index, match in enumerate(matches):
            channel = match.group(1).casefold()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            segment = text[match.end() : end]
            if channel in {"final", "answer"}:
                final_parts.append(segment)
        if final_parts:
            text = "\n".join(final_parts)
        else:
            # Do not expose a model's analysis-only channel.
            text = re.sub(r"<\|channel\|>\s*analysis.*", "", text, flags=re.IGNORECASE | re.DOTALL)

    # Remove common reasoning tags, including their contents.
    text = re.sub(r"<think\b[^>]*>.*?</think\s*>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<analysis\b[^>]*>.*?</analysis\s*>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<reasoning\b[^>]*>.*?</reasoning\s*>", "", text, flags=re.IGNORECASE | re.DOTALL)

    # Remove remaining Harmony-style transport/control tokens.
    text = re.sub(
        r"<\|(?:im_start|im_end|fim_prefix|fim_middle|fim_suffix|ghissue|ghreview|begin_of_task|end_of_task|start|end|assistant|user|system|meta_sep|meta_start|message|return|call)\|>",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"<\|(?:channel|format)\|>\s*[a-zA-Z0-9_-]+", "", text, flags=re.IGNORECASE)
    return text.strip()


def _format_markup_as_text(text: str) -> str:
    """Convert XML/HTML-like output into readable text without exposing tags."""
    candidate = text.strip()
    candidate = re.sub(r"^```(?:xml|html|xhtml)\s*", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"\s*```$", "", candidate)
    candidate = html.unescape(candidate)

    # XML is preferred because it preserves the semantic nesting of structured answers.
    looks_like_xml = bool(re.match(r"^(?:<\?xml[^>]*>\s*)?<[/!?A-Za-z][^>]*>", candidate))
    if looks_like_xml:
        try:
            root = ET.fromstring(candidate)
            converted = _xml_element_to_text(root)
            if converted.strip():
                return converted
        except ET.ParseError:
            pass

    # Also handle incomplete or HTML-style tags using a conservative tag stripper.
    if re.search(r"</?(?:p|div|br|li|ul|ol|h[1-6]|section|article|strong|em|b|i)\b", candidate, re.IGNORECASE):
        candidate = re.sub(r"<br\s*/?>", "\n", candidate, flags=re.IGNORECASE)
        candidate = re.sub(r"</(?:p|div|section|article|h[1-6])\s*>", "\n", candidate, flags=re.IGNORECASE)
        candidate = re.sub(r"<li\b[^>]*>", "\n• ", candidate, flags=re.IGNORECASE)
        candidate = re.sub(r"</li\s*>", "", candidate, flags=re.IGNORECASE)
        candidate = re.sub(
            r"</?(?:ul|ol|p|div|section|article|h[1-6]|strong|em|b|i)\b[^>]*>", "", candidate, flags=re.IGNORECASE
        )

    # Strip any remaining well-formed inline tags, but preserve their text.
    candidate = re.sub(r"</?[A-Za-z][A-Za-z0-9_.:-]*(?:\s+[^<>]*?)?\s*/?>", "", candidate)
    return candidate


def _table_cells(line: str) -> list[str]:
    """Split a Markdown table row into trimmed cell values."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_table_separator(line: str) -> bool:
    cells = _table_cells(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def _markdown_tables_to_text(text: str) -> str:
    """Turn Markdown tables into plain bullet lines the chat UI can display."""
    lines = text.split("\n")
    converted: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.strip().startswith("|") and index + 1 < len(lines) and _is_table_separator(lines[index + 1]):
            headers = _table_cells(line)
            index += 2
            while index < len(lines) and lines[index].strip().startswith("|"):
                values = _table_cells(lines[index])
                pieces: list[str] = []
                for position, value in enumerate(values):
                    if not value:
                        continue
                    header = headers[position] if position < len(headers) else ""
                    pieces.append(f"{header}: {value}" if header else value)
                if pieces:
                    converted.append("• " + " ".join(pieces))
                index += 1
            continue
        converted.append(line)
        index += 1
    return "\n".join(converted)


def _normalize_model_output(raw_output: Any) -> str:
    """Return readable plain text from model output (XML, JSON, Markdown or text)."""
    if raw_output is None:
        return ""
    text = str(raw_output).replace("\ufeff", "").strip()
    if not text:
        return ""

    text = _strip_model_control_sections(text)

    # Decode common escaped Markdown seen in model responses.
    text = text.replace(r"\*", "*").replace(r"\_", "_")
    text = text.replace(r"\#", "#").replace(r"\-", "-")

    candidate = text.strip()
    candidate = re.sub(r"^```(?:json|application/json)\s*", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"\s*```$", "", candidate)

    # JSON-wrapped answers are converted into labelled text and bullet points.
    if candidate.startswith(("{", "[")):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                # Prefer the actual answer field when an API wrapper is returned.
                answer_keys = ("answer", "response", "content", "text", "message")
                for key in answer_keys:
                    if key in parsed and isinstance(parsed[key], (str, list, dict)):
                        primary = _json_value_to_text(parsed[key], None)
                        extras = {
                            name: value
                            for name, value in parsed.items()
                            if name not in answer_keys and value not in (None, "", [], {})
                        }
                        extra_text = _json_value_to_text(extras) if extras else ""
                        candidate = primary + ("\n\nAdditional information\n" + extra_text if extra_text else "")
                        break
                else:
                    candidate = _json_value_to_text(parsed)
            else:
                candidate = _json_value_to_text(parsed)
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    # XML/HTML wrappers are flattened into normal headings and lines.
    candidate = _format_markup_as_text(candidate)

    # Markdown tables and horizontal rules are not rendered by the chat UI, so
    # flatten them into plain labelled bullets before the final cleanup.
    candidate = _markdown_tables_to_text(candidate)
    candidate = re.sub(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$", "", candidate, flags=re.MULTILINE)

    # Convert Markdown emphasis and headings into simple readable text because
    # the current chat UI displays escaped text rather than rendering Markdown.
    candidate = re.sub(r"^\s{0,3}#{1,6}\s*", "", candidate, flags=re.MULTILINE)
    candidate = candidate.replace("**", "").replace("__", "")
    candidate = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", candidate)
    candidate = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", candidate)
    candidate = re.sub(r"^\s*[-*]\s+", "• ", candidate, flags=re.MULTILINE)

    # Clean whitespace and repeated blank lines while retaining paragraph breaks.
    candidate = candidate.replace(r"\n", "\n").replace(r"\t", " ")
    candidate = candidate.replace("\r\n", "\n").replace("\r", "\n")
    candidate = re.sub(r"[\t ]+\n", "\n", candidate)
    candidate = re.sub(r"\n[\t ]+", "\n", candidate)
    candidate = re.sub(r"\n{3,}", "\n\n", candidate)
    return candidate.strip()


def _as_number(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _local_fallback_answer(
    question: str,
    profile: dict[str, Any],
    snapshot: dict[str, Any],
    share_health_details: bool,
    reason: str,
) -> dict[str, str]:
    """Create transparent deterministic guidance when the selected AI provider fails."""
    model = snapshot.get("model") or {}
    current = model.get("current") or {}
    aqi = _as_number(current.get("us_aqi"))
    timestamp = current.get("time") or "not supplied by the source"
    city = snapshot.get("city") or profile.get("city") or "the selected location"
    state = snapshot.get("state") or profile.get("state") or ""
    location = f"{city}, {state}".strip(", ")

    if aqi is None:
        assessment = (
            f"I could not retrieve a current modelled AQI estimate for {location}. "
            "I will not guess a pollution number. Check a reliable local environmental monitoring source before making an outdoor decision."
        )
        general_steps = [
            "Check an official local monitoring source and confirm the measurement timestamp.",
            "Avoid assuming that a nearby city's reading represents your street or building.",
            "For a child, older adult, or person with a known heart or lung condition, use their clinician's advice when planning strenuous outdoor activity.",
        ]
    else:
        if aqi <= 50:
            category = "Good"
            general_steps = [
                "Normal outdoor activities are generally reasonable based on this model estimate, while staying alert to local smoke or dust events.",
                "Recheck conditions before prolonged or strenuous activity because neighbourhood conditions can differ.",
            ]
        elif aqi <= 100:
            category = "Moderate"
            general_steps = [
                "Most people can usually continue their routine, but unusually sensitive people may prefer lighter or shorter outdoor exertion if symptoms occur.",
                "Recheck the reading before extended outdoor exercise.",
            ]
        elif aqi <= 150:
            category = "Unhealthy for sensitive groups"
            general_steps = [
                "Children, older adults, and people with heart or lung conditions should consider reducing prolonged or strenuous outdoor exertion.",
                "Consider moving strenuous exercise indoors and checking local official readings before outdoor plans.",
            ]
        elif aqi <= 200:
            category = "Unhealthy"
            general_steps = [
                "Prefer indoor activities and reduce prolonged or strenuous outdoor exertion.",
                "Check local official guidance and recheck conditions before necessary travel.",
            ]
        elif aqi <= 300:
            category = "Very unhealthy"
            general_steps = [
                "Avoid strenuous outdoor activity and consider postponing non-essential outdoor plans.",
                "Follow local public-health advisories and check local public-health information where available.",
            ]
        else:
            category = "Hazardous"
            general_steps = [
                "Avoid outdoor exertion and follow official local public-health guidance.",
                "Seek urgent medical help for severe breathing difficulty, chest pain, fainting, or other emergency symptoms.",
            ]
        assessment = (
            f"For {location}, the latest available Open-Meteo/CAMS model estimate is US AQI {aqi:g} "
            f"({category}), timestamped {timestamp}. This is a model estimate, not an official national AQI value or a station measurement."
        )

    health_context = "No age or health notes were shared with the assistant for this answer."
    if share_health_details:
        owner = "your" if is_self_profile(profile) else "this profile's"
        health_context = (
            f"You selected the option to share {owner} age and health notes, but the selected AI provider "
            "was unavailable. Those details were not sent to an AI provider and were not used to create an individual medical assessment."
        )

    answer = (
        "UtilityForge quick guidance (local fallback; the selected AI model is unavailable).\n\n"
        f"**Your question:** {question.strip()}\n\n"
        f"**Available air-quality context:** {assessment}\n"
        "**Practical next steps:**\n"
        + "\n".join(f"- {step}" for step in general_steps)
        + "\n\n**Why this matters:** Modelled city-level information can help you plan, but it cannot represent every street or indoor space. Use the timestamp and source to judge how current the information is.\n\n"
        + health_context
        + "\n\nThis is general information, not a diagnosis or treatment plan."
    )
    return {"answer": _normalize_model_output(answer), "provider": "local_fallback", "notice": reason}


def _build_prompt(
    question: str,
    profile: dict[str, Any],
    location_snapshot: dict[str, Any],
    share_health_details: bool,
) -> str:
    safe_profile_context: dict[str, Any] = {
        "health_details_shared": False,
        "is_you": is_self_profile(profile),
    }
    if share_health_details:
        safe_profile_context = {
            "health_details_shared": True,
            "is_you": is_self_profile(profile),
            "age_years": profile.get("age"),
            "user_supplied_health_notes": profile.get("medical_notes", ""),
        }

    prompt_context = {
        "selected_person": safe_profile_context,
        "location_being_checked": {
            "city": location_snapshot.get("city"),
            "state": location_snapshot.get("state"),
        },
        "separate_cams_model_estimate": location_snapshot.get("model"),
        "model_estimate_error": location_snapshot.get("model_error"),
        "current_question": question.strip(),
    }

    instructions = """
You are UtilityForge, a careful, beginner-friendly urban air-quality assistant for families.
Answer in plain language. Give a short assessment, practical steps, and explain why they matter.
Use supplied facts only. Never invent an AQI value, station reading, timestamp, or source.
DATA RULES:
- Open-Meteo/CAMS values are model estimates. If a US AQI value is supplied, call it a modelled US AQI estimate; do not present it as an official station reading or national AQI.
- State sources and timestamps. If data is missing or stale, say so.
- A city-level model value is not street-level monitoring and does not measure an entire route.
PERSONAL SAFETY:
- General information only, not diagnosis or treatment. Never prescribe or change medicine.
- Do not infer an unreported condition.
- Only use age and health notes if the user explicitly enabled sharing for this answer.
- When selected_person.is_you is true, refer to that person as "you" and never call them a family member. Otherwise, refer to the selected person without calling the signed-in account owner a family member.
- For severe breathing difficulty, chest pain, fainting, blue lips, or another emergency, advise urgent local medical help.
- Do not claim plants replace source control or a correctly sized and maintained particle filter. Do not promise a mask, purifier, or route makes exposure completely safe.
TRAVEL:
- Explain that a destination check is city-level, not route-by-route exposure tracking.
- The application checks data for the location the user selected or shared; it never tracks background location. Hourly notifications reuse only that selected location while the app is open.
If there is insufficient data, say exactly what is missing and give safe general next steps without making up a measurement.
OUTPUT FORMAT: Always answer in clear, natural, human-readable English. Use short headings and simple bullet points where helpful. Do not use Markdown tables, pipe-delimited rows, or horizontal rules. Do not wrap the answer in XML, HTML, JSON, YAML, code fences, or other machine-readable formats. Do not include internal reasoning, analysis tags, tool-call syntax, or control tokens.
"""
    return instructions + "\n\nCURRENT FACTS (JSON):\n" + json.dumps(prompt_context, ensure_ascii=False, default=str)


def _ollama_chat_url(base_url: str) -> str:
    """Accept either the server root or its native /api base URL."""
    base = base_url.strip().rstrip("/")
    if not base:
        base = "http://127.0.0.1:11434"
    return f"{base}/chat" if base.endswith("/api") else f"{base}/api/chat"


def _sharing_notice(share_health_details: bool, self_profile: bool, mode: str) -> str:
    """Describe health-detail sharing without naming a specific provider."""
    details_owner = "Your details" if self_profile else "The selected family member's details"
    if share_health_details and mode == "cloud":
        return f"{details_owner} were shared with the configured cloud AI model for this answer."
    if share_health_details:
        return f"{details_owner} were sent only to the local AI model service on this computer."
    return "No health notes were shared for this answer."


def _generate_ollama_answer(full_prompt: str, share_health_details: bool, self_profile: bool = False) -> dict[str, str]:
    base_url = _env_value("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    model_name = _env_value("OLLAMA_MODEL", "gpt-oss:20b")
    api_key = os.getenv("OLLAMA_API_KEY", "").strip()
    timeout_value = _env_value("OLLAMA_TIMEOUT_SECONDS", "300")
    try:
        timeout_seconds = max(30, min(int(timeout_value), 900))
    except ValueError:
        timeout_seconds = 300
    request_url = _ollama_chat_url(base_url)
    parsed = urlparse(base_url)
    cloud_request = parsed.scheme == "https" and parsed.netloc.casefold() in {"ollama.com", "www.ollama.com"}

    if cloud_request and not api_key:
        raise RuntimeError(
            "A cloud AI service was selected, but its API key is empty. Check the local AI provider settings."
        )

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    response = requests.post(
        request_url,
        headers=headers,
        json={
            "model": model_name,
            "messages": [{"role": "user", "content": full_prompt}],
            "stream": False,
            "keep_alive": "5m",
        },
        timeout=(8, timeout_seconds),
    )
    if response.status_code == 404:
        raise RuntimeError("The configured AI model could not be found. Check the model name in the local settings.")
    if response.status_code in {401, 403}:
        raise RuntimeError(
            "The configured AI service rejected the request. Check the AI provider credentials in the local settings."
        )
    response.raise_for_status()
    payload = response.json()
    answer = _normalize_model_output((payload.get("message") or {}).get("content") or "")
    if not answer:
        raise RuntimeError(
            "The configured AI model returned an empty response. Check that the selected model supports chat requests."
        )

    mode = "cloud" if cloud_request else "local"
    return {
        "answer": answer,
        "provider": "ollama",
        "model": model_name,
        "execution_mode": mode,
        "notice": _sharing_notice(share_health_details, self_profile, mode),
    }


def _generate_gemini_answer(full_prompt: str, model_name: str) -> dict[str, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "The selected cloud AI provider is missing its API key. Check the local AI provider settings."
        )
    try:
        from google import genai
    except ImportError as error:
        raise RuntimeError(
            "The cloud AI provider package is not installed. Install the project requirements."
        ) from error

    client = None
    try:
        client = genai.Client(api_key=api_key)
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = client.models.generate_content(model=model_name, contents=full_prompt)
                answer = _normalize_model_output(response.text or "")
                if not answer:
                    raise RuntimeError("The AI model returned an empty response.")
                return {
                    "answer": answer,
                    "provider": "gemini",
                    "model": model_name,
                    "execution_mode": "cloud",
                    "notice": "",
                }
            except Exception as error:
                last_error = error
                message = str(error).casefold()
                transient = any(
                    token in message
                    for token in ("503", "unavailable", "high demand", "429", "rate limit", "500", "502", "temporarily")
                )
                if transient and attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise
        raise RuntimeError("The AI model could not complete the request.") from last_error
    finally:
        if client is not None:
            close = getattr(client, "close", None)
            if callable(close):
                close()


def _cloud_http_error(response: Any) -> str:
    """Turn a cloud chat API error into a short, provider-neutral explanation."""
    status = int(response.status_code)
    raw = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                raw = str(error.get("message") or error.get("detail") or "")
            elif error:
                raw = str(error)
            else:
                raw = str(payload.get("detail") or payload.get("message") or "")
    except Exception:
        raw = ""
    normalized = raw.casefold()

    if status == 402 or "credits" in normalized or "pre-paid" in normalized or "subscribe" in normalized:
        return "The selected AI provider requires credits or an active subscription. Check the provider account, or switch to a local model."
    if "not found for account" in normalized or ("function" in normalized and "not found" in normalized):
        return (
            "The configured AI model is not available for this account. Choose a different model in the local settings."
        )
    if (
        "model_not_found" in normalized
        or "does not exist" in normalized
        or (status == 404 and "not found" in normalized)
    ):
        return "The configured AI model name was not found. Check the model ID in the local settings."
    if "model_not_supported" in normalized or "not supported" in normalized or "not a chat model" in normalized:
        return "The configured AI model is not supported by the selected service. Choose a chat model in the local settings."
    if status in {401, 403} or "api key" in normalized:
        return (
            "The configured AI service rejected the request. Check the AI provider credentials in the local settings."
        )
    if status == 429 or "rate" in normalized or "quota" in normalized:
        return (
            "The AI model is rate-limited or its quota has been reached. Retry later or check the provider usage page."
        )
    if status == 404 and not raw:
        return "The configured AI service returned HTTP 404. Check the service address (it should include /v1) and the model ID in the local settings."
    return f"The configured AI service returned HTTP {status}. Check the provider settings and try again."


def _generate_openai_compatible_answer(
    full_prompt: str,
    share_health_details: bool,
    self_profile: bool = False,
    provider: str = "openai_compatible",
) -> dict[str, str]:
    """Call any OpenAI-compatible chat completions endpoint with a server-side key."""
    config = OPENAI_COMPATIBLE_PROVIDERS.get(provider)
    if config is None:
        raise RuntimeError("Unknown AI provider setting. Check the local AI provider configuration.")
    url_key, default_url, key_key, model_key = config
    base_url = _env_value(url_key, default_url).rstrip("/")
    api_key = os.getenv(key_key, "").strip()
    model_name = _env_value(model_key, "")

    # The NVIDIA host is frequently entered without its /v1 API prefix, which
    # otherwise produces an opaque HTTP 404 from the chat endpoint.
    if provider == "nvidia" and urlparse(base_url).hostname == "integrate.api.nvidia.com":
        base_url = base_url.removesuffix("/chat/completions").rstrip("/")
        if not urlparse(base_url).path:
            base_url = f"{base_url}/v1"

    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError(
            "The configured AI service address is empty or invalid. Check the local AI provider settings."
        )
    if not api_key:
        raise RuntimeError(
            "A cloud AI service was selected, but its API key is empty. Check the local AI provider settings."
        )
    if not model_name:
        raise RuntimeError("The configured AI model name is empty. Check the local AI provider settings.")

    timeout_value = _env_value("AI_API_TIMEOUT_SECONDS", "300")
    try:
        timeout_seconds = max(30, min(int(timeout_value), 900))
    except ValueError:
        timeout_seconds = 300

    response = requests.post(
        f"{base_url}/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        json={
            "model": model_name,
            "messages": [{"role": "user", "content": full_prompt}],
            "stream": False,
        },
        timeout=(8, timeout_seconds),
    )
    if response.status_code >= 400:
        raise RuntimeError(_cloud_http_error(response))
    response.raise_for_status()
    payload = response.json()
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("The AI model returned no response choices.")
    message = choices[0].get("message") or {}
    answer = _normalize_model_output(message.get("content") or "")
    if not answer:
        raise RuntimeError(
            "The AI model returned an empty response. Check that the selected model supports chat requests."
        )

    return {
        "answer": answer,
        "provider": provider,
        "model": model_name,
        "execution_mode": "cloud",
        "notice": _sharing_notice(share_health_details, self_profile, "cloud"),
    }


def _friendly_provider_error(provider: str, error: Exception) -> str:
    """Return a provider-neutral, user-facing explanation of an AI failure."""
    message = str(error).casefold()
    configured_details = (
        "requires credits or an active subscription",
        "model name was not found",
        "choose a chat model",
        "returned http",
        "service address is empty",
        "provider credentials in the local settings",
        "model name is empty",
        "returned no response choices",
        "returned an empty response",
    )
    if any(detail in message for detail in configured_details):
        return str(error)
    if isinstance(error, requests.ConnectionError):
        return "The configured AI service cannot be reached. Check that the local AI service is running and that its address is correct."
    if isinstance(error, requests.Timeout):
        return "The configured AI model did not respond before the timeout. Try again or check the AI service settings."
    if "could not find model" in message or "404" in message:
        return "The configured AI model was not found. Check the model name in the local settings."
    if "401" in message or "403" in message or "api key" in message:
        return (
            "The configured AI service rejected the request. Check the AI provider credentials in the local settings."
        )
    if provider in CLOUD_PROVIDERS:
        if "429" in message or "resource_exhausted" in message or "quota" in message or "rate-limited" in message:
            return "The AI model is rate-limited or its quota has been reached. Check the AI provider usage page and retry later."
        if provider == "gemini":
            return "The AI model could not complete the request. Check its credentials, model setting and network connection."
        return (
            "The configured AI service could not complete the request. Check its address, model name and credentials."
        )
    return "The AI service could not complete the request. Check the AI service settings and connection."


def generate_air_quality_answer(
    question: str,
    profile: dict[str, Any],
    location_snapshot: dict[str, Any],
    share_health_details: bool,
) -> dict[str, str]:
    """Use the explicitly selected provider; never silently send local prompts to another cloud provider."""
    load_dotenv()
    if not question.strip():
        raise ValueError("Type a question before sending it to the assistant.")

    provider = _env_value("LLM_PROVIDER", "ollama").casefold()
    prompt = _build_prompt(question, profile, location_snapshot, share_health_details)

    try:
        if provider == "ollama":
            result = _generate_ollama_answer(prompt, share_health_details, is_self_profile(profile))
        elif provider == "gemini":
            result = _generate_gemini_answer(prompt, _env_value("GEMINI_MODEL", "gemini-3.8-flash"))
        elif provider in OPENAI_COMPATIBLE_PROVIDERS:
            result = _generate_openai_compatible_answer(
                prompt,
                share_health_details,
                is_self_profile(profile),
                provider=provider,
            )
        else:
            raise RuntimeError("Unknown AI provider setting. Check the local AI provider configuration.")
    except Exception as error:
        reason = _friendly_provider_error(provider, error)
        fallback = _local_fallback_answer(question, profile, location_snapshot, share_health_details, reason)
        fallback["provider_error_type"] = type(error).__name__
        fallback["selected_provider"] = provider or "unknown"
        logger.warning(
            "AI assistant fallback engaged: selected_provider=%s, error_type=%s, reason=%s",
            provider,
            type(error).__name__,
            reason,
        )
        return fallback

    logger.info(
        "AI assistant response ready: provider=%s, model=%s, execution_mode=%s, answer_chars=%d, health_details_shared=%s",
        result.get("provider"),
        result.get("model") or "",
        result.get("execution_mode") or "",
        len(result.get("answer") or ""),
        share_health_details,
    )
    return result
