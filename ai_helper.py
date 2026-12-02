import base64
import os
import re
import openai

from bs4 import BeautifulSoup
from openai import OpenAI


# Copy the current model name from Google AI Studio if this one gives "model not found"
MODEL = "qwen/qwen3.8-27b"

api_key = os.environ.get("GROQ_API_KEY")
if not api_key:
    raise SystemExit("GROQ_API_KEY is not set. Run: export GROQ_API_KEY='your-key'")

client = OpenAI(
    api_key=api_key,
    base_url="https://api.groq.com/openai/v1",
)


def _create_completion_with_retry(**kwargs):
    delays = (5.0, 10.0, 20.0)
    for attempt, delay in enumerate((*delays, None)):
        try:
            return client.chat.completions.create(**kwargs)
        except (openai.InternalServerError, openai.APITimeoutError, openai.APIConnectionError):
            if delay is None:
                raise
            time.sleep(delay)

def clean_dom(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "svg", "path", "meta", "link"]):
        tag.decompose()
    body = soup.body or soup
    return str(body)[:12000]


def heal_selector(html: str, broken_selector: str, element_description: str) -> str:
    cleaned_html = clean_dom(html)
    prompt = (
        f"A Playwright test failed because the CSS selector '{broken_selector}' was not found.\n"
        f'Target element description: "{element_description}"\n\n'
        "Analyze the HTML below and return one valid, unique CSS selector for this element. "
        "Prefer data-testid, then id, then a simple attribute. "
        "Reply with ONLY the selector: no explanation, no quotes, no code fences.\n\n"
        f"HTML:\n{cleaned_html}"
    )

    response = _create_completion_with_retry(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )

    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```[a-z]*\n?|```$", "", raw).strip().strip("`'\" ")
    selector = raw.splitlines()[0].strip()
    print(f"\n[AI Self-Heal] Found '{selector}'")
    return selector


def verify_visual_state(screenshot_bytes: bytes, expectation: str) -> bool:
    b64_image = base64.b64encode(screenshot_bytes).decode("utf-8")
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Answer strictly YES or NO. Does this screenshot show: {expectation}?"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_image}"}},
                ],
            }
        ],
    )
    answer = response.choices[0].message.content.strip().upper()
    print(f"[AI Vision Check] Expectation: '{expectation}' -> AI answered: {answer}")
    return "YES" in answer
